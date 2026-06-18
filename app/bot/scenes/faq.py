"""FAQ flow — free-text question -> RAG-lite answer -> streamed Rich Message.

Handles plain text messages when no FSM state is active (so it never clashes
with the lead-capture steps). Uses the demo-mode engine in ``app.llm``.
"""
from __future__ import annotations

from aiogram import F
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy import select

from ...database import SessionLocal
from ...llm import answer_faq, faq_answer_chunks
from ...models import FaqItem
from ..rich import next_draft_id, stream_rich
from ..tenancy import get_demo_tenant_id
from . import main_menu


async def cb_ask(callback: CallbackQuery, state: FSMContext, tenant_id: int | None) -> None:
    if tenant_id is None:
        await callback.message.answer("Сначала выберите сервис через /demo.")
        return await callback.answer()
    await callback.message.answer("Напишите ваш вопрос — я отвечу из базы знаний.")
    await callback.answer()


async def answer_question(message: Message, state: FSMContext, tenant_id: int | None) -> None:
    if tenant_id is None:
        await message.answer("Сначала выберите сервис через /demo.")
        return
    async with SessionLocal() as session:
        faqs = list(
            (
                await session.execute(
                    select(FaqItem).where(FaqItem.tenant_id == tenant_id)
                )
            ).scalars().all()
        )
    ans = answer_faq(message.text or "", faqs)
    await stream_rich(
        message.bot,
        message.chat.id,
        next_draft_id(),
        faq_answer_chunks(message.text or "", ans),
    )
    await message.answer("👇", reply_markup=main_menu())


def register_faq(dp) -> None:
    dp.callback_query.register(cb_ask, F.data == "faq:ask")
    # Only catch free text when no state is set, and ignore commands.
    dp.message.register(
        answer_question,
        StateFilter(None),
        F.text,
        ~F.text.startswith("/"),
    )
