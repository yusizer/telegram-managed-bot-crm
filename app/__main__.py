"""Entrypoint: run the manager bot + child-bot supervisor alongside the
FastAPI admin (uvicorn) in a single process.
"""
from __future__ import annotations

import asyncio
import logging
import os

import uvicorn

from .bot.manager import build_manager
from .bot.supervisor import load_and_spawn_all, running_count
from .config import settings
from .database import init_db
from .seed import seed_if_empty
from .web import app as web_app

log = logging.getLogger("managed-bot-crm")


async def _run_bots() -> None:
    bot, dp = build_manager()
    await bot.delete_webhook(drop_pending_updates=True)
    n = await load_and_spawn_all()
    log.info("started manager bot; spawned %d child bot(s); running=%d", n, running_count())
    try:
        await dp.start_polling(bot)
    except asyncio.CancelledError:
        pass


async def _main() -> None:
    await init_db()
    await seed_if_empty()

    bot_task = asyncio.create_task(_run_bots(), name="bots")

    config = uvicorn.Config(
        web_app,
        host=settings.web_host,
        port=int(os.environ.get("PORT", settings.web_port)),
        log_level="info",
    )
    server = uvicorn.Server(config)
    # We drive the loop ourselves; avoid uvicorn's signal handlers clashing.
    server.install_signal_handlers = lambda: None  # type: ignore[method-assign]

    try:
        await server.serve()
    finally:
        bot_task.cancel()
        try:
            await bot_task
        except asyncio.CancelledError:
            pass


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    asyncio.run(_main())


if __name__ == "__main__":
    main()
