"""Supervisor: keeps one long-polling task per active managed child bot.

On startup it loads every active ChildBot, decrypts its token, and spawns a
polling task. Newly provisioned bots are spawned on the fly. MVP caps concurrency
at a modest number; webhooks are a later phase.
"""
from __future__ import annotations

import asyncio
import logging

from sqlalchemy import select

from ..crypto import can_decrypt, decrypt_token
from ..database import SessionLocal
from ..models import ChildBot

log = logging.getLogger(__name__)

# bot_user_id -> (Bot, Dispatcher, asyncio.Task)
_running: dict[int, tuple] = {}


async def spawn_child(tenant_id: int, token: str, bot_user_id: int | None) -> bool:
    if bot_user_id is not None and bot_user_id in _running:
        return True  # already running
    from .child import build_child

    bot, dp = build_child(tenant_id, token)
    await bot.delete_webhook(drop_pending_updates=True)
    task = asyncio.create_task(dp.start_polling(bot), name=f"child-{bot_user_id}")
    key = bot_user_id if bot_user_id is not None else id(bot)
    _running[key] = (bot, dp, task)
    log.info("spawned child bot user_id=%s tenant=%s", bot_user_id, tenant_id)
    return True


async def stop_child(bot_user_id: int) -> None:
    entry = _running.pop(bot_user_id, None)
    if entry is None:
        return
    bot, dp, task = entry
    await dp.stop_polling()
    task.cancel()
    await bot.session.close()
    log.info("stopped child bot user_id=%s", bot_user_id)


async def load_and_spawn_all() -> int:
    """Spawn polling for every active child bot with a decryptable token."""
    n = 0
    async with SessionLocal() as session:
        rows = (
            await session.execute(
                select(ChildBot).where(ChildBot.active.is_(True))
            )
        ).scalars().all()
        for cb in rows:
            if not can_decrypt(cb.token_encrypted):
                log.warning(
                    "child bot %s token undecryptable with current key — skipping",
                    cb.id,
                )
                continue
            try:
                await spawn_child(cb.tenant_id, decrypt_token(cb.token_encrypted), cb.bot_user_id)
                n += 1
            except Exception:  # pragma: no cover - network/token errors
                log.exception("failed to spawn child bot %s", cb.id)
    return n


def running_count() -> int:
    return len(_running)
