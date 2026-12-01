"""Tenant-wide HubSpot-style CRM tasks API (full clone)."""

from __future__ import annotations

import csv
import io
import uuid
from datetime import datetime, time, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.auth.deps import AuthContext, get_auth_context
from app.auth.rbac import require_permission
from app.config import Settings, get_settings
from app.crm.events import publish_crm_event
from app.crm.service import append_activity
from app.crm.task_constants import (
    OPEN_TASK_STATUSES,
    TASK_PRIORITIES,
    TASK_STATUSES,
    TASK_TYPES,
    is_open_task_status,
    normalize_task_status,
)
from app.crm.task_service import (
    ASSOCIATION_TYPES,
    REPEAT_UNITS,
    enrich_task,
    ensure_contact_association,
    iso,
    load_associations,
    replace_associations,
    resolve_association_labels,
    spawn_recurring_if_needed,
    task_item,
)
from app.db.models.contact import Contact
from app.workflows.jobs import drain_tenant_jobs
from app.db.models.crm_task import CrmTask
from app.db.models.crm_task_association import CrmTaskAssociation
from app.db.models.crm_task_queue import CrmTaskQueue
from app.db.models.membership import Membership
from app.db.models.user import User
from app.deps import get_db

router = APIRouter(prefix="/v1/tasks", tags=["tasks"])

VIEW_PRESETS = frozenset(
    {"all", "due_today", "overdue", "upcoming", "completed"}
)


class AssociationIn(BaseModel):
    object_type: str
    object_id: UUID


class TaskCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    body: str | None = None
    due_at: datetime | None = None
    status: str = Field(default="not_started", max_length=32)
    priority: str = Field(default="medium", max_length=16)
    task_type: str = Field(default="todo", max_length=16)
    assignee_user_id: UUID | None = None
    contact_id: UUID | None = None
    queue_id: UUID | None = None
    reminder_at: datetime | None = None
    repeat_interval: int | None = Field(default=None, ge=1, le=365)
    repeat_unit: str | None = None
    repeat_active: bool = False
    associations: list[AssociationIn] = Field(default_factory=list)


class TaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    body: str | None = None
    due_at: datetime | None = None
    clear_due_at: bool = False
    status: str | None = Field(default=None, max_length=32)
    priority: str | None = Field(default=None, max_length=16)
    task_type: str | None = Field(default=None, max_length=16)
    assignee_user_id: UUID | None = None
    clear_assignee: bool = False
    contact_id: UUID | None = None
    clear_contact: bool = False
    queue_id: UUID | None = None
    clear_queue: bool = False
    reminder_at: datetime | None = None
    clear_reminder: bool = False
    repeat_interval: int | None = Field(default=None, ge=1, le=365)
    repeat_unit: str | None = None
    repeat_active: bool | None = None
    associations: list[AssociationIn] | None = None


class BulkTaskAction(BaseModel):
    task_ids: list[UUID] = Field(..., min_length=1, max_length=500)
    action: str
    status: str | None = None
    queue_id: UUID | None = None
    assignee_user_id: UUID | None = None
    clear_assignee: bool = False
    hard: bool = False


class AssociationsPut(BaseModel):
    associations: list[AssociationIn] = Field(default_factory=list)


def _validate_choice(value: str | None, allowed: set[str], field: str) -> str | None:
    if value is None:
        return None
    v = value.strip().lower()
    if field == "status":
        v = normalize_task_status(v) or v
    if v not in allowed:
        raise HTTPException(
            status_code=422, detail=f"{field} must be one of {sorted(allowed)}"
        )
    return v


async def _ensure_assignee(db: AsyncSession, tenant_id: str, user_id: UUID | None) -> None:
    if user_id is None:
        return
    member = await db.scalar(
        select(Membership).where(
            Membership.tenant_id == tenant_id, Membership.user_id == user_id
        )
    )
    if member is None:
        raise HTTPException(status_code=400, detail="Assignee must be a member of this tenant")


async def _ensure_queue(db: AsyncSession, tenant_id: str, queue_id: UUID | None) -> CrmTaskQueue | None:
    if queue_id is None:
        return None
    q = await db.get(CrmTaskQueue, queue_id)
    if q is None or q.tenant_id != tenant_id:
        raise HTTPException(status_code=400, detail="Invalid queue_id")
    return q


async def _get_task(
    db: AsyncSession,
    tenant_id: str,
    task_id: UUID,
    *,
    include_deleted: bool = False,
) -> CrmTask:
    task = await db.get(CrmTask, task_id)
    if task is None or task.tenant_id != tenant_id:
        raise HTTPException(status_code=404, detail="Task not found")
    if task.soft_deleted_at is not None and not include_deleted:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


def _day_bounds_utc(now: datetime | None = None) -> tuple[datetime, datetime]:
    now = now or datetime.now(timezone.utc)
    start = datetime.combine(now.date(), time.min, tzinfo=timezone.utc)
    end = start + timedelta(days=1)
    return start, end


async def _maybe_activity_for_contact(
    db: AsyncSession,
    *,
    tenant_id: str,
    contact_id: UUID | None,
    subject: str,
    body: str | None,
    source_id: str,
    metadata: dict,
) -> None:
    if contact_id is None:
        return
    contact = await db.get(Contact, contact_id)
    if contact is None:
        return
    await append_activity(
        db,
        tenant_id=tenant_id,
        contact_id=contact.id,
        company_id=contact.company_id,
        activity_type="task",
        subject=subject,
        body=body,
        source_type="task",
        source_id=source_id,
        metadata=metadata,
    )


@router.get("")
async def list_tasks(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    q: str | None = Query(default=None),
    view: str = Query(default="all"),
    status: str | None = Query(default=None),
    assignee_user_id: UUID | None = Query(default=None),
    priority: str | None = Query(default=None),
    task_type: str | None = Query(default=None),
    contact_id: UUID | None = Query(default=None),
    queue_id: UUID | None = Query(default=None),
    associated_type: str | None = Query(default=None),
    associated_id: UUID | None = Query(default=None),
    due_preset: str | None = Query(default=None),
    due_after: datetime | None = Query(default=None),
    due_before: datetime | None = Query(default=None),
    include_deleted: bool = Query(default=False),
    deleted_only: bool = Query(default=False),
    deleted_since: datetime | None = Query(default=None),
    sort: str = Query(default="due_at"),
    sort_dir: str = Query(default="asc"),
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
):
    await require_permission(ctx, db, "activities.read")
    view_key = (view or "all").strip().lower()
    if view_key not in VIEW_PRESETS:
        raise HTTPException(
            status_code=422, detail=f"view must be one of {sorted(VIEW_PRESETS)}"
        )

    Assignee = aliased(User)
    Queue = aliased(CrmTaskQueue)
    stmt = (
        select(CrmTask, Contact, Assignee, Queue)
        .outerjoin(Contact, Contact.id == CrmTask.contact_id)
        .outerjoin(Assignee, Assignee.id == CrmTask.assignee_user_id)
        .outerjoin(Queue, Queue.id == CrmTask.queue_id)
        .where(CrmTask.tenant_id == ctx.tenant_id)
    )

    if deleted_only:
        stmt = stmt.where(CrmTask.soft_deleted_at.is_not(None))
        since = deleted_since or (
            datetime.now(timezone.utc) - timedelta(days=90)
        )
        stmt = stmt.where(CrmTask.soft_deleted_at >= since)
    elif not include_deleted:
        stmt = stmt.where(CrmTask.soft_deleted_at.is_(None))

    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                CrmTask.title.ilike(like),
                CrmTask.body.ilike(like),
                Contact.full_name.ilike(like),
                Contact.email.ilike(like),
            )
        )
    if status:
        raw = status.strip().lower()
        if raw == "open":
            stmt = stmt.where(CrmTask.status.in_(OPEN_TASK_STATUSES))
        else:
            stmt = stmt.where(
                CrmTask.status == _validate_choice(status, TASK_STATUSES, "status")
            )
    if assignee_user_id:
        stmt = stmt.where(CrmTask.assignee_user_id == assignee_user_id)
    if priority:
        stmt = stmt.where(
            CrmTask.priority == _validate_choice(priority, TASK_PRIORITIES, "priority")
        )
    if task_type:
        stmt = stmt.where(
            CrmTask.task_type == _validate_choice(task_type, TASK_TYPES, "task_type")
        )
    if contact_id:
        stmt = stmt.where(CrmTask.contact_id == contact_id)
    if queue_id:
        stmt = stmt.where(CrmTask.queue_id == queue_id)

    if associated_type and associated_id:
        ot = associated_type.strip().lower()
        if ot not in ASSOCIATION_TYPES:
            raise HTTPException(
                status_code=422,
                detail=f"associated_type must be one of {sorted(ASSOCIATION_TYPES)}",
            )
        stmt = stmt.where(
            CrmTask.id.in_(
                select(CrmTaskAssociation.task_id).where(
                    CrmTaskAssociation.tenant_id == ctx.tenant_id,
                    CrmTaskAssociation.object_type == ot,
                    CrmTaskAssociation.object_id == associated_id,
                )
            )
        )

    now = datetime.now(timezone.utc)
    day_start, day_end = _day_bounds_utc(now)
    if view_key == "due_today":
        stmt = stmt.where(
            CrmTask.status.in_(OPEN_TASK_STATUSES),
            CrmTask.due_at.is_not(None),
            CrmTask.due_at >= day_start,
            CrmTask.due_at < day_end,
        )
    elif view_key == "overdue":
        stmt = stmt.where(
            CrmTask.status.in_(OPEN_TASK_STATUSES),
            CrmTask.due_at.is_not(None),
            CrmTask.due_at < now,
        )
    elif view_key == "upcoming":
        stmt = stmt.where(
            CrmTask.status.in_(OPEN_TASK_STATUSES),
            CrmTask.due_at.is_not(None),
            CrmTask.due_at >= day_end,
        )
    elif view_key == "completed":
        stmt = stmt.where(CrmTask.status == "completed")

    # Independent due-date filter (chip), applied in addition to view presets.
    due_key = (due_preset or "").strip().lower()
    if due_key and due_key not in {"any", "all", ""}:
        if due_key == "today":
            stmt = stmt.where(
                CrmTask.due_at.is_not(None),
                CrmTask.due_at >= day_start,
                CrmTask.due_at < day_end,
            )
        elif due_key == "tomorrow":
            stmt = stmt.where(
                CrmTask.due_at.is_not(None),
                CrmTask.due_at >= day_end,
                CrmTask.due_at < day_end + timedelta(days=1),
            )
        elif due_key == "overdue":
            stmt = stmt.where(
                CrmTask.due_at.is_not(None),
                CrmTask.due_at < now,
                CrmTask.status.in_(OPEN_TASK_STATUSES),
            )
        elif due_key == "next_7_days":
            stmt = stmt.where(
                CrmTask.due_at.is_not(None),
                CrmTask.due_at >= day_start,
                CrmTask.due_at < day_start + timedelta(days=7),
            )
        elif due_key == "no_due":
            stmt = stmt.where(CrmTask.due_at.is_(None))
        else:
            raise HTTPException(
                status_code=422,
                detail="due_preset must be one of any,today,tomorrow,overdue,next_7_days,no_due",
            )
    if due_after is not None:
        stmt = stmt.where(CrmTask.due_at.is_not(None), CrmTask.due_at >= due_after)
    if due_before is not None:
        stmt = stmt.where(CrmTask.due_at.is_not(None), CrmTask.due_at < due_before)

    sort_key = (sort or "due_at").strip().lower()
    direction = (sort_dir or "asc").strip().lower()
    if direction not in {"asc", "desc"}:
        raise HTTPException(status_code=422, detail="sort_dir must be asc or desc")

    sort_map = {
        "due_at": CrmTask.due_at,
        "created": CrmTask.created_at,
        "updated": CrmTask.updated_at,
        "title": CrmTask.title,
        "priority": CrmTask.priority,
        "status": CrmTask.status,
        "task_type": CrmTask.task_type,
        "assignee": Assignee.full_name,
        "queue": Queue.name,
        "deleted": CrmTask.soft_deleted_at,
    }
    col = sort_map.get(sort_key, CrmTask.due_at)
    order = col.desc().nulls_last() if direction == "desc" else col.asc().nulls_last()

    rows = (
        await db.execute(
            stmt.order_by(order, CrmTask.created_at.desc()).offset(offset).limit(limit)
        )
    ).all()
    task_ids = [task.id for task, *_ in rows]
    assoc_map = await load_associations(db, task_ids)

    items = []
    for task, contact, assignee, queue in rows:
        labels = await resolve_association_labels(db, assoc_map.get(task.id, []))
        items.append(
            task_item(
                task,
                associations=labels,
                contact_name=contact.full_name if contact else None,
                contact_email=contact.email if contact else None,
                assignee_name=(assignee.full_name or assignee.email) if assignee else None,
                queue_name=queue.name if queue else None,
            )
        )
    return {"items": items, "count": len(items), "offset": offset, "limit": limit}


@router.post("")
async def create_task(
    payload: TaskCreate,
    background_tasks: BackgroundTasks,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    await require_permission(ctx, db, "activities.write")
    await _ensure_assignee(db, ctx.tenant_id, payload.assignee_user_id)
    await _ensure_queue(db, ctx.tenant_id, payload.queue_id)

    status = _validate_choice(payload.status, TASK_STATUSES, "status") or "not_started"
    repeat_unit = None
    if payload.repeat_unit:
        repeat_unit = payload.repeat_unit.strip().lower()
        if repeat_unit not in REPEAT_UNITS:
            raise HTTPException(
                status_code=422,
                detail=f"repeat_unit must be one of {sorted(REPEAT_UNITS)}",
            )

    associations = [a.model_dump() for a in payload.associations]
    if payload.contact_id is not None:
        associations.append(
            {"object_type": "contact", "object_id": str(payload.contact_id)}
        )

    task = CrmTask(
        tenant_id=ctx.tenant_id,
        contact_id=None,
        title=payload.title.strip(),
        body=payload.body,
        due_at=payload.due_at,
        status=status,
        priority=_validate_choice(payload.priority, TASK_PRIORITIES, "priority")
        or "medium",
        task_type=_validate_choice(payload.task_type, TASK_TYPES, "task_type") or "todo",
        assignee_user_id=payload.assignee_user_id or ctx.user_id,
        queue_id=payload.queue_id,
        reminder_at=payload.reminder_at,
        repeat_interval=payload.repeat_interval if payload.repeat_active else None,
        repeat_unit=repeat_unit if payload.repeat_active else None,
        repeat_active=bool(payload.repeat_active),
        created_by_user_id=ctx.user_id,
        completed_at=datetime.now(timezone.utc) if status == "completed" else None,
    )
    db.add(task)
    await db.flush()
    await replace_associations(
        db, tenant_id=ctx.tenant_id, task=task, associations=associations
    )
    await _maybe_activity_for_contact(
        db,
        tenant_id=ctx.tenant_id,
        contact_id=task.contact_id,
        subject=f"Task created: {task.title}",
        body=task.body,
        source_id=str(task.id),
        metadata={"task_id": str(task.id), "due_at": iso(task.due_at), "event": "created"},
    )
    await publish_crm_event(
        db,
        tenant_id=ctx.tenant_id,
        event_type="task.created",
        aggregate_type="task",
        aggregate_id=task.id,
        payload={
            "task_id": str(task.id),
            "title": task.title,
            "status": task.status,
            "contact_id": str(task.contact_id) if task.contact_id else None,
            "assignee_user_id": str(task.assignee_user_id)
            if task.assignee_user_id
            else None,
        },
    )
    if task.status == "completed":
        await publish_crm_event(
            db,
            tenant_id=ctx.tenant_id,
            event_type="task.completed",
            aggregate_type="task",
            aggregate_id=task.id,
            payload={
                "task_id": str(task.id),
                "title": task.title,
                "contact_id": str(task.contact_id) if task.contact_id else None,
            },
        )
    await db.commit()
    await db.refresh(task)
    background_tasks.add_task(drain_tenant_jobs, ctx.tenant_id, settings.database_url)
    return await enrich_task(db, task)


@router.post("/bulk")
async def bulk_tasks(
    payload: BulkTaskAction,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "activities.write")
    action = payload.action.strip().lower()
    allowed = {
        "complete",
        "change_stage",
        "change_queue",
        "assign",
        "delete",
        "restore",
    }
    if action not in allowed:
        raise HTTPException(
            status_code=422, detail=f"action must be one of {sorted(allowed)}"
        )

    if action == "change_queue":
        await _ensure_queue(db, ctx.tenant_id, payload.queue_id)
    if action == "assign" and not payload.clear_assignee:
        await _ensure_assignee(db, ctx.tenant_id, payload.assignee_user_id)

    updated = 0
    for tid in payload.task_ids:
        task = await db.get(CrmTask, tid)
        if task is None or task.tenant_id != ctx.tenant_id:
            continue
        if action == "restore":
            if task.soft_deleted_at is None:
                continue
            task.soft_deleted_at = None
            updated += 1
            continue
        if task.soft_deleted_at is not None and action != "delete":
            continue
        if action == "complete":
            was_open = is_open_task_status(task.status)
            task.status = "completed"
            task.completed_at = datetime.now(timezone.utc)
            if was_open:
                await spawn_recurring_if_needed(db, task=task, trigger="completed")
            updated += 1
        elif action == "change_stage":
            if not payload.status:
                raise HTTPException(status_code=422, detail="status required")
            task.status = _validate_choice(payload.status, TASK_STATUSES, "status")
            task.completed_at = (
                datetime.now(timezone.utc) if task.status == "completed" else None
            )
            if task.status == "completed":
                await spawn_recurring_if_needed(db, task=task, trigger="completed")
            updated += 1
        elif action == "change_queue":
            task.queue_id = payload.queue_id
            updated += 1
        elif action == "assign":
            task.assignee_user_id = (
                None if payload.clear_assignee else payload.assignee_user_id
            )
            updated += 1
        elif action == "delete":
            if payload.hard:
                await db.delete(task)
            else:
                if task.soft_deleted_at is None:
                    task.soft_deleted_at = datetime.now(timezone.utc)
                    await spawn_recurring_if_needed(db, task=task, trigger="deleted")
            updated += 1
        task.updated_at = datetime.now(timezone.utc)
    await db.commit()
    return {"ok": True, "updated": updated}


@router.post("/import")
async def import_tasks(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    file: UploadFile = File(...),
):
    await require_permission(ctx, db, "activities.write")
    raw = await file.read()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail="CSV must be UTF-8") from exc

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise HTTPException(status_code=400, detail="CSV has no header row")

    batch_id = uuid.uuid4().hex[:16]
    created = 0
    errors: list[dict] = []
    def _cell(row: dict, *keys: str) -> str:
        lower = {str(k).strip().lower(): (v or "") for k, v in row.items() if k is not None}
        for key in keys:
            val = lower.get(key.lower())
            if val is not None and str(val).strip():
                return str(val).strip()
        return ""

    for i, row in enumerate(reader, start=2):
        title = _cell(
            row,
            "title",
            "Task Title",
            "Task title",
            "Task Name",
            "Name",
            "Subject",
        )
        if not title:
            errors.append({"row": i, "error": "title required"})
            continue
        due_raw = _cell(
            row, "due_at", "Due", "Due date", "Due Date", "Task Due Date"
        )
        due_at = None
        if due_raw:
            try:
                due_at = datetime.fromisoformat(due_raw.replace("Z", "+00:00"))
            except ValueError:
                # HubSpot-ish locale dates e.g. 11/30/2026
                parsed = None
                for fmt in ("%m/%d/%Y", "%m/%d/%Y %H:%M", "%Y-%m-%d", "%d/%m/%Y"):
                    try:
                        parsed = datetime.strptime(due_raw, fmt).replace(
                            tzinfo=timezone.utc
                        )
                        break
                    except ValueError:
                        continue
                if parsed is None:
                    errors.append({"row": i, "error": "invalid due_at"})
                    continue
                due_at = parsed
        task_type = _cell(row, "task_type", "Type", "Task type", "Task Type").lower() or "todo"
        if task_type not in TASK_TYPES:
            task_type = "todo"
        priority = _cell(row, "priority", "Priority", "Task Priority").lower() or "medium"
        if priority not in TASK_PRIORITIES:
            priority = "medium"
        contact_email = _cell(
            row,
            "contact_email",
            "Contact email",
            "Contact Email",
            "Email",
            "Associated Contact",
        )
        contact_id = None
        if contact_email and "@" in contact_email:
            contact = await db.scalar(
                select(Contact).where(
                    Contact.tenant_id == ctx.tenant_id,
                    Contact.email == contact_email,
                )
            )
            if contact:
                contact_id = contact.id
        notes = _cell(row, "notes", "Notes", "Task Notes", "Description", "Body") or None
        task = CrmTask(
            tenant_id=ctx.tenant_id,
            contact_id=contact_id,
            title=title[:255],
            body=notes,
            due_at=due_at,
            status="not_started",
            priority=priority,
            task_type=task_type,
            assignee_user_id=ctx.user_id,
            created_by_user_id=ctx.user_id,
            import_batch_id=batch_id,
        )
        db.add(task)
        await db.flush()
        if contact_id:
            await ensure_contact_association(
                db, tenant_id=ctx.tenant_id, task=task, contact_id=contact_id
            )
        created += 1
    await db.commit()
    return {
        "ok": True,
        "import_batch_id": batch_id,
        "created": created,
        "errors": errors[:50],
        "error_count": len(errors),
    }


@router.get("/{task_id}")
async def get_task(
    task_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    include_deleted: bool = Query(default=False),
):
    await require_permission(ctx, db, "activities.read")
    task = await _get_task(db, ctx.tenant_id, task_id, include_deleted=include_deleted)
    queue = await db.get(CrmTaskQueue, task.queue_id) if task.queue_id else None
    return await enrich_task(db, task, queue_name=queue.name if queue else None)


@router.patch("/{task_id}")
async def update_task(
    task_id: UUID,
    payload: TaskUpdate,
    background_tasks: BackgroundTasks,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    await require_permission(ctx, db, "activities.write")
    task = await _get_task(db, ctx.tenant_id, task_id)
    data = payload.model_dump(exclude_unset=True)
    was_open = is_open_task_status(task.status)

    if data.get("title"):
        task.title = data["title"].strip()
    if "body" in data:
        task.body = data["body"]
    if data.get("due_at") is not None:
        task.due_at = data["due_at"]
    if data.get("clear_due_at"):
        task.due_at = None
    if "priority" in data and data["priority"]:
        task.priority = _validate_choice(data["priority"], TASK_PRIORITIES, "priority")
    if "task_type" in data and data["task_type"]:
        task.task_type = _validate_choice(data["task_type"], TASK_TYPES, "task_type")
    if data.get("assignee_user_id") is not None:
        await _ensure_assignee(db, ctx.tenant_id, data["assignee_user_id"])
        task.assignee_user_id = data["assignee_user_id"]
    if data.get("clear_assignee"):
        task.assignee_user_id = None
    if data.get("queue_id") is not None:
        await _ensure_queue(db, ctx.tenant_id, data["queue_id"])
        task.queue_id = data["queue_id"]
    if data.get("clear_queue"):
        task.queue_id = None
    if data.get("reminder_at") is not None:
        task.reminder_at = data["reminder_at"]
    if data.get("clear_reminder"):
        task.reminder_at = None
    if "repeat_active" in data and data["repeat_active"] is not None:
        task.repeat_active = bool(data["repeat_active"])
    if "repeat_interval" in data:
        task.repeat_interval = data["repeat_interval"]
    if "repeat_unit" in data and data["repeat_unit"]:
        ru = data["repeat_unit"].strip().lower()
        if ru not in REPEAT_UNITS:
            raise HTTPException(
                status_code=422,
                detail=f"repeat_unit must be one of {sorted(REPEAT_UNITS)}",
            )
        task.repeat_unit = ru
    if data.get("clear_contact"):
        task.contact_id = None
    if data.get("contact_id") is not None:
        await ensure_contact_association(
            db, tenant_id=ctx.tenant_id, task=task, contact_id=data["contact_id"]
        )
    if "associations" in data and data["associations"] is not None:
        await replace_associations(
            db,
            tenant_id=ctx.tenant_id,
            task=task,
            associations=list(data["associations"]),
        )
    if "status" in data and data["status"]:
        task.status = _validate_choice(data["status"], TASK_STATUSES, "status")
        task.completed_at = (
            datetime.now(timezone.utc) if task.status == "completed" else None
        )
    task.updated_at = datetime.now(timezone.utc)

    completed_now = was_open and task.status == "completed"
    if completed_now:
        await spawn_recurring_if_needed(db, task=task, trigger="completed")
        await _maybe_activity_for_contact(
            db,
            tenant_id=ctx.tenant_id,
            contact_id=task.contact_id,
            subject=f"Task completed: {task.title}",
            body=None,
            source_id=str(task.id),
            metadata={"task_id": str(task.id), "event": "completed"},
        )
        await publish_crm_event(
            db,
            tenant_id=ctx.tenant_id,
            event_type="task.completed",
            aggregate_type="task",
            aggregate_id=task.id,
            payload={
                "task_id": str(task.id),
                "title": task.title,
                "contact_id": str(task.contact_id) if task.contact_id else None,
            },
        )
    await db.commit()
    await db.refresh(task)
    if completed_now:
        background_tasks.add_task(drain_tenant_jobs, ctx.tenant_id, settings.database_url)
    return await enrich_task(db, task)


@router.put("/{task_id}/associations")
async def put_associations(
    task_id: UUID,
    payload: AssociationsPut,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "activities.write")
    task = await _get_task(db, ctx.tenant_id, task_id)
    await replace_associations(
        db,
        tenant_id=ctx.tenant_id,
        task=task,
        associations=[a.model_dump() for a in payload.associations],
    )
    task.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(task)
    return await enrich_task(db, task)


@router.post("/{task_id}/restore")
async def restore_task(
    task_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "activities.write")
    task = await _get_task(db, ctx.tenant_id, task_id, include_deleted=True)
    if task.soft_deleted_at is None:
        raise HTTPException(status_code=400, detail="Task is not deleted")
    task.soft_deleted_at = None
    task.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(task)
    return await enrich_task(db, task)


@router.delete("/{task_id}")
async def delete_task(
    task_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    hard: bool = Query(default=False),
):
    await require_permission(ctx, db, "activities.write")
    task = await _get_task(db, ctx.tenant_id, task_id, include_deleted=True)
    if hard:
        await db.delete(task)
    else:
        if task.soft_deleted_at is None:
            task.soft_deleted_at = datetime.now(timezone.utc)
            await spawn_recurring_if_needed(db, task=task, trigger="deleted")
            task.updated_at = datetime.now(timezone.utc)
    await db.commit()
    return {"ok": True}
