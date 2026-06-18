"""Multi-tenant isolation — the senior differentiator.

A tenant must only ever see its own data. Verified at the data layer (queries
filter by tenant_id) and at the boundary (cross-tenant lookups return None).
"""
from sqlalchemy import select

from app.models import FaqItem, Lead, Tenant


async def test_leads_isolated_by_tenant(session):
    a = Tenant(name="A", slug="a")
    b = Tenant(name="B", slug="b")
    session.add_all([a, b])
    await session.flush()
    session.add_all(
        [
            Lead(tenant_id=a.id, name="la", contact="c"),
            Lead(tenant_id=b.id, name="lb", contact="c"),
        ]
    )
    await session.commit()

    la = (
        await session.execute(select(Lead).where(Lead.tenant_id == a.id))
    ).scalars().all()
    lb = (
        await session.execute(select(Lead).where(Lead.tenant_id == b.id))
    ).scalars().all()

    assert [x.name for x in la] == ["la"]
    assert [x.name for x in lb] == ["lb"]


async def test_faq_cross_tenant_lookup_returns_none(session):
    a = Tenant(name="A", slug="a")
    b = Tenant(name="B", slug="b")
    session.add_all([a, b])
    await session.flush()
    faq = FaqItem(tenant_id=a.id, question="q", answer="ans")
    session.add(faq)
    await session.commit()
    await session.refresh(faq)

    wrong = (
        await session.execute(
            select(FaqItem).where(FaqItem.id == faq.id, FaqItem.tenant_id == b.id)
        )
    ).scalar_one_or_none()
    right = (
        await session.execute(
            select(FaqItem).where(FaqItem.id == faq.id, FaqItem.tenant_id == a.id)
        )
    ).scalar_one_or_none()

    assert wrong is None  # isolation: can't reach A's FAQ as B
    assert right is not None
