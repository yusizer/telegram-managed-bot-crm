"""Demo-mode answer engine (no external API key).

RAG-lite retrieval over a tenant's FAQ KB using simple token-overlap scoring,
plus Rich Message builders for the bot's replies. Everything is a pure function
so it's trivially unit-testable.

When ``OPENAI_API_KEY`` is added later, ``answer_faq`` is the single swap-in
point: replace the scoring with an LLM call grounded on the same FaqItems.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .bot.rich import Rich, chunks_from_parts
from .models import FaqItem, Lead

_WORD_RE = re.compile(r"[A-Za-zА-Яа-я0-9]+")


def _tokens(text: str) -> set[str]:
    return {w.lower() for w in _WORD_RE.findall(text or "")}


def _score(question: str, faq: FaqItem) -> float:
    """Overlap coefficient: fraction of the question's tokens found in the FAQ.

    Better than Jaccard for short user questions (a 1-word question that hits
    should score high, not be drowned by a long answer).
    """
    q = _tokens(question)
    if not q:
        return 0.0
    f = _tokens(faq.question) | _tokens(faq.answer)
    if not f:
        return 0.0
    return len(q & f) / len(q)


@dataclass
class FaqAnswer:
    answer: str
    matched: FaqItem | None
    score: float


def answer_faq(question: str, faqs: list[FaqItem], threshold: float = 0.18) -> FaqAnswer:
    """Best-matching FAQ answer, or a graceful human-handoff fallback."""
    best: FaqItem | None = None
    best_score = 0.0
    for faq in faqs:
        s = _score(question, faq)
        if s > best_score:
            best, best_score = faq, s
    if best is not None and best_score >= threshold:
        return FaqAnswer(answer=best.answer, matched=best, score=best_score)
    return FaqAnswer(answer="", matched=None, score=best_score)


# ---------------- Rich builders ----------------


def lead_confirmation(lead: Lead) -> Rich:
    """Rich confirmation shown after a lead is captured."""
    r = Rich()
    r.heading(f"✅ Заявка #{lead.id} принята")
    r.paragraph(f"Спасибо, {lead.name}! Мы свяжемся с вами в ближайшее время.")
    r.spacer()
    r.bold("Детали заявки:")
    items = [f"Услуга: {lead.service or '—'}", f"Контакт: {lead.contact}"]
    if lead.note:
        items.append(f"Комментарий: {lead.note}")
    r.list(items)
    return r


def faq_answer_rich(question: str, ans: FaqAnswer) -> Rich:
    r = Rich()
    r.heading("💡 Ответ")
    if ans.matched is not None:
        r.paragraph(ans.answer)
        r.spacer()
        r.italic(f"По вопросу: {question}")
    else:
        r.paragraph(
            "Точного ответа в базе нет. Я передал ваш вопрос менеджеру — "
            "мы ответим в этой переписке."
        )
        r.spacer()
        r.bold("Хотите оставить заявку? Нажмите «Оставить заявку» ниже.")
    return r


def handoff() -> Rich:
    r = Rich()
    r.heading("📞 Передача менеджеру")
    r.paragraph("Я переключаю вас на человека. Оставайтесь в чате — отвечу в течение дня.")
    return r


def welcome_rich(tenant_name: str, welcome_text: str) -> Rich:
    r = Rich()
    r.heading(f"👋 {tenant_name}")
    r.paragraph(welcome_text)
    return r


# ---------------- Streaming helpers ----------------


def lead_confirmation_chunks(lead: Lead) -> list[str]:
    """Growing HTML chunks that simulate a streamed AI reply for a new lead."""
    r1 = Rich().heading(f"✅ Заявка #{lead.id} принята")
    r2 = Rich()
    r2.heading(f"✅ Заявка #{lead.id} принята")
    r2.paragraph(f"Спасибо, {lead.name}! Обрабатываю вашу заявку…")
    r3 = Rich()
    r3.heading(f"✅ Заявка #{lead.id} принята")
    r3.paragraph(f"Спасибо, {lead.name}! Мы свяжемся с вами в ближайшее время.")
    r3.bold("Детали заявки:")
    final = lead_confirmation(lead)
    return chunks_from_parts(
        [r1.build(), r2.build(), r3.build(), final.build()]
    )


def faq_answer_chunks(question: str, ans: FaqAnswer) -> list[str]:
    """Growing HTML chunks simulating a streamed FAQ answer."""
    if ans.matched is None:
        return [faq_answer_rich(question, ans).build()]
    r1 = Rich().heading("💡 Ответ")
    # Reveal the answer sentence by sentence for the streaming effect.
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", ans.answer) if s.strip()]
    parts = [r1.build()]
    acc = r1.build()
    for s in sentences:
        acc = f"{acc}\n{s}"
        parts.append(acc)
    parts.append(faq_answer_rich(question, ans).build())
    return chunks_from_parts(parts)
