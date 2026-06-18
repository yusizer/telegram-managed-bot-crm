"""Real managed child-bot factory (Bot API 9.6).

Each child bot is built with a fixed ``tenant_id``; TenantMiddleware injects it
into every handler so the bot's identity *is* the tenant. A supervisor keeps a
polling task per active child bot (see supervisor.py).
"""
from __future__ import annotations

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage

from .middleware import TenantMiddleware
from .scenes import register_all


def build_child(tenant_id: int, token: str) -> tuple[Bot, Dispatcher]:
    bot = Bot(token=token)
    dp = Dispatcher(storage=MemoryStorage())
    # fixed tenant_id -> every handler gets it; no per-handler wiring.
    dp.message.middleware(TenantMiddleware(fixed_tenant_id=tenant_id))
    dp.callback_query.middleware(TenantMiddleware(fixed_tenant_id=tenant_id))
    register_all(dp, with_onboarding=True)
    return bot, dp
