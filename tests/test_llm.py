"""Demo-mode answer engine — retrieval + Rich chunks (pure)."""
from app import llm
from app.models import FaqItem, Lead


def _faq(q, a):
    return FaqItem(id=1, tenant_id=1, question=q, answer=a)


def test_answer_faq_matches():
    faqs = [_faq("Where are you located?", "12 North Street.")]
    ans = llm.answer_faq("where are you located", faqs)
    assert ans.matched is not None
    assert "North" in ans.answer
    assert ans.score > 0.18


def test_answer_faq_no_match_returns_handoff():
    faqs = [_faq("Where are you located?", "12 North Street.")]
    ans = llm.answer_faq("weather on mars today", faqs)
    assert ans.matched is None
    assert ans.answer == ""


def test_lead_confirmation_chunks_grow():
    lead = Lead(id=5, tenant_id=1, name="Al", contact="@a", service="S", note="n")
    ch = llm.lead_confirmation_chunks(lead)
    assert len(ch) == 4
    assert "5" in ch[-1]  # final chunk contains the lead id


def test_faq_answer_chunks_match_multi():
    faqs = [_faq("Hours?", "We open at nine. We close at ten.")]
    ans = llm.answer_faq("hours", faqs)
    ch = llm.faq_answer_chunks("hours", ans)
    assert len(ch) >= 2  # streamed sentence-by-sentence


def test_faq_answer_chunks_no_match_single():
    ans = llm.FaqAnswer(answer="", matched=None, score=0.0)
    assert len(llm.faq_answer_chunks("x", ans)) == 1
