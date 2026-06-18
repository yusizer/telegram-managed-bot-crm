"""Manager (platform) bot — provisioning via Managed Bots (Bot API 9.6) + the
simulated demo path.

Two entry paths, both shipped:
- /provision   -> real Managed Bots flow: a reply-keyboard button
  (KeyboardButtonRequestManagedBot) opens Telegram's create-bot flow; on success
  the bot receives a Message with `managed_bot_created`, fetches the child token
  via get_managed_bot_token, encrypts it, stores Tenant+ChildBot, and spawns the
  child dispatcher.
- /demo        -> simulated multi-tenancy: pick a demo tenant, the manager bot
  then acts as that tenant's bot (tenant_id stored in FSM state). Demoable in a
  single chat without creating real child bots.

When DEMO_MODE is on, the shared lead/FAQ scenes are registered on the manager
dispatcher too, so /demo is fully functional.
"""
from __future__ import annotations

import logging

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    KeyboardButtonRequestManagedBot,
    Message,
    ReplyKeyboardMarkup,
)

from ..config import settings
from ..database import SessionLocal
from ..llm import welcome_rich
from ..models import Tenant
from .middleware import TenantMiddleware
from .provisioning import store_provisioned_bot
from .rich import send_rich
from .scenes import main_menu, register_all
from .supervisor import spawn_child
from .tenancy import list_demo_tenants, set_demo_tenant

log = logging.getLogger(__name__)

manager_bot = Bot(token=settings.manager_bot_token)
manager_dp = Dispatcher(storage=MemoryStorage())


# ---------------- /demo (simulated multi-tenancy) ----------------


async def cmd_demo(message: Message, state: FSMContext) -> None:
    tenants = await list_demo_tenants()
    if not tenants:
        await message.answer("Демо-тенанты не найдены. Запустите seed.")
        return
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=t.name, callback_data=f"demo:pick:{t.id}")]
            for t in tenants
        ]
    )
    await message.answer("Выберите сервис, чтобы попробовать бота-тенанта:", reply_markup=kb)


async def cb_demo_pick(callback: CallbackQuery, state: FSMContext) -> None:
    tenant_id = int((callback.data or "").split(":")[-1])
    await set_demo_tenant(state, tenant_id)
    async with SessionLocal() as session:
        tenant = await session.get(Tenant, tenant_id)
    if tenant is None:
        await callback.answer("Тенант не найден", show_alert=True)
        return
    await send_rich(
        callback.bot,
        callback.message.chat.id,
        welcome_rich(tenant.name, tenant.welcome_text).build(),
        reply_markup=main_menu(),
    )
    await callback.answer(f"Активен: {tenant.name}")


# ---------------- /provision (real Managed Bots 9.6) ----------------


def _provision_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        resize_keyboard=True,
        one_time_keyboard=True,
        keyboard=[
            [
                KeyboardButton(
                    text="🤖 Создать managed-бота",
                    request_managed_bot=KeyboardButtonRequestManagedBot(
                        request_id=1,
                        suggested_name="My Business Bot",
                        suggested_username="my_business_bot",
                    ),
                )
            ]
        ],
    )


async def cmd_provision(message: Message) -> None:
    me = await manager_bot.get_me()
    link = f"https://t.me/newbot/{me.username}/my_business_bot"
    await message.answer(
        "Создадим вашего managed-бота (Bot API 9.6).\n\n"
        "Нажмите кнопку ниже — Telegram откроет мастер создания. "
        "Бот будет управляться этой платформой автоматически.\n\n"
        f"Или откройте ссылку: {link}",
        reply_markup=_provision_keyboard(),
    )


async def on_managed_bot_created(message: Message) -> None:
    """A managed bot was just created — capture it, fetch token, spawn."""
    created = message.managed_bot_created
    if created is None or created.bot_user is None:
        return
    new_bot = created.bot_user
    owner = message.from_user.id if message.from_user else None
    if owner is None:
        return

    token = await manager_bot.get_managed_bot_token(user_id=owner)
    async with SessionLocal() as session:
        tenant = await store_provisioned_bot(
            session,
            owner_user_id=owner,
            new_bot_user_id=new_bot.id,
            new_bot_username=new_bot.username,
            new_bot_name=new_bot.first_name,
            token=token,
        )

    await spawn_child(tenant.id, token, new_bot.id)
    handle = f"@{new_bot.username}" if new_bot.username else "ваш бот"
    await message.answer(
        f"✅ {handle} создан и запущен!\n\n"
        "Напишите ему /setup, чтобы настроить название, услуги и приветствие. "
        "Затем клиенты смогут оставлять заявки и задавать вопросы."
    )


# ---------------- wiring ----------------


def build_manager() -> tuple[Bot, Dispatcher]:
    # Manager-specific commands.
    manager_dp.message.register(cmd_demo, Command("demo"))
    manager_dp.message.register(cmd_provision, Command("provision"))
    manager_dp.callback_query.register(cb_demo_pick, F.data.startswith("demo:pick:"))
    manager_dp.message.register(on_managed_bot_created, F.managed_bot_created)

    if settings.demo_mode:
        # Simulated multi-tenancy: shared scenes resolve tenant from FSM state.
        manager_dp.message.middleware(TenantMiddleware(fixed_tenant_id=None))
        manager_dp.callback_query.middleware(TenantMiddleware(fixed_tenant_id=None))
        register_all(manager_dp, with_onboarding=False)

    return manager_bot, manager_dp
