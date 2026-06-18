"""Seed demo tenants + sample leads/FAQ so the admin never looks empty.

Runs only when the tenants table is empty — safe on every startup and after a
container recycle (exactly when a visiting client would otherwise see a blank
dashboard).
"""
from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import func, select

from .database import SessionLocal
from .models import FaqItem, Lead, Tenant


async def seed_if_empty() -> None:
    async with SessionLocal() as session:
        count = (await session.execute(select(func.count(Tenant.id)))).scalar_one()
        if count:
            return

        now = datetime.now()

        cafe = Tenant(
            name="Cafe Nord",
            slug="cafe-nord",
            welcome_text="👋 Добро пожаловать в Cafe Nord! Оставьте заявку — мы перезвоним.",
            services="Бронирование столика\nЗаказ торта\nМероприятия",
            is_demo=True,
            created_at=now - timedelta(days=12),
        )
        studio = Tenant(
            name='Студия "Лоза"',
            slug="loza-studio",
            welcome_text="🌿 Студия Лоза. Запишитесь на услугу в пару касаний.",
            services="Стрижка\nМаникюр\nМассаж",
            is_demo=True,
            created_at=now - timedelta(days=20),
        )
        session.add_all([cafe, studio])
        await session.flush()

        leads = [
            Lead(tenant_id=cafe.id, name="Алиса", contact="@alice", service="Бронирование столика", note="На 4 человека, суббота 19:00", status="new", created_at=now - timedelta(days=1)),
            Lead(tenant_id=cafe.id, name="Bob", contact="bob@mail.com", service="Заказ торта", note="Торт на день рождения, шоколадный", status="contacted", created_at=now - timedelta(days=3)),
            Lead(tenant_id=cafe.id, name="Cafe Nord менеджер", contact="+998 90 123-45-67", service="Мероприятия", note="Корпоратив на 20 человек", status="closed", created_at=now - timedelta(days=9)),
            Lead(tenant_id=studio.id, name="Елена", contact="@elena_k", service="Стрижка", note="Женская стрижка, длинные волосы", status="new", created_at=now - timedelta(days=2)),
            Lead(tenant_id=studio.id, name="Дмитрий", contact="+998 91 000-11-22", service="Массаж", note="Массаж спины, 60 мин", status="contacted", created_at=now - timedelta(days=6)),
        ]
        session.add_all(leads)

        faqs = [
            FaqItem(tenant_id=cafe.id, question="Где вы находитесь?", answer="Ул. Северная 12, угол с Парковой. Парковка во дворе."),
            FaqItem(tenant_id=cafe.id, question="До которого часа работаете?", answer="Вс–Чт 09:00–22:00, Пт–Сб 09:00–00:00."),
            FaqItem(tenant_id=studio.id, question="Как записаться?", answer="Нажмите «Записаться» — бот подберёт свободное время."),
            FaqItem(tenant_id=studio.id, question="Можно ли отменить запись?", answer="Да, через /mybookings или написав нам за 2 часа."),
        ]
        session.add_all(faqs)
        await session.commit()
