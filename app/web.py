"""FastAPI admin panel — multi-tenant CRM dashboard.

Strict tenant isolation: every tenant-scoped query filters ``tenant_id``. Auth
is a simple session cookie (SessionMiddleware + admin password). Every mutating
action writes an AuditLog row.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

from fastapi import Depends, FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.middleware.sessions import SessionMiddleware

from .config import settings
from .database import SessionLocal, get_db, log_audit
from .models import AuditLog, ChildBot, FaqItem, Lead, Tenant

TEMPLATES_DIR = Path(__file__).parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

app = FastAPI(title="Managed Bot CRM — Admin", version="1.0.0")
app.add_middleware(SessionMiddleware, secret_key=settings.session_secret)


# ---------------- auth ----------------


def require_admin(request: Request) -> None:
    if not request.session.get("admin"):
        raise HTTPException(status_code=303, headers={"Location": "/login"})


@app.exception_handler(HTTPException)
async def _redirect_login(request: Request, exc: HTTPException):
    if exc.status_code == 303:
        return RedirectResponse(exc.headers.get("Location", "/login"), status_code=303)
    return HTMLResponse(str(exc.detail), status_code=exc.status_code)


@app.get("/health")
async def health():
    return {"status": "ok", "demo_mode": settings.demo_mode}


@app.post("/bot/webhook")
async def bot_webhook(request: Request):
    """Telegram posts updates here. Webhook mode keeps the bot alive on Render
    free (the service spins down between requests, which breaks long-polling)."""
    secret = request.headers.get("x-telegram-bot-api-secret-token", "")
    if secret != settings.effective_webhook_secret:
        raise HTTPException(status_code=401, detail="bad secret token")
    # Lazy import so the admin app stays light (tests import app.web without the bot graph).
    from aiogram.types import Update

    from .bot.manager import manager_bot, manager_dp

    update = Update.model_validate(await request.json())
    await manager_dp.feed_update(manager_bot, update)
    return {"ok": True}


@app.get("/login", response_class=HTMLResponse)
async def login_form(request: Request):
    return templates.TemplateResponse(request, "login.html", {"error": None})


@app.post("/login")
async def login_submit(request: Request, password: str = Form(...)):
    if password == settings.admin_password:
        request.session["admin"] = True
        return RedirectResponse("/", status_code=303)
    return templates.TemplateResponse(
        request, "login.html", {"error": "Неверный пароль"}
    )


@app.get("/logout")
async def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/login", status_code=303)


# ---------------- helpers ----------------


async def _get_tenant(session: AsyncSession, tenant_id: int) -> Tenant:
    tenant = await session.get(Tenant, tenant_id)
    if tenant is None:
        raise HTTPException(status_code=404, detail="Tenant not found")
    return tenant


def _last_7_days_counts(leads: list[Lead]) -> list[dict]:
    """Real metric: leads captured per day over the last 7 days."""
    today = datetime.now().date()
    buckets = {today - timedelta(days=i): 0 for i in range(6, -1, -1)}
    for lead in leads:
        d = lead.created_at.date() if lead.created_at else None
        if d in buckets:
            buckets[d] += 1
    return [{"day": d.isoformat(), "count": c} for d, c in buckets.items()]


# ---------------- views ----------------


@app.get("/", response_class=HTMLResponse)
async def index(request: Request, _=Depends(require_admin), db: AsyncSession = Depends(get_db)):
    rows = (
        await db.execute(select(Tenant).order_by(desc(Tenant.created_at)))
    ).scalars().all()
    tenants = []
    for t in rows:
        total = (
            await db.execute(
                select(func.count(Lead.id)).where(Lead.tenant_id == t.id)
            )
        ).scalar_one()
        new = (
            await db.execute(
                select(func.count(Lead.id)).where(
                    Lead.tenant_id == t.id, Lead.status == "new"
                )
            )
        ).scalar_one()
        has_bot = (
            await db.execute(
                select(func.count(ChildBot.id)).where(ChildBot.tenant_id == t.id)
            )
        ).scalar_one()
        tenants.append(
            {"tenant": t, "total": total, "new": new, "has_bot": has_bot > 0}
        )
    return templates.TemplateResponse(
        request, "index.html", {"tenants": tenants}
    )


@app.get("/tenant/{tenant_id}", response_class=HTMLResponse)
async def tenant_detail(
    tenant_id: int,
    request: Request,
    _=Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    tenant = await _get_tenant(db, tenant_id)
    leads = list(
        (
            await db.execute(
                select(Lead).where(Lead.tenant_id == tenant_id).order_by(desc(Lead.created_at))
            )
        ).scalars().all()
    )
    faqs = list(
        (
            await db.execute(
                select(FaqItem).where(FaqItem.tenant_id == tenant_id).order_by(FaqItem.id)
            )
        ).scalars().all()
    )
    by_status = {
        s: sum(1 for l in leads if l.status == s) for s in ("new", "contacted", "closed")
    }
    return templates.TemplateResponse(
        request,
        "tenant.html",
        {
            "tenant": tenant,
            "leads": leads,
            "faqs": faqs,
            "by_status": by_status,
            "per_day": _last_7_days_counts(leads),
            "total": len(leads),
        },
    )


@app.post("/tenant/{tenant_id}/faq")
async def faq_create(
    tenant_id: int,
    request: Request,
    _=Depends(require_admin),
    question: str = Form(...),
    answer: str = Form(...),
    db: AsyncSession = Depends(get_db),
):
    await _get_tenant(db, tenant_id)  # isolation: 404 if not found
    db.add(FaqItem(tenant_id=tenant_id, question=question.strip(), answer=answer.strip()))
    await log_audit(db, tenant_id=tenant_id, actor="admin", action="faq.create",
                    detail=question.strip()[:80])
    await db.commit()
    return RedirectResponse(f"/tenant/{tenant_id}", status_code=303)


@app.post("/tenant/{tenant_id}/faq/{faq_id}/delete")
async def faq_delete(
    tenant_id: int,
    faq_id: int,
    request: Request,
    _=Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    # Isolation: load by (id, tenant_id) — never trust id alone.
    faq = (
        await db.execute(
            select(FaqItem).where(FaqItem.id == faq_id, FaqItem.tenant_id == tenant_id)
        )
    ).scalar_one_or_none()
    if faq is None:
        raise HTTPException(status_code=404, detail="FAQ not found")
    await db.delete(faq)
    await log_audit(db, tenant_id=tenant_id, actor="admin", action="faq.delete",
                    detail=faq.question[:80])
    await db.commit()
    return RedirectResponse(f"/tenant/{tenant_id}", status_code=303)


@app.post("/lead/{lead_id}/status")
async def lead_status(
    lead_id: int,
    request: Request,
    _=Depends(require_admin),
    status: str = Form(...),
    db: AsyncSession = Depends(get_db),
):
    lead = await db.get(Lead, lead_id)
    if lead is None:
        raise HTTPException(status_code=404, detail="Lead not found")
    if status not in ("new", "contacted", "closed"):
        raise HTTPException(status_code=400, detail="Bad status")
    lead.status = status
    await log_audit(db, tenant_id=lead.tenant_id, actor="admin",
                    action="lead.status", detail=f"#{lead.id} -> {status}")
    await db.commit()
    return RedirectResponse(f"/tenant/{lead.tenant_id}", status_code=303)
