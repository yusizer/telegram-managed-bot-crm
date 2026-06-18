"""Tenant onboarding wizard — configures a freshly provisioned child bot.

Triggered by /setup on a real child bot (whose tenant_id is fixed). Sets the
business name, services list, and welcome text used by the lead/FAQ flows.
"""
from __future__ import annotations

from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.filters import StateFilter
from aiogram.types import Message

from ...database import SessionLocal
from ..tenancy import load_tenant


class SetupForm(StatesGroup):
    name = State()
    services = State()
    welcome = State()


async def cmd_setup(message: Message, state: FSMContext, tenant_id: int | None) -> None:
    if tenant_id is None:
        await message.answer("Tenant не определён.")
        return
    await state.set_state(SetupForm.name)
    await message.answer("🛠 Настроим вашего бота. Название бизнеса?")


async def step_name(message: Message, state: FSMContext, tenant_id: int) -> None:
    if not message.text or len(message.text.strip()) < 2:
        await message.answer("Введите название (минимум 2 символа):")
        return
    await state.update_data(name=message.text.strip())
    await state.set_state(SetupForm.services)
    await message.answer("Перечислите услуги — по одной на строку:")


async def step_services(message: Message, state: FSMContext, tenant_id: int) -> None:
    services = "\n".join(
        s.strip() for s in (message.text or "").splitlines() if s.strip()
    )
    await state.update_data(services=services)
    await state.set_state(SetupForm.welcome)
    await message.answer("Приветственный текст для клиентов:")


async def step_welcome(message: Message, state: FSMContext, tenant_id: int) -> None:
    data = await state.get_data()
    async with SessionLocal() as session:
        tenant = await load_tenant(session, tenant_id)
        if tenant is None:
            await state.clear()
            await message.answer("Tenant не найден.")
            return
        tenant.name = data["name"]
        tenant.services = data.get("services", "")
        tenant.welcome_text = (message.text or "").strip() or tenant.welcome_text
        await session.commit()
    await state.clear()
    await message.answer("✅ Бот настроен. Нажмите /start, чтобы увидеть результат.")


def register_onboarding(dp) -> None:
    dp.message.register(cmd_setup, Command("setup"))
    dp.message.register(step_name, SetupForm.name)
    dp.message.register(step_services, SetupForm.services)
    dp.message.register(step_welcome, SetupForm.welcome)
