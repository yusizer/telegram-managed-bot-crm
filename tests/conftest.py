"""Shared fixtures.

- ``db``     : in-memory SQLite (StaticPool) for pure async/DB tests.
- ``session``: an async session on that DB.
- ``client`` : a temp-file SQLite + TestClient (authed) for admin tests.

Both patch ``app.database.SessionLocal`` and its re-imports (web, seed, scenes,
tenancy) so every code path hits the test database.
"""
from __future__ import annotations

import os
import tempfile

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool
from starlette.testclient import TestClient

from app import database
from app.models import Base

_MODULES = [
    "app.web",
    "app.seed",
    "app.bot.scenes.common",
    "app.bot.scenes.faq",
    "app.bot.scenes.lead",
    "app.bot.scenes.onboarding",
    "app.bot.tenancy",
]


def _patch_session_factories(Session) -> dict:
    """Point every module's ``SessionLocal`` at the test factory. Returns saves."""
    import importlib

    saves = {database: ("SessionLocal", database.SessionLocal)}
    database.SessionLocal = Session
    for modpath in _MODULES:
        mod = importlib.import_module(modpath)
        if hasattr(mod, "SessionLocal"):
            saves[mod] = ("SessionLocal", getattr(mod, "SessionLocal"))
            setattr(mod, "SessionLocal", Session)
    return saves


def _restore(saves, engine) -> None:
    database.engine = engine
    for mod, (attr, old) in saves.items():
        setattr(mod, attr, old)


@pytest_asyncio.fixture
async def db():
    """In-memory SQLite shared via StaticPool (single event loop)."""
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    Session = async_sessionmaker(engine, expire_on_commit=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    old_engine = database.engine
    saves = _patch_session_factories(Session)
    try:
        yield Session
    finally:
        _restore(saves, old_engine)
        await engine.dispose()


@pytest_asyncio.fixture
async def session(db):
    async with db() as s:
        yield s


@pytest.fixture
def client():
    """Temp-file SQLite + authed TestClient (file DB survives cross-loop use)."""
    from app import seed
    from app.web import app

    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    url = f"sqlite+aiosqlite:///{path.replace(chr(92), '/')}"
    engine = create_async_engine(url)
    Session = async_sessionmaker(engine, expire_on_commit=False)

    old_engine = database.engine
    saves = _patch_session_factories(Session)  # patch BEFORE seeding

    import asyncio

    async def setup():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        await seed.seed_if_empty()  # uses patched SessionLocal -> temp DB

    asyncio.run(setup())

    c = TestClient(app)
    c.post("/login", data={"password": "admin"})
    try:
        yield c
    finally:
        _restore(saves, old_engine)
        c.close()
        asyncio.run(engine.dispose())
        try:
            os.remove(path)
        except OSError:
            pass
