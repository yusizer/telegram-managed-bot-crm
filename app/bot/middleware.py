"""Aiogram middlewares.

TenantMiddleware injects ``tenant_id`` into every handler:
- fixed_tenant_id set  -> real managed child bot (its identity is the tenant);
- fixed_tenant_id None -> simulated demo path, reads the tenant id from FSM state.

Handlers declare ``tenant_id: int`` (or ``int | None``) as a parameter and get it
for free — no per-handler boilerplate, and tenancy can never be silently skipped.
"""
from __future__ import annotations

from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject

from .tenancy import get_demo_tenant_id


class TenantMiddleware(BaseMiddleware):
    def __init__(self, fixed_tenant_id: int | None = None) -> None:
        self.fixed_tenant_id = fixed_tenant_id

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        if self.fixed_tenant_id is not None:
            data["tenant_id"] = self.fixed_tenant_id
        else:
            state = data.get("state")
            data["tenant_id"] = (
                await get_demo_tenant_id(state) if state is not None else None
            )
        return await handler(event, data)
