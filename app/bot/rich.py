"""Rich Messages (Bot API 10.1) — a poka-yoke HTML builder + streaming helpers.

The new Bot API 10.1 ``InputRichMessage`` accepts exactly one of ``html`` or
``markdown``. We build HTML and auto-escape all caller content so formatting can
never break on user input (a small ACI/poka-yoke detail).

Streaming flow (verified against the aiogram 3.29 docstrings):
  1. while generating -> ``send_rich_message_draft(chat_id, draft_id, rich)``
     shows an ephemeral 30-second preview (``draft_id`` is a bot-chosen int that
     identifies the streaming session);
  2. when finished    -> ``send_rich_message(chat_id, rich)`` persists the final
     message. The draft MUST be finalized this way.
"""
from __future__ import annotations

import asyncio
import itertools
from html import escape

from aiogram import Bot
from aiogram.types import InputRichMessage

_draft_counter = itertools.count(1)


def next_draft_id() -> int:
    """A bot-chosen id for one streaming session."""
    return next(_draft_counter)


def esc(text: str | None) -> str:
    """HTML-escape caller content (quote=False is fine for tag bodies)."""
    return escape(text or "", quote=False)


class Rich:
    """Minimal, safe builder for Rich Message HTML.

    Every piece of caller-supplied text is escaped; only the structural tags are
    inserted by us, so malformed/injected user input can't break the layout.
    """

    def __init__(self) -> None:
        self._parts: list[str] = []

    def heading(self, text: str) -> "Rich":
        self._parts.append(f"<b>{esc(text)}</b>")
        return self

    def paragraph(self, text: str) -> "Rich":
        self._parts.append(esc(text))
        return self

    def bold(self, text: str) -> "Rich":
        self._parts.append(f"<b>{esc(text)}</b>")
        return self

    def italic(self, text: str) -> "Rich":
        self._parts.append(f"<i>{esc(text)}</i>")
        return self

    def code(self, text: str, language: str = "") -> "Rich":
        if language:
            self._parts.append(
                f'<pre><code class="language-{esc(language)}">{esc(text)}</code></pre>'
            )
        else:
            self._parts.append(f"<pre><code>{esc(text)}</code></pre>")
        return self

    def inline_code(self, text: str) -> "Rich":
        self._parts.append(f"<code>{esc(text)}</code>")
        return self

    def quote(self, text: str) -> "Rich":
        self._parts.append(f"<blockquote>{esc(text)}</blockquote>")
        return self

    def link(self, text: str, url: str) -> "Rich":
        self._parts.append(f'<a href="{esc(url)}">{esc(text)}</a>')
        return self

    def list(self, items: list[str], ordered: bool = False) -> "Rich":
        tag = "ol" if ordered else "ul"
        body = "".join(f"<li>{esc(i)}</li>" for i in items)
        self._parts.append(f"<{tag}>{body}</{tag}>")
        return self

    def spacer(self) -> "Rich":
        self._parts.append("\n\n")
        return self

    def raw(self, html: str) -> "Rich":
        """Insert pre-built HTML (caller is responsible for escaping)."""
        self._parts.append(html)
        return self

    def build(self) -> str:
        return "\n".join(p for p in self._parts if p).strip()

    def to_input(self) -> InputRichMessage:
        return InputRichMessage(html=self.build())


def input_rich(html: str) -> InputRichMessage:
    return InputRichMessage(html=html)


def chunks_from_parts(parts: list[str]) -> list[str]:
    """Turn a list of complete HTML blocks into growing streaming chunks.

    Each ``parts[i]`` must be a self-contained block (e.g. ``<b>…</b>``, a
    ``<ul>…</ul>``). The result is the cumulative prefixes, so every chunk is
    valid HTML that grows toward the final message — exactly what
    ``sendRichMessageDraft`` wants.
    """
    chunks: list[str] = []
    acc: list[str] = []
    for p in parts:
        if not p:
            continue
        acc.append(p)
        chunks.append("\n".join(acc))
    return chunks or ["".join(parts)]


async def send_rich(
    bot: Bot, chat_id: int, html: str, **kwargs
) -> object:
    """Send a finalized rich message. Returns the sent Message."""
    return await bot.send_rich_message(
        chat_id=chat_id, rich_message=InputRichMessage(html=html), **kwargs
    )


async def stream_rich(
    bot: Bot,
    chat_id: int,
    draft_id: int,
    html_chunks: list[str],
    delay: float = 0.4,
) -> object:
    """Stream ``html_chunks`` as ephemeral drafts, then persist the final one.

    Each chunk should be a complete HTML document growing toward the final
    answer. Falls back to a single finalized send if drafts aren't accepted
    (e.g. in some group chats), so callers don't need to special-case it.
    """
    if not html_chunks:
        return await send_rich(bot, chat_id, "")

    for chunk in html_chunks:
        try:
            await bot.send_rich_message_draft(
                chat_id=chat_id,
                draft_id=draft_id,
                rich_message=InputRichMessage(html=chunk),
            )
        except Exception:
            # Drafts aren't supported in this chat — send the finalized message.
            return await send_rich(bot, chat_id, html_chunks[-1])
        if delay:
            await asyncio.sleep(delay)

    # Finalize: persist the complete message (drafts are ephemeral 30s previews).
    return await send_rich(bot, chat_id, html_chunks[-1])
