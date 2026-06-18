"""Common entry points shared by the demo manager bot and real child bots.

/start  -> tenant welcome + main menu (if a tenant is resolved);
           otherwise prompt to pick a demo tenant via /demo.
"""
from __future__ import annotations

from aiogram import F
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message

from ...database import SessionLocal
from ...llm import welcome_rich
from ..rich import send_rich
from ..tenancy import load_tenant
from . import main_menu


async def cmd_start(message: Message, state: FSMContext, tenant_id: int | None) -> None:
    await state.clear()
    if tenant_id is None:
        await message.answer(
            "👋 Это CRM-платформа на Managed Bots.\n\n"
            "Нажмите /demo, чтобы попробовать работу бота-тенанта прямо здесь, "
            "или «🤖 Создать своего бота», чтобы провижинить настоящего managed-бота."
        )
        return
    async with SessionLocal() as session:
        tenant = await load_tenant(session, tenant_id)
    if tenant is None:
        await message.answer("Тенант не найден. Нажмите /demo.")
        return
    await send_rich(
        message.bot,
        message.chat.id,
        welcome_rich(tenant.name, tenant.welcome_text).build(),
        reply_markup=main_menu(),
    )


def register_common(dp) -> None:
    dp.message.register(cmd_start, CommandStart())
