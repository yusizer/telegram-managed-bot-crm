"""Lead-capture FSM (StatesGroup — simple & debuggable, per the senior-credibility
"composable patterns over framework bloat" guidance).

Flow: name -> contact -> service (inline buttons from tenant.services) -> note
      -> persist Lead -> stream a Rich Message confirmation (Bot API 10.1).
"""
from __future__ import annotations

from aiogram import F
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.filters import StateFilter
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from ...database import SessionLocal
from ...llm import lead_confirmation_chunks
from ...models import Lead
from ..rich import next_draft_id, stream_rich
from ..tenancy import load_tenant
from . import main_menu


class LeadForm(StatesGroup):
    name = State()
    contact = State()
    service = State()
    note = State()


def _service_keyboard(services: list[str]) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text=s, callback_data=f"lead:svc:{i}")]
        for i, s in enumerate(services)
    ]
    rows.append([InlineKeyboardButton(text="Пропустить", callback_data="lead:svc:skip")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


# ---------------- entry ----------------


async def cb_start(callback: CallbackQuery, state: FSMContext, tenant_id: int | None) -> None:
    if tenant_id is None:
        await callback.message.answer("Сначала выберите сервис через /demo.")
        return await callback.answer()
    await state.set_state(LeadForm.name)
    await callback.message.answer("Как вас зовут?")
    await callback.answer()


# ---------------- steps ----------------


async def step_name(message: Message, state: FSMContext, tenant_id: int) -> None:
    if not message.text or len(message.text.strip()) < 2:
        await message.answer("Введите имя (минимум 2 символа):")
        return
    await state.update_data(name=message.text.strip())
    await state.set_state(LeadForm.contact)
    await message.answer("Укажите контакт для связи: @username, email или телефон.")


async def step_contact(message: Message, state: FSMContext, tenant_id: int) -> None:
    if not message.text or len(message.text.strip()) < 3:
        await message.answer("Контакт слишком короткий. Введите ещё раз:")
        return
    await state.update_data(contact=message.text.strip())
    async with SessionLocal() as session:
        tenant = await load_tenant(session, tenant_id)
    services = [s for s in (tenant.services or "").splitlines() if s.strip()]
    await state.set_state(LeadForm.service)
    if services:
        await message.answer("Выберите услугу:", reply_markup=_service_keyboard(services))
    else:
        # No services configured -> skip straight to note.
        await state.update_data(service="")
        await state.set_state(LeadForm.note)
        await message.answer("Опишите задачу в 1–2 предложениях (или «нет»):")


async def cb_service(callback: CallbackQuery, state: FSMContext, tenant_id: int) -> None:
    data = callback.data or ""
    if data.endswith(":skip"):
        await state.update_data(service="")
    else:
        idx = int(data.split(":")[-1])
        async with SessionLocal() as session:
            tenant = await load_tenant(session, tenant_id)
        services = [s for s in (tenant.services or "").splitlines() if s.strip()]
        await state.update_data(service=services[idx] if idx < len(services) else "")
    await state.set_state(LeadForm.note)
    await callback.message.answer("Опишите задачу в 1–2 предложениях (или «нет»):")
    await callback.answer()


async def step_note(message: Message, state: FSMContext, tenant_id: int) -> None:
    text = (message.text or "").strip()
    note = "" if text.lower() in {"нет", "no", "-"} else text
    data = await state.get_data()
    lead = Lead(
        tenant_id=tenant_id,
        name=data["name"],
        contact=data["contact"],
        service=data.get("service", ""),
        note=note,
        status="new",
    )
    async with SessionLocal() as session:
        session.add(lead)
        await session.commit()
        await session.refresh(lead)
    await state.clear()
    # Stream the confirmation as a Rich Message (Bot API 10.1).
    await stream_rich(
        message.bot,
        message.chat.id,
        next_draft_id(),
        lead_confirmation_chunks(lead),
    )
    await message.answer("Хотите ещё что-то? 👇", reply_markup=main_menu())


def register_lead(dp) -> None:
    dp.callback_query.register(cb_start, F.data == "lead:start")
    dp.message.register(step_name, LeadForm.name)
    dp.message.register(step_contact, LeadForm.contact)
    dp.callback_query.register(cb_service, F.data.startswith("lead:svc:"))
    dp.message.register(step_note, LeadForm.note)
