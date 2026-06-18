"""Webhook ingress — secret-token gate + update feed.

Webhook mode keeps the bot alive on Render free (the web service spins down
between requests, which breaks long-polling). These tests pin the two things
that must hold: a wrong secret is rejected, a valid Telegram update is accepted
and fed to the dispatcher without error.
"""
from __future__ import annotations

from app.config import settings


def _sample_update() -> dict:
    return {
        "update_id": 1,
        "message": {
            "message_id": 1,
            "from": {"id": 1, "is_bot": False, "first_name": "T"},
            "chat": {"id": 1, "type": "private"},
            "date": 0,
            "text": "/demo",
            "entities": [{"offset": 0, "length": 5, "type": "bot_command"}],
        },
    }


def test_webhook_rejects_bad_secret(client):
    res = client.post(
        "/bot/webhook",
        json=_sample_update(),
        headers={"x-telegram-bot-api-secret-token": "wrong"},
    )
    assert res.status_code == 401


def test_webhook_accepts_valid_secret(client):
    res = client.post(
        "/bot/webhook",
        json=_sample_update(),
        headers={"x-telegram-bot-api-secret-token": settings.effective_webhook_secret},
    )
    assert res.status_code == 200
    assert res.json() == {"ok": True}
