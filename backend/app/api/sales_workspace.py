"""HubSpot-style Sales Workspace summary + Agent Hub attention queue."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import AuthContext, get_auth_context
from app.auth.rbac import require_permission
from app.db.models.calendar_event import CalendarEvent
from app.db.models.company import Company
from app.db.models.contact import Contact
from app.db.models.crm_activity import CrmActivity
from app.db.models.crm_task import CrmTask
from app.db.models.deal import Deal
from app.deps import get_db

router = APIRouter(prefix="/v1/sales", tags=["sales-workspace"])


def _day_bounds(now: datetime | None = None) -> tuple[datetime, datetime]:
    now = now or datetime.now(timezone.utc)
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    end = start + timedelta(days=1)
    return start, end


@router.get("/summary")
async def sales_summary(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "contacts.read")
    start, end = _day_bounds()
    now = datetime.now(timezone.utc)

    tasks_due_today = await db.scalar(
        select(func.count())
        .select_from(CrmTask)
        .where(
            CrmTask.tenant_id == ctx.tenant_id,
            CrmTask.soft_deleted_at.is_(None),
            CrmTask.status.notin_(["completed", "deferred"]),
            CrmTask.due_at.is_not(None),
            CrmTask.due_at >= start,
            CrmTask.due_at < end,
        )
    )
    tasks_overdue = await db.scalar(
        select(func.count())
        .select_from(CrmTask)
        .where(
            CrmTask.tenant_id == ctx.tenant_id,
            CrmTask.soft_deleted_at.is_(None),
            CrmTask.status.notin_(["completed", "deferred"]),
            CrmTask.due_at.is_not(None),
            CrmTask.due_at < start,
        )
    )
    tasks_high = await db.scalar(
        select(func.count())
        .select_from(CrmTask)
        .where(
            CrmTask.tenant_id == ctx.tenant_id,
            CrmTask.soft_deleted_at.is_(None),
            CrmTask.status.notin_(["completed", "deferred"]),
            func.lower(CrmTask.priority) == "high",
        )
    )
    meetings_today = await db.scalar(
        select(func.count())
        .select_from(CalendarEvent)
        .where(
            CalendarEvent.tenant_id == ctx.tenant_id,
            CalendarEvent.starts_at >= start,
            CalendarEvent.starts_at < end,
        )
    )
    activities_today = await db.scalar(
        select(func.count())
        .select_from(CrmActivity)
        .where(
            CrmActivity.tenant_id == ctx.tenant_id,
            CrmActivity.occurred_at >= start,
            CrmActivity.occurred_at < end,
        )
    )
    deals_open = await db.scalar(
        select(func.count())
        .select_from(Deal)
        .where(
            Deal.tenant_id == ctx.tenant_id,
            Deal.soft_deleted_at.is_(None),
            Deal.status == "open",
        )
    )
    deals_missing_amount = await db.scalar(
        select(func.count())
        .select_from(Deal)
        .where(
            Deal.tenant_id == ctx.tenant_id,
            Deal.soft_deleted_at.is_(None),
            Deal.status == "open",
            or_(Deal.amount.is_(None), Deal.amount == 0),
        )
    )
    unowned_companies = await db.scalar(
        select(func.count())
        .select_from(Company)
        .where(
            Company.tenant_id == ctx.tenant_id,
            Company.soft_deleted_at.is_(None),
            Company.owner_user_id.is_(None),
        )
    )
    unowned_contacts = await db.scalar(
        select(func.count())
        .select_from(Contact)
        .where(
            Contact.tenant_id == ctx.tenant_id,
            Contact.soft_deleted_at.is_(None),
            Contact.owner_user_id.is_(None),
        )
    )

    upcoming_meetings = (
        await db.scalars(
            select(CalendarEvent)
            .where(
                CalendarEvent.tenant_id == ctx.tenant_id,
                CalendarEvent.starts_at >= now,
            )
            .order_by(CalendarEvent.starts_at.asc())
            .limit(5)
        )
    ).all()

    return {
        "tasks_due_today": int(tasks_due_today or 0),
        "tasks_overdue": int(tasks_overdue or 0),
        "tasks_high_priority": int(tasks_high or 0),
        "meetings_today": int(meetings_today or 0),
        "activities_today": int(activities_today or 0),
        "deals_open": int(deals_open or 0),
        "deals_missing_amount": int(deals_missing_amount or 0),
        "unowned_companies": int(unowned_companies or 0),
        "unowned_contacts": int(unowned_contacts or 0),
        "upcoming_meetings": [
            {
                "id": str(e.id),
                "title": e.title,
                "starts_at": e.starts_at.isoformat() if e.starts_at else None,
                "ends_at": e.ends_at.isoformat() if e.ends_at else None,
                "contact_id": str(e.contact_id) if e.contact_id else None,
            }
            for e in upcoming_meetings
        ],
    }


@router.get("/attention")
async def sales_attention(
    ctx: AuthContext = Depends(get_auth_context),
    limit: int = Query(default=10, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
):
    """Agent Hub / Automation 'Needs attention' queue from live CRM data."""
    await require_permission(ctx, db, "contacts.read")
    items: list[dict] = []

    unowned_cos = (
        await db.scalars(
            select(Company)
            .where(
                Company.tenant_id == ctx.tenant_id,
                Company.soft_deleted_at.is_(None),
                Company.owner_user_id.is_(None),
            )
            .order_by(Company.updated_at.desc())
            .limit(limit)
        )
    ).all()
    for c in unowned_cos:
        items.append(
            {
                "kind": "unowned_company",
                "title": f"Route unowned company: {c.name}",
                "reason": "Company has no owner and may miss follow-up.",
                "href": f"/app/companies/{c.id}",
                "record_id": str(c.id),
            }
        )

    unowned_cts = (
        await db.scalars(
            select(Contact)
            .where(
                Contact.tenant_id == ctx.tenant_id,
                Contact.soft_deleted_at.is_(None),
                Contact.owner_user_id.is_(None),
            )
            .order_by(Contact.updated_at.desc())
            .limit(limit)
        )
    ).all()
    for c in unowned_cts:
        label = c.full_name or c.email or c.phone_e164 or "Contact"
        items.append(
            {
                "kind": "unowned_contact",
                "title": f"Route unowned contact: {label}",
                "reason": "Contact is unowned and could miss timely follow-up.",
                "href": f"/app/contacts/{c.id}",
                "record_id": str(c.id),
            }
        )

    missing_amt = (
        await db.scalars(
            select(Deal)
            .where(
                Deal.tenant_id == ctx.tenant_id,
                Deal.soft_deleted_at.is_(None),
                Deal.status == "open",
                or_(Deal.amount.is_(None), Deal.amount == 0),
            )
            .order_by(Deal.updated_at.desc())
            .limit(limit)
        )
    ).all()
    for d in missing_amt:
        items.append(
            {
                "kind": "deal_missing_amount",
                "title": f"Assign amount: {d.name}",
                "reason": "Open deal lacks an amount — pipeline forecasting is incomplete.",
                "href": f"/app/deals/{d.id}",
                "record_id": str(d.id),
            }
        )

    return {"items": items[: max(limit, 15)], "total": len(items)}
