"""Async database engine, session factory, multi-tenant helpers."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from .config import settings
from .models import Base

# asyncpg wants the postgresql+asyncpg:// scheme; SQLite uses aiosqlite.
engine = create_async_engine(
    settings.database_url,
    echo=False,
    pool_pre_ping=True,
)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def init_db() -> None:
    """Create tables if they don't exist yet."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def get_db():
    """FastAPI dependency: yields an async session."""
    async with SessionLocal() as session:
        yield session


async def get_tenant_by_slug(slug: str) -> int | None:
    """Resolve a tenant slug to its id (or None)."""
    from .models import Tenant

    async with SessionLocal() as session:
        row = (
            await session.execute(select(Tenant.id).where(Tenant.slug == slug))
        ).scalar_one_or_none()
        return row


async def log_audit(
    session: AsyncSession,
    *,
    tenant_id: int | None,
    actor: str,
    action: str,
    detail: str = "",
) -> None:
    """Append an audit record. Caller is responsible for commit()."""
    from .models import AuditLog

    session.add(
        AuditLog(tenant_id=tenant_id, actor=actor, action=action, detail=detail)
    )
