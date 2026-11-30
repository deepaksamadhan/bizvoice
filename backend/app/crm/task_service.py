"""Shared helpers for HubSpot-parity CRM tasks (associations, recurrence, serialize)."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.crm.task_constants import is_open_task_status, normalize_task_status
from app.db.models.company import Company
from app.db.models.contact import Contact
from app.db.models.crm_task import CrmTask
from app.db.models.crm_task_association import CrmTaskAssociation
from app.db.models.deal import Deal
from app.db.models.lead import Lead
from app.db.models.user import User

ASSOCIATION_TYPES = frozenset({"contact", "company", "deal", "lead"})
REPEAT_UNITS = frozenset({"daily", "weekly", "monthly", "yearly"})


def iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt else None


def next_due_at(
    due: datetime | None,
    interval: int | None,
    unit: str | None,
) -> datetime | None:
    if due is None or not interval or not unit:
        return None
    u = (unit or "").strip().lower()
    n = max(1, int(interval))
    if u == "daily":
        return due + timedelta(days=n)
    if u == "weekly":
        return due + timedelta(weeks=n)
    if u == "monthly":
        # Approximate month as 30 days for MVP spawn
        return due + timedelta(days=30 * n)
    if u == "yearly":
        return due + timedelta(days=365 * n)
    return None


async def load_associations(
    db: AsyncSession, task_ids: list[UUID]
) -> dict[UUID, list[CrmTaskAssociation]]:
    if not task_ids:
        return {}
    rows = (
        await db.scalars(
            select(CrmTaskAssociation).where(CrmTaskAssociation.task_id.in_(task_ids))
        )
    ).all()
    out: dict[UUID, list[CrmTaskAssociation]] = {tid: [] for tid in task_ids}
    for row in rows:
        out.setdefault(row.task_id, []).append(row)
    return out


async def resolve_association_labels(
    db: AsyncSession, associations: list[CrmTaskAssociation]
) -> list[dict]:
    items: list[dict] = []
    for a in associations:
        label = None
        if a.object_type == "contact":
            c = await db.get(Contact, a.object_id)
            label = (c.full_name or c.email) if c else None
        elif a.object_type == "company":
            c = await db.get(Company, a.object_id)
            label = c.name if c else None
        elif a.object_type == "deal":
            d = await db.get(Deal, a.object_id)
            label = d.name if d else None
        elif a.object_type == "lead":
            lead = await db.get(Lead, a.object_id)
            label = lead.title if lead else None
        items.append(
            {
                "object_type": a.object_type,
                "object_id": str(a.object_id),
                "label": label,
            }
        )
    return items


def task_item(
    t: CrmTask,
    *,
    associations: list[dict] | None = None,
    contact_name: str | None = None,
    contact_email: str | None = None,
    assignee_name: str | None = None,
    queue_name: str | None = None,
) -> dict:
    now = datetime.now(timezone.utc)
    status = normalize_task_status(t.status) or t.status
    assoc = associations or []
    primary_contact = next(
        (a for a in assoc if a.get("object_type") == "contact"), None
    )
    contact_id = str(t.contact_id) if t.contact_id else (
        primary_contact["object_id"] if primary_contact else None
    )
    return {
        "id": str(t.id),
        "contact_id": contact_id,
        "contact_name": contact_name
        or (primary_contact.get("label") if primary_contact else None),
        "contact_email": contact_email,
        "title": t.title,
        "body": t.body,
        "due_at": iso(t.due_at),
        "status": status,
        "priority": t.priority,
        "task_type": t.task_type,
        "assignee_user_id": str(t.assignee_user_id) if t.assignee_user_id else None,
        "assignee_name": assignee_name,
        "queue_id": str(t.queue_id) if t.queue_id else None,
        "queue_name": queue_name,
        "reminder_at": iso(t.reminder_at),
        "repeat_interval": t.repeat_interval,
        "repeat_unit": t.repeat_unit,
        "repeat_active": bool(t.repeat_active),
        "soft_deleted_at": iso(t.soft_deleted_at),
        "import_batch_id": t.import_batch_id,
        "associations": assoc,
        "completed_at": iso(t.completed_at),
        "overdue": bool(is_open_task_status(status) and t.due_at and t.due_at < now),
        "created_at": iso(t.created_at),
        "updated_at": iso(t.updated_at),
    }


async def validate_association_target(
    db: AsyncSession, tenant_id: str, object_type: str, object_id: UUID
) -> None:
    ot = object_type.strip().lower()
    if ot not in ASSOCIATION_TYPES:
        raise HTTPException(
            status_code=422,
            detail=f"object_type must be one of {sorted(ASSOCIATION_TYPES)}",
        )
    if ot == "contact":
        row = await db.get(Contact, object_id)
        if row is None or row.tenant_id != tenant_id:
            raise HTTPException(status_code=400, detail="Invalid contact association")
    elif ot == "company":
        row = await db.get(Company, object_id)
        if row is None or row.tenant_id != tenant_id:
            raise HTTPException(status_code=400, detail="Invalid company association")
    elif ot == "deal":
        row = await db.get(Deal, object_id)
        if row is None or row.tenant_id != tenant_id:
            raise HTTPException(status_code=400, detail="Invalid deal association")
    elif ot == "lead":
        row = await db.get(Lead, object_id)
        if row is None or row.tenant_id != tenant_id:
            raise HTTPException(status_code=400, detail="Invalid lead association")


async def replace_associations(
    db: AsyncSession,
    *,
    tenant_id: str,
    task: CrmTask,
    associations: list[dict],
) -> list[CrmTaskAssociation]:
    existing = (
        await db.scalars(
            select(CrmTaskAssociation).where(CrmTaskAssociation.task_id == task.id)
        )
    ).all()
    for row in existing:
        await db.delete(row)
    await db.flush()

    created: list[CrmTaskAssociation] = []
    seen: set[tuple[str, UUID]] = set()
    primary_contact: UUID | None = None
    for raw in associations:
        ot = str(raw.get("object_type") or "").strip().lower()
        oid_raw = raw.get("object_id")
        if not ot or oid_raw is None:
            continue
        oid = oid_raw if isinstance(oid_raw, UUID) else UUID(str(oid_raw))
        key = (ot, oid)
        if key in seen:
            continue
        seen.add(key)
        await validate_association_target(db, tenant_id, ot, oid)
        row = CrmTaskAssociation(
            id=uuid.uuid4(),
            task_id=task.id,
            tenant_id=tenant_id,
            object_type=ot,
            object_id=oid,
        )
        db.add(row)
        created.append(row)
        if ot == "contact" and primary_contact is None:
            primary_contact = oid
    # Convenience: keep contact_id in sync with first contact association
    task.contact_id = primary_contact
    await db.flush()
    return created


async def ensure_contact_association(
    db: AsyncSession, *, tenant_id: str, task: CrmTask, contact_id: UUID
) -> None:
    await validate_association_target(db, tenant_id, "contact", contact_id)
    existing = await db.scalar(
        select(CrmTaskAssociation).where(
            CrmTaskAssociation.task_id == task.id,
            CrmTaskAssociation.object_type == "contact",
            CrmTaskAssociation.object_id == contact_id,
        )
    )
    if existing is None:
        db.add(
            CrmTaskAssociation(
                id=uuid.uuid4(),
                task_id=task.id,
                tenant_id=tenant_id,
                object_type="contact",
                object_id=contact_id,
            )
        )
    task.contact_id = contact_id
    await db.flush()


async def spawn_recurring_if_needed(
    db: AsyncSession, *, task: CrmTask, trigger: str
) -> CrmTask | None:
    """When a repeat-active task is completed (or soft-deleted), spawn next occurrence."""
    if not task.repeat_active or not task.repeat_interval or not task.repeat_unit:
        return None
    if trigger not in {"completed", "deleted"}:
        return None
    nxt = next_due_at(task.due_at, task.repeat_interval, task.repeat_unit)
    if nxt is None:
        return None
    child = CrmTask(
        id=uuid.uuid4(),
        tenant_id=task.tenant_id,
        contact_id=task.contact_id,
        title=task.title,
        body=task.body,
        due_at=nxt,
        status="not_started",
        priority=task.priority,
        task_type=task.task_type,
        assignee_user_id=task.assignee_user_id,
        queue_id=task.queue_id,
        reminder_at=None,
        repeat_interval=task.repeat_interval,
        repeat_unit=task.repeat_unit,
        repeat_active=True,
        created_by_user_id=task.created_by_user_id,
    )
    db.add(child)
    await db.flush()
    # Copy associations
    assoc_rows = (
        await db.scalars(
            select(CrmTaskAssociation).where(CrmTaskAssociation.task_id == task.id)
        )
    ).all()
    for a in assoc_rows:
        db.add(
            CrmTaskAssociation(
                id=uuid.uuid4(),
                task_id=child.id,
                tenant_id=a.tenant_id,
                object_type=a.object_type,
                object_id=a.object_id,
            )
        )
    await db.flush()
    return child


async def enrich_task(
    db: AsyncSession, task: CrmTask, *, queue_name: str | None = None
) -> dict:
    assoc_map = await load_associations(db, [task.id])
    labels = await resolve_association_labels(db, assoc_map.get(task.id, []))
    contact = await db.get(Contact, task.contact_id) if task.contact_id else None
    assignee = await db.get(User, task.assignee_user_id) if task.assignee_user_id else None
    return task_item(
        task,
        associations=labels,
        contact_name=contact.full_name if contact else None,
        contact_email=contact.email if contact else None,
        assignee_name=(assignee.full_name or assignee.email) if assignee else None,
        queue_name=queue_name,
    )
