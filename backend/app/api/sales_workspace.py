"""HubSpot-style Sales Workspace summary + Agent Hub attention queue."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from uuid import UUID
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
from app.db.models.sales_workspace import GuidedAction, SalesWorkspaceLayout
from app.db.models.sequence import Sequence, SequenceEnrollment
from app.crm.guided_actions import (
    ensure_guided_actions_fresh,
    guided_action_item,
    task_action_hint,
)
from app.deps import get_db

router = APIRouter(prefix="/v1/sales", tags=["sales-workspace"])


class WorkspaceLayoutPatch(BaseModel):
    card_order: list[str] | None = None
    collapsed_cards: list[str] | None = None


class GuidedActionFeedback(BaseModel):
    feedback: dict = Field(default_factory=dict)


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

    tomorrow_end = end + timedelta(days=1)
    tasks_due_tomorrow = await db.scalar(
        select(func.count())
        .select_from(CrmTask)
        .where(
            CrmTask.tenant_id == ctx.tenant_id,
            CrmTask.soft_deleted_at.is_(None),
            CrmTask.status.notin_(["completed", "deferred"]),
            CrmTask.due_at.is_not(None),
            CrmTask.due_at >= end,
            CrmTask.due_at < tomorrow_end,
        )
    )

    task_type_rows = (
        await db.execute(
            select(CrmTask.task_type, func.count())
            .where(
                CrmTask.tenant_id == ctx.tenant_id,
                CrmTask.soft_deleted_at.is_(None),
                CrmTask.status.notin_(["completed", "deferred"]),
            )
            .group_by(CrmTask.task_type)
        )
    ).all()
    tasks_by_type: dict[str, int] = {
        "todo": 0,
        "call": 0,
        "email": 0,
        "linkedin": 0,
    }
    for ttype, cnt in task_type_rows:
        key = (ttype or "todo").lower()
        if key in tasks_by_type:
            tasks_by_type[key] = int(cnt)
        elif "linkedin" in key:
            tasks_by_type["linkedin"] += int(cnt)
        else:
            tasks_by_type["todo"] += int(cnt)

    guided_actions_count = await db.scalar(
        select(func.count())
        .select_from(GuidedAction)
        .where(
            GuidedAction.tenant_id == ctx.tenant_id,
            GuidedAction.status == "open",
        )
    )
    sequences_active_count = await db.scalar(
        select(func.count())
        .select_from(SequenceEnrollment)
        .where(
            SequenceEnrollment.tenant_id == ctx.tenant_id,
            SequenceEnrollment.status == "active",
        )
    )
    stalled_cutoff = now - timedelta(days=14)
    stalled_deals_count = await db.scalar(
        select(func.count())
        .select_from(Deal)
        .where(
            Deal.tenant_id == ctx.tenant_id,
            Deal.soft_deleted_at.is_(None),
            Deal.status == "open",
            Deal.updated_at < stalled_cutoff,
        )
    )
    week_ago = now - timedelta(days=7)
    meeting_followups_count = await db.scalar(
        select(func.count())
        .select_from(CalendarEvent)
        .where(
            CalendarEvent.tenant_id == ctx.tenant_id,
            CalendarEvent.contact_id.is_not(None),
            CalendarEvent.ends_at.is_not(None),
            CalendarEvent.ends_at < now,
            CalendarEvent.ends_at >= week_ago,
        )
    )

    card_layout = None
    if ctx.user_id:
        layout = await db.scalar(
            select(SalesWorkspaceLayout).where(
                SalesWorkspaceLayout.tenant_id == ctx.tenant_id,
                SalesWorkspaceLayout.user_id == ctx.user_id,
            )
        )
        if layout:
            card_layout = {
                "card_order": layout.card_order or [],
                "collapsed_cards": layout.collapsed_cards or [],
                "updated_at": layout.updated_at.isoformat() if layout.updated_at else None,
            }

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
        "tasks_due_tomorrow": int(tasks_due_tomorrow or 0),
        "tasks_by_type": {
            **tasks_by_type,
            "all": int(
                (tasks_by_type.get("todo") or 0)
                + (tasks_by_type.get("call") or 0)
                + (tasks_by_type.get("email") or 0)
                + (tasks_by_type.get("linkedin") or 0)
            ),
        },
        "guided_actions_count": int(guided_actions_count or 0),
        "sequences_active_count": int(sequences_active_count or 0),
        "stalled_deals_count": int(stalled_deals_count or 0),
        "meeting_followups_count": int(meeting_followups_count or 0),
        "card_layout": card_layout,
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


@router.get("/workspace/layout")
async def get_workspace_layout(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "contacts.read")
    if not ctx.user_id:
        return {"card_order": [], "collapsed_cards": []}
    layout = await db.scalar(
        select(SalesWorkspaceLayout).where(
            SalesWorkspaceLayout.tenant_id == ctx.tenant_id,
            SalesWorkspaceLayout.user_id == ctx.user_id,
        )
    )
    if not layout:
        return {"card_order": [], "collapsed_cards": []}
    return {
        "card_order": layout.card_order or [],
        "collapsed_cards": layout.collapsed_cards or [],
        "updated_at": layout.updated_at.isoformat() if layout.updated_at else None,
    }


@router.patch("/workspace/layout")
async def patch_workspace_layout(
    body: WorkspaceLayoutPatch,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "contacts.write")
    if not ctx.user_id:
        raise HTTPException(status_code=400, detail="User context required")
    layout = await db.scalar(
        select(SalesWorkspaceLayout).where(
            SalesWorkspaceLayout.tenant_id == ctx.tenant_id,
            SalesWorkspaceLayout.user_id == ctx.user_id,
        )
    )
    if not layout:
        layout = SalesWorkspaceLayout(
            tenant_id=ctx.tenant_id,
            user_id=ctx.user_id,
            card_order=body.card_order or [],
            collapsed_cards=body.collapsed_cards or [],
        )
        db.add(layout)
    else:
        if body.card_order is not None:
            layout.card_order = body.card_order
        if body.collapsed_cards is not None:
            layout.collapsed_cards = body.collapsed_cards
    await db.commit()
    await db.refresh(layout)
    return {
        "card_order": layout.card_order or [],
        "collapsed_cards": layout.collapsed_cards or [],
        "updated_at": layout.updated_at.isoformat() if layout.updated_at else None,
    }


@router.get("/guided-actions")
async def list_guided_actions(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    status: str | None = Query(default="open"),
    category: str | None = Query(default=None),
):
    await require_permission(ctx, db, "contacts.read")
    if status == "open":
        await ensure_guided_actions_fresh(db, ctx.tenant_id, ctx.user_id)
        await db.commit()
    q = select(GuidedAction).where(GuidedAction.tenant_id == ctx.tenant_id)
    if status:
        q = q.where(GuidedAction.status == status)
    if category and category != "all":
        q = q.where(
            or_(
                GuidedAction.category == category,
                GuidedAction.category == "all",
            )
        )
    q = q.order_by(GuidedAction.created_at.desc()).limit(100)
    rows = (await db.scalars(q)).all()
    return {"items": [guided_action_item(r) for r in rows]}


@router.post("/guided-actions/{action_id}/complete")
async def complete_guided_action(
    action_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "contacts.write")
    ga = await _get_guided_action(db, ctx.tenant_id, action_id)
    ga.status = "completed"
    await db.commit()
    return guided_action_item(ga)


@router.post("/guided-actions/{action_id}/dismiss")
async def dismiss_guided_action(
    action_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "contacts.write")
    ga = await _get_guided_action(db, ctx.tenant_id, action_id)
    ga.status = "dismissed"
    await db.commit()
    return guided_action_item(ga)


@router.post("/guided-actions/{action_id}/feedback")
async def feedback_guided_action(
    action_id: UUID,
    body: GuidedActionFeedback,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "contacts.write")
    ga = await _get_guided_action(db, ctx.tenant_id, action_id)
    ga.feedback_json = body.feedback
    await db.commit()
    return guided_action_item(ga)


async def _get_guided_action(
    db: AsyncSession, tenant_id: str, action_id: UUID
) -> GuidedAction:
    ga = await db.scalar(
        select(GuidedAction).where(
            GuidedAction.id == action_id,
            GuidedAction.tenant_id == tenant_id,
        )
    )
    if not ga:
        raise HTTPException(status_code=404, detail="Guided action not found")
    return ga


@router.get("/queue")
async def sales_queue(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    source: str = Query(default="tasks"),
    task_type: str | None = Query(default=None),
    due: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
):
    await require_permission(ctx, db, "contacts.read")
    items: list[dict] = []
    start, end = _day_bounds()
    now = datetime.now(timezone.utc)

    if source in ("tasks", "all"):
        tq = select(CrmTask).where(
            CrmTask.tenant_id == ctx.tenant_id,
            CrmTask.soft_deleted_at.is_(None),
            CrmTask.status.notin_(["completed", "deferred"]),
        )
        if task_type:
            tq = tq.where(CrmTask.task_type == task_type)
        if due == "today":
            tq = tq.where(
                CrmTask.due_at.is_not(None),
                CrmTask.due_at >= start,
                CrmTask.due_at < end,
            )
        elif due == "overdue":
            tq = tq.where(CrmTask.due_at.is_not(None), CrmTask.due_at < start)
        elif due == "tomorrow":
            tq = tq.where(
                CrmTask.due_at.is_not(None),
                CrmTask.due_at >= end,
                CrmTask.due_at < end + timedelta(days=1),
            )
        tasks = (
            await db.scalars(tq.order_by(CrmTask.due_at.asc().nullslast()).limit(limit))
        ).all()
        contact_ids = {t.contact_id for t in tasks if t.contact_id}
        contacts_map: dict = {}
        if contact_ids:
            for c in (
                await db.scalars(
                    select(Contact).where(
                        Contact.id.in_(contact_ids),
                        Contact.tenant_id == ctx.tenant_id,
                    )
                )
            ).all():
                contacts_map[c.id] = c
        for t in tasks:
            contact = contacts_map.get(t.contact_id) if t.contact_id else None
            items.append(
                {
                    "id": str(t.id),
                    "kind": "task",
                    "title": t.title,
                    "task_type": t.task_type,
                    "due_at": t.due_at.isoformat() if t.due_at else None,
                    "contact": _contact_brief(contact),
                    "company": None,
                    "href": f"/app/tasks?task={t.id}",
                    "action_hint": task_action_hint(t.task_type),
                }
            )

    if source in ("guided", "all"):
        await ensure_guided_actions_fresh(db, ctx.tenant_id, ctx.user_id)
        await db.commit()
        gas = (
            await db.scalars(
                select(GuidedAction)
                .where(
                    GuidedAction.tenant_id == ctx.tenant_id,
                    GuidedAction.status == "open",
                )
                .order_by(GuidedAction.created_at.desc())
                .limit(limit)
            )
        ).all()
        for ga in gas:
            items.append(
                {
                    "id": str(ga.id),
                    "kind": "guided_action",
                    "title": ga.title,
                    "task_type": None,
                    "due_at": ga.expires_at.isoformat() if ga.expires_at else None,
                    "contact": None,
                    "company": None,
                    "href": ga.href,
                    "action_hint": "general",
                }
            )

    if source in ("sequence", "all"):
        enrollments = (
            await db.scalars(
                select(SequenceEnrollment)
                .where(
                    SequenceEnrollment.tenant_id == ctx.tenant_id,
                    SequenceEnrollment.status == "active",
                    SequenceEnrollment.next_run_at.is_not(None),
                    SequenceEnrollment.next_run_at <= now + timedelta(days=1),
                )
                .order_by(SequenceEnrollment.next_run_at.asc())
                .limit(limit)
            )
        ).all()
        seq_ids = {e.sequence_id for e in enrollments}
        contact_ids = {e.contact_id for e in enrollments}
        seq_map = {}
        if seq_ids:
            for s in (
                await db.scalars(
                    select(Sequence).where(Sequence.id.in_(seq_ids))
                )
            ).all():
                seq_map[s.id] = s
        contacts_map = {}
        if contact_ids:
            for c in (
                await db.scalars(
                    select(Contact).where(Contact.id.in_(contact_ids))
                )
            ).all():
                contacts_map[c.id] = c
        for e in enrollments:
            seq = seq_map.get(e.sequence_id)
            contact = contacts_map.get(e.contact_id)
            items.append(
                {
                    "id": str(e.id),
                    "kind": "sequence",
                    "title": f"Sequence: {seq.name if seq else 'Unknown'}",
                    "task_type": None,
                    "due_at": e.next_run_at.isoformat() if e.next_run_at else None,
                    "contact": _contact_brief(contact),
                    "company": None,
                    "href": f"/app/sequences/{e.sequence_id}" if seq else None,
                    "action_hint": "email",
                }
            )

    return {"items": items[:limit], "total": len(items[:limit])}


def _contact_brief(contact: Contact | None) -> dict | None:
    if not contact:
        return None
    return {
        "id": str(contact.id),
        "name": contact.full_name or contact.email or contact.phone_e164,
        "email": contact.email,
    }


@router.get("/target-accounts")
async def target_accounts(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    limit: int = Query(default=50, ge=1, le=200),
):
    await require_permission(ctx, db, "contacts.read")
    rows = (
        await db.scalars(
            select(Company)
            .where(
                Company.tenant_id == ctx.tenant_id,
                Company.soft_deleted_at.is_(None),
                or_(Company.target_account.is_(True), Company.prospecting_recommended.is_(True)),
            )
            .order_by(Company.updated_at.desc())
            .limit(limit)
        )
    ).all()
    return {
        "items": [
            {
                "id": str(c.id),
                "name": c.name,
                "domain": c.domain,
                "target_account": c.target_account,
                "prospecting_recommended": c.prospecting_recommended,
                "icp_tier": c.icp_tier,
                "signals_json": c.signals_json,
                "href": f"/app/companies/{c.id}",
            }
            for c in rows
        ]
    }


@router.get("/insights")
async def sales_insights(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    """This-week activity counts."""
    await require_permission(ctx, db, "contacts.read")
    now = datetime.now(timezone.utc)
    week_start = (now - timedelta(days=now.weekday())).replace(
        hour=0, minute=0, second=0, microsecond=0
    )

    calls = await db.scalar(
        select(func.count())
        .select_from(CrmActivity)
        .where(
            CrmActivity.tenant_id == ctx.tenant_id,
            CrmActivity.occurred_at >= week_start,
            CrmActivity.activity_type.in_(["call", "phone", "voice"]),
        )
    )
    emails = await db.scalar(
        select(func.count())
        .select_from(CrmActivity)
        .where(
            CrmActivity.tenant_id == ctx.tenant_id,
            CrmActivity.occurred_at >= week_start,
            CrmActivity.activity_type.in_(["email", "mail"]),
        )
    )
    meetings = await db.scalar(
        select(func.count())
        .select_from(CalendarEvent)
        .where(
            CalendarEvent.tenant_id == ctx.tenant_id,
            CalendarEvent.starts_at >= week_start,
            CalendarEvent.starts_at <= now,
        )
    )
    tasks_completed = await db.scalar(
        select(func.count())
        .select_from(CrmTask)
        .where(
            CrmTask.tenant_id == ctx.tenant_id,
            CrmTask.status == "completed",
            CrmTask.completed_at.is_not(None),
            CrmTask.completed_at >= week_start,
        )
    )

    return {
        "week_start": week_start.isoformat(),
        "calls": int(calls or 0),
        "emails": int(emails or 0),
        "meetings": int(meetings or 0),
        "tasks_completed": int(tasks_completed or 0),
    }
