"""Tenant-wide CRM Activity Feed (HubSpot Sales Activity Feed)."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import AuthContext, get_auth_context
from app.auth.rbac import require_permission
from app.crm.service import timeline_category
from app.db.models.contact import Contact
from app.db.models.crm_activity import CrmActivity
from app.deps import get_db

router = APIRouter(prefix="/v1/activity", tags=["activity"])


@router.get("")
async def list_activity_feed(
    ctx: AuthContext = Depends(get_auth_context),
    q: str | None = Query(default=None),
    activity_type: str | None = Query(default=None),
    before: datetime | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "activities.read")
    stmt = (
        select(CrmActivity, Contact)
        .join(Contact, Contact.id == CrmActivity.contact_id)
        .where(
            CrmActivity.tenant_id == ctx.tenant_id,
            Contact.tenant_id == ctx.tenant_id,
        )
    )
    if before is not None:
        stmt = stmt.where(CrmActivity.occurred_at < before)
    if activity_type and activity_type.strip():
        wanted = {
            t.strip().lower()
            for t in activity_type.split(",")
            if t.strip()
        }
        # Expand category shortcuts so "email" includes open/click tracking events.
        expanded: set[str] = set()
        for t in wanted:
            expanded.add(t)
            if t == "email":
                expanded.update(
                    {"email", "email_open", "email_click", "email_sent", "email_revisit"}
                )
            elif t == "task":
                expanded.update({"task", "task_completed"})
            elif t == "meeting":
                expanded.update({"meeting", "calendar"})
            elif t == "system":
                expanded.update(
                    {"system", "lifecycle_change", "workflow", "workflow_executed"}
                )
        if expanded:
            stmt = stmt.where(
                func.lower(CrmActivity.activity_type).in_(expanded)
            )
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Contact.full_name.ilike(like),
                Contact.email.ilike(like),
                CrmActivity.subject.ilike(like),
                CrmActivity.body.ilike(like),
            )
        )

    rows = (
        await db.execute(
            stmt.order_by(CrmActivity.occurred_at.desc()).limit(limit + 1)
        )
    ).all()
    has_more = len(rows) > limit
    rows = rows[:limit]

    items = []
    for activity, contact in rows:
        items.append(
            {
                "id": str(activity.id),
                "activity_type": activity.activity_type,
                "category": timeline_category(activity.activity_type),
                "subject": activity.subject,
                "body": activity.body,
                "occurred_at": activity.occurred_at.isoformat()
                if activity.occurred_at
                else None,
                "source_type": activity.source_type,
                "contact": {
                    "id": str(contact.id),
                    "full_name": contact.full_name,
                    "email": contact.email,
                    "phone_e164": contact.phone_e164,
                },
                "company_id": str(activity.company_id)
                if activity.company_id
                else None,
                "metadata": activity.metadata_json,
            }
        )

    next_before = None
    if has_more and items:
        next_before = items[-1]["occurred_at"]

    return {
        "items": items,
        "next_before": next_before,
        "total": len(items),
    }
