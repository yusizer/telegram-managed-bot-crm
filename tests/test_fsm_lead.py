"""Lead-capture FSM — drives the state machine directly with fakes.

stream_rich (the only network path) is patched out; the DB write is real.
"""
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage
from sqlalchemy import select

from app.bot.scenes import lead as leadmod
from app.models import Lead, Tenant


@pytest.fixture
def state():
    storage = MemoryStorage()
    return FSMContext(
        storage=storage, key=StorageKey(bot_id=1, chat_id=100, user_id=100)
    )


def _msg(text=None):
    m = MagicMock()
    m.text = text
    m.chat.id = 100
    m.bot = MagicMock()
    m.answer = AsyncMock()
    return m


def _cb(data):
    cb = MagicMock()
    cb.data = data
    cb.answer = AsyncMock()
    cb.bot = MagicMock()
    cb.message = _msg()
    return cb


async def test_lead_full_flow(session, state, monkeypatch):
    monkeypatch.setattr(leadmod, "stream_rich", AsyncMock())
    t = Tenant(name="Cafe", slug="cafe-flow", services="Coffee\nCake")
    session.add(t)
    await session.commit()
    tid = t.id

    await leadmod.cb_start(_cb("lead:start"), state, tid)
    assert await state.get_state() == leadmod.LeadForm.name.state

    await leadmod.step_name(_msg("Alice"), state, tid)
    assert await state.get_state() == leadmod.LeadForm.contact.state

    await leadmod.step_contact(_msg("@alice"), state, tid)
    assert await state.get_state() == leadmod.LeadForm.service.state

    await leadmod.cb_service(_cb("lead:svc:0"), state, tid)  # pick "Coffee"
    assert await state.get_state() == leadmod.LeadForm.note.state

    await leadmod.step_note(_msg("need a cake"), state, tid)
    assert await state.get_state() is None

    leads = (
        await session.execute(select(Lead).where(Lead.tenant_id == tid))
    ).scalars().all()
    assert len(leads) == 1
    assert leads[0].name == "Alice"
    assert leads[0].service == "Coffee"
    assert leads[0].note == "need a cake"


async def test_lead_name_too_short_stays(session, state, monkeypatch):
    monkeypatch.setattr(leadmod, "stream_rich", AsyncMock())
    t = Tenant(name="Cafe", slug="cafe-val", services="Coffee")
    session.add(t)
    await session.commit()

    await leadmod.cb_start(_cb("lead:start"), state, t.id)
    await leadmod.step_name(_msg("a"), state, t.id)  # < 2 chars
    assert await state.get_state() == leadmod.LeadForm.name.state
    leads = (
        await session.execute(select(Lead).where(Lead.tenant_id == t.id))
    ).scalars().all()
    assert leads == []  # nothing persisted


async def test_lead_no_tenant_blocks(session, state, monkeypatch):
    monkeypatch.setattr(leadmod, "stream_rich", AsyncMock())
    cb = _cb("lead:start")
    await leadmod.cb_start(cb, state, None)  # no tenant resolved
    assert await state.get_state() is None  # didn't enter the form
