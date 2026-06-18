"""Provisioning service — a managed bot is stored with its token encrypted."""
from sqlalchemy import select

from app.bot.provisioning import store_provisioned_bot
from app.crypto import can_decrypt, decrypt_token
from app.models import ChildBot


async def test_store_provisioned_bot(session):
    tenant = await store_provisioned_bot(
        session,
        owner_user_id=42,
        new_bot_user_id=999,
        new_bot_username="mybiz_bot",
        new_bot_name="My Biz",
        token="999:SECRET-TOKEN",
    )
    assert tenant.id
    assert tenant.is_demo is False
    assert tenant.owner_user_id == 42
    assert tenant.slug == "mybiz_bot"

    cb = (
        await session.execute(
            select(ChildBot).where(ChildBot.tenant_id == tenant.id)
        )
    ).scalar_one()
    assert cb.bot_user_id == 999
    assert cb.username == "mybiz_bot"
    # Token is encrypted at rest and decryptable.
    assert cb.token_encrypted != "999:SECRET-TOKEN"
    assert can_decrypt(cb.token_encrypted) is True
    assert decrypt_token(cb.token_encrypted) == "999:SECRET-TOKEN"


async def test_store_provisioned_bot_slug_without_username(session):
    tenant = await store_provisioned_bot(
        session,
        owner_user_id=1,
        new_bot_user_id=12345,
        new_bot_username=None,
        new_bot_name=None,
        token="12345:T",
    )
    assert tenant.slug == "bot-12345"
    assert tenant.name == "New tenant"
