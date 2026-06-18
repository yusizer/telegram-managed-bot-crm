"""Tenant resolution — real (managed child bot) vs simulated (demo) path.

Real path:  a child bot is built with a fixed ``tenant_id`` injected by
            TenantMiddleware; the bot's identity *is* the tenant.
Simulated:  the manager bot (DEMO_MODE) stores the chosen demo tenant id in the
            user's FSM state; TenantMiddleware reads it back per request.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..database import SessionLocal
from ..models import Tenant

TENANT_STATE_KEY = "tenant_id"


async def set_demo_tenant(state, tenant_id: int) -> None:
    await state.update_data(**{TENANT_STATE_KEY: tenant_id})


async def get_demo_tenant_id(state) -> int | None:
    data = await state.get_data()
    return data.get(TENANT_STATE_KEY)


async def load_tenant(session: AsyncSession, tenant_id: int) -> Tenant | None:
    return await session.get(Tenant, tenant_id)


async def list_demo_tenants() -> list[Tenant]:
    async with SessionLocal() as session:
        rows = await session.execute(
            select(Tenant).where(Tenant.is_demo.is_(True)).order_by(Tenant.name)
        )
        return list(rows.scalars().all())


async def get_tenant_by_slug(slug: str) -> Tenant | None:
    async with SessionLocal() as session:
        return (
            await session.execute(select(Tenant).where(Tenant.slug == slug))
        ).scalar_one_or_none()
