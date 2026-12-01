"""Synthesize guided actions from live CRM rules (mirrors sales attention queue)."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.company import Company
from app.db.models.contact import Contact
from app.db.models.crm_task import CrmTask
from app.db.models.deal import Deal
from app.db.models.sales_workspace import GuidedAction


def _action_hint_for_task_type(task_type: str) -> str:
    t = (task_type or "todo").lower()
    if t in ("call",):
        return "call"
    if t in ("email", "manual_email", "linkedin_inmail", "linkedin_connection"):
        return "email"
    return "general"


async def synthesize_guided_actions(
    db: AsyncSession,
    tenant_id: str,
    user_id: uuid.UUID | None,
    *,
    limit: int = 30,
) -> list[GuidedAction]:
    """Build open guided-action rows from CRM heuristics; caller commits."""
    now = datetime.now(timezone.utc)
    start_today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    stale_cutoff = now - timedelta(days=14)
    created: list[GuidedAction] = []

    unowned_cos = (
        await db.scalars(
            select(Company)
            .where(
                Company.tenant_id == tenant_id,
                Company.soft_deleted_at.is_(None),
                Company.owner_user_id.is_(None),
            )
            .order_by(Company.updated_at.desc())
            .limit(limit)
        )
    ).all()
    for c in unowned_cos:
        created.append(
            GuidedAction(
                tenant_id=tenant_id,
                user_id=user_id,
                action_type="unowned_company",
                title=f"Route unowned company: {c.name}",
                reason="Company has no owner and may miss follow-up.",
                status="open",
                category="prospecting",
                href=f"/app/companies/{c.id}",
                record_type="company",
                record_id=c.id,
                expires_at=now + timedelta(days=7),
            )
        )

    unowned_cts = (
        await db.scalars(
            select(Contact)
            .where(
                Contact.tenant_id == tenant_id,
                Contact.soft_deleted_at.is_(None),
                Contact.owner_user_id.is_(None),
            )
            .order_by(Contact.updated_at.desc())
            .limit(limit)
        )
    ).all()
    for c in unowned_cts:
        label = c.full_name or c.email or c.phone_e164 or "Contact"
        created.append(
            GuidedAction(
                tenant_id=tenant_id,
                user_id=user_id,
                action_type="unowned_contact",
                title=f"Route unowned contact: {label}",
                reason="Contact is unowned and could miss timely follow-up.",
                status="open",
                category="prospecting",
                href=f"/app/contacts/{c.id}",
                record_type="contact",
                record_id=c.id,
                expires_at=now + timedelta(days=7),
            )
        )

    missing_amt = (
        await db.scalars(
            select(Deal)
            .where(
                Deal.tenant_id == tenant_id,
                Deal.soft_deleted_at.is_(None),
                Deal.status == "open",
                or_(Deal.amount.is_(None), Deal.amount == 0),
            )
            .order_by(Deal.updated_at.desc())
            .limit(limit)
        )
    ).all()
    for d in missing_amt:
        created.append(
            GuidedAction(
                tenant_id=tenant_id,
                user_id=user_id,
                action_type="deal_missing_amount",
                title=f"Assign amount: {d.name}",
                reason="Open deal lacks an amount — pipeline forecasting is incomplete.",
                status="open",
                category="deal",
                href=f"/app/deals/{d.id}",
                record_type="deal",
                record_id=d.id,
                expires_at=now + timedelta(days=7),
            )
        )

    overdue_tasks = (
        await db.scalars(
            select(CrmTask)
            .where(
                CrmTask.tenant_id == tenant_id,
                CrmTask.soft_deleted_at.is_(None),
                CrmTask.status.notin_(["completed", "deferred"]),
                CrmTask.due_at.is_not(None),
                CrmTask.due_at < start_today,
            )
            .order_by(CrmTask.due_at.asc())
            .limit(limit)
        )
    ).all()
    for t in overdue_tasks:
        created.append(
            GuidedAction(
                tenant_id=tenant_id,
                user_id=user_id,
                action_type="overdue_task",
                title=f"Complete overdue task: {t.title}",
                reason="Task is past due.",
                status="open",
                category="all",
                href=f"/app/tasks?task={t.id}",
                record_type="task",
                record_id=t.id,
                expires_at=now + timedelta(days=3),
            )
        )

    stalled = (
        await db.scalars(
            select(Deal)
            .where(
                Deal.tenant_id == tenant_id,
                Deal.soft_deleted_at.is_(None),
                Deal.status == "open",
                Deal.updated_at < stale_cutoff,
            )
            .order_by(Deal.updated_at.asc())
            .limit(limit)
        )
    ).all()
    for d in stalled:
        created.append(
            GuidedAction(
                tenant_id=tenant_id,
                user_id=user_id,
                action_type="stalled_deal",
                title=f"Re-engage stalled deal: {d.name}",
                reason="Open deal has had no update in 14+ days.",
                status="open",
                category="deal",
                href=f"/app/deals/{d.id}",
                record_type="deal",
                record_id=d.id,
                expires_at=now + timedelta(days=7),
            )
        )

    for row in created:
        db.add(row)
    return created


async def ensure_guided_actions_fresh(
    db: AsyncSession,
    tenant_id: str,
    user_id: uuid.UUID | None,
    *,
    stale_after: timedelta = timedelta(hours=6),
) -> None:
    """If no open actions or newest is stale, regenerate."""
    newest = await db.scalar(
        select(func.max(GuidedAction.created_at)).where(
            GuidedAction.tenant_id == tenant_id,
            GuidedAction.status == "open",
            or_(
                GuidedAction.user_id == user_id,
                GuidedAction.user_id.is_(None),
            ),
        )
    )
    open_count = await db.scalar(
        select(func.count())
        .select_from(GuidedAction)
        .where(
            GuidedAction.tenant_id == tenant_id,
            GuidedAction.status == "open",
            or_(
                GuidedAction.user_id == user_id,
                GuidedAction.user_id.is_(None),
            ),
        )
    )
    now = datetime.now(timezone.utc)
    needs_refresh = not open_count or (
        newest is not None and (now - newest) > stale_after
    )
    if not needs_refresh:
        return
    if newest is not None and (now - newest) > stale_after:
        stale_rows = (
            await db.scalars(
                select(GuidedAction).where(
                    GuidedAction.tenant_id == tenant_id,
                    GuidedAction.status == "open",
                    or_(
                        GuidedAction.user_id == user_id,
                        GuidedAction.user_id.is_(None),
                    ),
                )
            )
        ).all()
        for row in stale_rows:
            row.status = "dismissed"
    elif not open_count:
        pass
    await synthesize_guided_actions(db, tenant_id, user_id)


def guided_action_item(ga: GuidedAction) -> dict:
    return {
        "id": str(ga.id),
        "action_type": ga.action_type,
        "title": ga.title,
        "reason": ga.reason,
        "status": ga.status,
        "category": ga.category,
        "href": ga.href,
        "record_type": ga.record_type,
        "record_id": str(ga.record_id) if ga.record_id else None,
        "expires_at": ga.expires_at.isoformat() if ga.expires_at else None,
        "feedback_json": ga.feedback_json,
        "created_at": ga.created_at.isoformat() if ga.created_at else None,
    }


def task_action_hint(task_type: str) -> str:
    return _action_hint_for_task_type(task_type)