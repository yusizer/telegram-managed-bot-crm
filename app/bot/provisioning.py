"""Provisioning service — persists a newly created managed bot.

Kept separate from the manager handler so the data-layer logic (tenant + child
bot row, token encrypted at rest) is unit-testable without hitting the Telegram
API. The handler only does the network call (``get_managed_bot_token``) and
spawning.
"""
from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from ..crypto import encrypt_token
from ..models import ChildBot, Tenant


async def store_provisioned_bot(
    session: AsyncSession,
    *,
    owner_user_id: int,
    new_bot_user_id: int,
    new_bot_username: str | None,
    new_bot_name: str | None,
    token: str,
) -> Tenant:
    """Create a Tenant + ChildBot row for a freshly provisioned managed bot.

    The token is Fernet-encrypted before it ever touches the database.
    Returns the new tenant (id populated). Caller is responsible for commit();
    here we flush so the id is available and let the caller commit.
    """
    slug = new_bot_username or f"bot-{new_bot_user_id}"
    tenant = Tenant(
        name=new_bot_name or "New tenant",
        slug=slug,
        owner_user_id=owner_user_id,
        is_demo=False,
    )
    session.add(tenant)
    await session.flush()

    session.add(
        ChildBot(
            tenant_id=tenant.id,
            bot_user_id=new_bot_user_id,
            username=new_bot_username or "",
            token_encrypted=encrypt_token(token),
            active=True,
        )
    )
    await session.commit()
    return tenant
