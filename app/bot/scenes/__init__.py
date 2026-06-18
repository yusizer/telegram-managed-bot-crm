"""Shared inline keyboards + scene registration."""
from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def main_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📝 Оставить заявку", callback_data="lead:start")],
            [InlineKeyboardButton(text="❓ Задать вопрос", callback_data="faq:ask")],
        ]
    )


def register_all(dp, *, with_onboarding: bool = False) -> None:
    """Register every shared flow on a dispatcher.

    with_onboarding=True also wires the tenant setup wizard (used by a freshly
    provisioned real child bot's owner); demo bots skip it.
    """
    from .common import register_common
    from .faq import register_faq
    from .lead import register_lead

    register_common(dp)
    register_faq(dp)
    register_lead(dp)
    if with_onboarding:
        from .onboarding import register_onboarding

        register_onboarding(dp)
