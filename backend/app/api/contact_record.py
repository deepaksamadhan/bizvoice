"""HubSpot-style contact record sub-resources: tasks, meetings, companies, attachments."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.contacts import (
    contact_companies_payload,
    get_tenant_contact,
    sync_primary_company_link,
)
from app.auth.deps import AuthContext, get_auth_context
from app.auth.rbac import require_permission
from app.config import Settings, get_settings
from app.crm.service import append_activity
from app.crm.task_constants import (
    OPEN_TASK_STATUSES,
    TASK_PRIORITIES,
    TASK_STATUSES,
    TASK_TYPES,
    is_open_task_status,
    normalize_task_status,
)
from app.db.models.calendar_event import CalendarEvent
from app.db.models.company import Company
from app.db.models.contact_company import ContactCompany
from app.db.models.crm_activity import CrmActivity
from app.db.models.crm_attachment import CrmAttachment
from app.crm.task_service import ensure_contact_association, spawn_recurring_if_needed
from app.db.models.crm_task import CrmTask
from app.db.models.membership import Membership
from app.deps import get_db
from app.storage import local as storage

router = APIRouter(prefix="/v1/contacts", tags=["contacts"])

ALLOWED_CONTENT_TYPES = {
    "application/pdf",
    "image/png",
    "image/jpeg",
    "image/gif",
    "image/webp",
    "text/plain",
    "text/csv",
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.ms-excel",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/vnd.ms-powerpoint",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "application/zip",
}


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt else None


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


# --- Tasks -----------------------------------------------------------------


class TaskCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    body: str | None = None
    due_at: datetime | None = None
    priority: str = Field(default="medium", max_length=16)
    task_type: str = Field(default="todo", max_length=16)
    assignee_user_id: UUID | None = None


class TaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    body: str | None = None
    due_at: datetime | None = None
    clear_due_at: bool = False
    status: str | None = Field(default=None, max_length=16)
    priority: str | None = Field(default=None, max_length=16)
    task_type: str | None = Field(default=None, max_length=16)
    assignee_user_id: UUID | None = None
    clear_assignee: bool = False


def _task_item(t: CrmTask) -> dict:
    now = datetime.now(timezone.utc)
    status = normalize_task_status(t.status) or t.status
    return {
        "id": str(t.id),
        "contact_id": str(t.contact_id),
        "title": t.title,
        "body": t.body,
        "due_at": _iso(t.due_at),
        "status": status,
        "priority": t.priority,
        "task_type": t.task_type,
        "assignee_user_id": str(t.assignee_user_id) if t.assignee_user_id else None,
        "completed_at": _iso(t.completed_at),
        "overdue": bool(
            is_open_task_status(status) and t.due_at and t.due_at < now
        ),
        "created_at": _iso(t.created_at),
        "updated_at": _iso(t.updated_at),
    }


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


async def _get_task(db: AsyncSession, tenant_id: str, contact_id: UUID, task_id: UUID) -> CrmTask:
    task = await db.get(CrmTask, task_id)
    if (
        task is None
        or task.tenant_id != tenant_id
        or task.contact_id != contact_id
        or task.soft_deleted_at is not None
    ):
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@router.get("/{contact_id}/tasks")
async def list_tasks(
    contact_id: UUID,
    status: str | None = Query(default=None),
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "activities.read")
    await get_tenant_contact(db, ctx.tenant_id, contact_id)
    stmt = select(CrmTask).where(
        CrmTask.tenant_id == ctx.tenant_id,
        CrmTask.contact_id == contact_id,
        CrmTask.soft_deleted_at.is_(None),
    )
    if status:
        raw = status.strip().lower()
        if raw == "open":
            stmt = stmt.where(CrmTask.status.in_(OPEN_TASK_STATUSES))
        else:
            stmt = stmt.where(
                CrmTask.status == _validate_choice(status, TASK_STATUSES, "status")
            )
    rows = (
        await db.scalars(
            stmt.order_by(
                CrmTask.status.desc(),
                CrmTask.due_at.asc().nulls_last(),
                CrmTask.created_at.desc(),
            )
        )
    ).all()
    return {"items": [_task_item(t) for t in rows]}


@router.post("/{contact_id}/tasks")
async def create_task(
    contact_id: UUID,
    payload: TaskCreate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "activities.write")
    contact = await get_tenant_contact(db, ctx.tenant_id, contact_id)
    await _ensure_assignee(db, ctx.tenant_id, payload.assignee_user_id)
    task = CrmTask(
        tenant_id=ctx.tenant_id,
        contact_id=contact_id,
        title=payload.title.strip(),
        body=payload.body,
        due_at=payload.due_at,
        status="not_started",
        priority=_validate_choice(payload.priority, TASK_PRIORITIES, "priority") or "medium",
        task_type=_validate_choice(payload.task_type, TASK_TYPES, "task_type") or "todo",
        assignee_user_id=payload.assignee_user_id or ctx.user_id,
        created_by_user_id=ctx.user_id,
    )
    db.add(task)
    await db.flush()
    await ensure_contact_association(
        db, tenant_id=ctx.tenant_id, task=task, contact_id=contact_id
    )
    await append_activity(
        db,
        tenant_id=ctx.tenant_id,
        contact_id=contact_id,
        company_id=contact.company_id,
        activity_type="task",
        subject=f"Task created: {task.title}",
        body=task.body,
        source_type="task",
        source_id=str(task.id),
        metadata={"task_id": str(task.id), "due_at": _iso(task.due_at), "event": "created"},
    )
    await db.commit()
    await db.refresh(task)
    return _task_item(task)


@router.patch("/{contact_id}/tasks/{task_id}")
async def update_task(
    contact_id: UUID,
    task_id: UUID,
    payload: TaskUpdate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "activities.write")
    contact = await get_tenant_contact(db, ctx.tenant_id, contact_id)
    task = await _get_task(db, ctx.tenant_id, contact_id, task_id)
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
    if "status" in data and data["status"]:
        task.status = _validate_choice(data["status"], TASK_STATUSES, "status")
        task.completed_at = datetime.now(timezone.utc) if task.status == "completed" else None
    task.updated_at = datetime.now(timezone.utc)

    if was_open and task.status == "completed":
        await spawn_recurring_if_needed(db, task=task, trigger="completed")
        await append_activity(
            db,
            tenant_id=ctx.tenant_id,
            contact_id=contact_id,
            company_id=contact.company_id,
            activity_type="task",
            subject=f"Task completed: {task.title}",
            body=None,
            source_type="task",
            source_id=str(task.id),
            metadata={"task_id": str(task.id), "event": "completed"},
        )
    await db.commit()
    await db.refresh(task)
    return _task_item(task)


@router.delete("/{contact_id}/tasks/{task_id}")
async def delete_task(
    contact_id: UUID,
    task_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "activities.write")
    task = await _get_task(db, ctx.tenant_id, contact_id, task_id)
    task.soft_deleted_at = datetime.now(timezone.utc)
    await spawn_recurring_if_needed(db, task=task, trigger="deleted")
    task.updated_at = datetime.now(timezone.utc)
    await db.commit()
    return {"ok": True}


# --- Meetings --------------------------------------------------------------


class MeetingCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    description: str | None = None
    starts_at: datetime
    ends_at: datetime | None = None
    duration_min: int | None = Field(default=None, ge=5, le=24 * 60)
    outcome: str | None = Field(default=None, max_length=64)


def _meeting_item(e: CalendarEvent) -> dict:
    return {
        "id": str(e.id),
        "title": e.title,
        "description": e.description,
        "starts_at": _iso(e.starts_at),
        "ends_at": _iso(e.ends_at),
        "status": e.status,
        "contact_id": str(e.contact_id) if e.contact_id else None,
    }


@router.get("/{contact_id}/meetings")
async def list_meetings(
    contact_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "calendar.read")
    await get_tenant_contact(db, ctx.tenant_id, contact_id)
    rows = (
        await db.scalars(
            select(CalendarEvent)
            .where(
                CalendarEvent.tenant_id == ctx.tenant_id,
                CalendarEvent.contact_id == contact_id,
            )
            .order_by(CalendarEvent.starts_at.desc())
            .limit(100)
        )
    ).all()
    return {"items": [_meeting_item(e) for e in rows]}


@router.post("/{contact_id}/meetings")
async def create_meeting(
    contact_id: UUID,
    payload: MeetingCreate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "calendar.write")
    await require_permission(ctx, db, "activities.write")
    contact = await get_tenant_contact(db, ctx.tenant_id, contact_id)
    ends_at = payload.ends_at
    if ends_at is None and payload.duration_min:
        ends_at = payload.starts_at + timedelta(minutes=payload.duration_min)
    if ends_at is not None and ends_at < payload.starts_at:
        raise HTTPException(status_code=422, detail="ends_at must be after starts_at")
    event = CalendarEvent(
        tenant_id=ctx.tenant_id,
        title=payload.title.strip(),
        description=payload.description,
        starts_at=payload.starts_at,
        ends_at=ends_at,
        contact_phone=contact.phone_e164,
        contact_id=contact_id,
        status="scheduled",
    )
    db.add(event)
    await db.flush()
    activity = await append_activity(
        db,
        tenant_id=ctx.tenant_id,
        contact_id=contact_id,
        company_id=contact.company_id,
        activity_type="meeting",
        subject=event.title,
        body=payload.description,
        occurred_at=payload.starts_at,
        source_type="manual",
        source_id=str(event.id),
        metadata={
            "calendar_event_id": str(event.id),
            "starts_at": _iso(event.starts_at),
            "ends_at": _iso(event.ends_at),
            "outcome": payload.outcome,
        },
    )
    await db.commit()
    await db.refresh(event)
    return {"meeting": _meeting_item(event), "activity_id": str(activity.id)}


# --- Companies (many-to-many) ----------------------------------------------


class CompanyLink(BaseModel):
    company_id: UUID
    is_primary: bool = False
    label: str | None = Field(default=None, max_length=64)


class CompanyLinkUpdate(BaseModel):
    is_primary: bool | None = None
    label: str | None = Field(default=None, max_length=64)


async def _company(db: AsyncSession, tenant_id: str, company_id: UUID) -> Company:
    company = await db.get(Company, company_id)
    if company is None or company.tenant_id != tenant_id:
        raise HTTPException(status_code=400, detail="Invalid company_id")
    return company


async def _set_primary(db: AsyncSession, tenant_id: str, contact, company: Company) -> None:
    contact.company_id = company.id
    contact.company = company.name
    contact.updated_at = datetime.now(timezone.utc)
    await sync_primary_company_link(db, tenant_id, contact.id, company.id)


@router.get("/{contact_id}/companies")
async def list_companies(
    contact_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "contacts.read")
    await get_tenant_contact(db, ctx.tenant_id, contact_id)
    return {"items": await contact_companies_payload(db, ctx.tenant_id, contact_id)}


@router.post("/{contact_id}/companies")
async def link_company(
    contact_id: UUID,
    payload: CompanyLink,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "contacts.write")
    contact = await get_tenant_contact(db, ctx.tenant_id, contact_id)
    company = await _company(db, ctx.tenant_id, payload.company_id)
    existing = await db.scalar(
        select(ContactCompany).where(
            ContactCompany.tenant_id == ctx.tenant_id,
            ContactCompany.contact_id == contact_id,
            ContactCompany.company_id == company.id,
        )
    )
    if existing is None:
        existing = ContactCompany(
            tenant_id=ctx.tenant_id,
            contact_id=contact_id,
            company_id=company.id,
            is_primary=False,
            label=payload.label,
        )
        db.add(existing)
        await db.flush()
    elif payload.label is not None:
        existing.label = payload.label
    if payload.is_primary or contact.company_id is None:
        await _set_primary(db, ctx.tenant_id, contact, company)
    await db.commit()
    return {"items": await contact_companies_payload(db, ctx.tenant_id, contact_id)}


@router.patch("/{contact_id}/companies/{company_id}")
async def update_company_link(
    contact_id: UUID,
    company_id: UUID,
    payload: CompanyLinkUpdate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "contacts.write")
    contact = await get_tenant_contact(db, ctx.tenant_id, contact_id)
    link = await db.scalar(
        select(ContactCompany).where(
            ContactCompany.tenant_id == ctx.tenant_id,
            ContactCompany.contact_id == contact_id,
            ContactCompany.company_id == company_id,
        )
    )
    if link is None:
        raise HTTPException(status_code=404, detail="Company association not found")
    data = payload.model_dump(exclude_unset=True)
    if "label" in data:
        link.label = data["label"]
    if data.get("is_primary"):
        await _set_primary(db, ctx.tenant_id, contact, await _company(db, ctx.tenant_id, company_id))
    await db.commit()
    return {"items": await contact_companies_payload(db, ctx.tenant_id, contact_id)}


@router.delete("/{contact_id}/companies/{company_id}")
async def unlink_company(
    contact_id: UUID,
    company_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "contacts.write")
    contact = await get_tenant_contact(db, ctx.tenant_id, contact_id)
    link = await db.scalar(
        select(ContactCompany).where(
            ContactCompany.tenant_id == ctx.tenant_id,
            ContactCompany.contact_id == contact_id,
            ContactCompany.company_id == company_id,
        )
    )
    if link is None:
        raise HTTPException(status_code=404, detail="Company association not found")
    was_primary = link.is_primary
    await db.delete(link)
    await db.flush()
    if was_primary or contact.company_id == company_id:
        next_link = await db.scalar(
            select(ContactCompany)
            .where(
                ContactCompany.tenant_id == ctx.tenant_id,
                ContactCompany.contact_id == contact_id,
            )
            .order_by(ContactCompany.created_at.asc())
            .limit(1)
        )
        if next_link is not None:
            await _set_primary(
                db, ctx.tenant_id, contact, await _company(db, ctx.tenant_id, next_link.company_id)
            )
        else:
            contact.company_id = None
            contact.updated_at = datetime.now(timezone.utc)
    await db.commit()
    return {"items": await contact_companies_payload(db, ctx.tenant_id, contact_id)}


# --- Attachments -----------------------------------------------------------


def _attachment_item(a: CrmAttachment) -> dict:
    return {
        "id": str(a.id),
        "contact_id": str(a.contact_id),
        "activity_id": str(a.activity_id) if a.activity_id else None,
        "filename": a.filename,
        "content_type": a.content_type,
        "size_bytes": a.size_bytes,
        "download_url": f"/v1/contacts/{a.contact_id}/attachments/{a.id}/download",
        "created_at": _iso(a.created_at),
    }


async def _get_attachment(
    db: AsyncSession, tenant_id: str, contact_id: UUID, attachment_id: UUID
) -> CrmAttachment:
    row = await db.get(CrmAttachment, attachment_id)
    if row is None or row.tenant_id != tenant_id or row.contact_id != contact_id:
        raise HTTPException(status_code=404, detail="Attachment not found")
    return row


@router.get("/{contact_id}/attachments")
async def list_attachments(
    contact_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "contacts.read")
    await get_tenant_contact(db, ctx.tenant_id, contact_id)
    rows = (
        await db.scalars(
            select(CrmAttachment)
            .where(
                CrmAttachment.tenant_id == ctx.tenant_id,
                CrmAttachment.contact_id == contact_id,
            )
            .order_by(CrmAttachment.created_at.desc())
        )
    ).all()
    return {"items": [_attachment_item(a) for a in rows]}


@router.post("/{contact_id}/attachments")
async def upload_attachment(
    contact_id: UUID,
    file: UploadFile = File(...),
    activity_id: UUID | None = Form(default=None),
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    await require_permission(ctx, db, "contacts.write")
    await get_tenant_contact(db, ctx.tenant_id, contact_id)
    content_type = (file.content_type or "").split(";")[0].strip().lower()
    if content_type not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(status_code=415, detail="File type not allowed")
    if activity_id is not None:
        activity = await db.get(CrmActivity, activity_id)
        if activity is None or activity.tenant_id != ctx.tenant_id or activity.contact_id != contact_id:
            raise HTTPException(status_code=400, detail="Invalid activity_id")
    data = await file.read(settings.attachments_max_bytes + 1)
    if len(data) > settings.attachments_max_bytes:
        raise HTTPException(status_code=413, detail="File exceeds 10 MB limit")
    if not data:
        raise HTTPException(status_code=422, detail="File is empty")
    key = storage.save_bytes(settings, ctx.tenant_id, contact_id, data)
    filename = (file.filename or "attachment").replace("/", "_").replace("\\", "_")[:255]
    row = CrmAttachment(
        tenant_id=ctx.tenant_id,
        contact_id=contact_id,
        activity_id=activity_id,
        filename=filename,
        content_type=content_type,
        size_bytes=len(data),
        storage_key=key,
        uploaded_by_user_id=ctx.user_id,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return _attachment_item(row)


@router.get("/{contact_id}/attachments/{attachment_id}/download")
async def download_attachment(
    contact_id: UUID,
    attachment_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    await require_permission(ctx, db, "contacts.read")
    row = await _get_attachment(db, ctx.tenant_id, contact_id, attachment_id)
    path = storage.file_path(settings, row.storage_key)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="File missing from storage")
    return FileResponse(
        path, media_type=row.content_type or "application/octet-stream", filename=row.filename
    )


@router.delete("/{contact_id}/attachments/{attachment_id}")
async def delete_attachment(
    contact_id: UUID,
    attachment_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    await require_permission(ctx, db, "contacts.write")
    row = await _get_attachment(db, ctx.tenant_id, contact_id, attachment_id)
    key = row.storage_key
    await db.delete(row)
    await db.commit()
    storage.delete_key(settings, key)
    return {"ok": True}
