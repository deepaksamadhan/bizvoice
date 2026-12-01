"""Contacts CRM entity APIs (M9 + HubSpot Contacts parity)."""

from __future__ import annotations

import csv
import io
import uuid
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import AuthContext, get_auth_context
from app.auth.rbac import require_permission
from app.config import Settings, get_settings
from app.crm.events import publish_crm_event
from app.crm.service import (
    append_activity,
    contact_timeline_page,
    last_contacted_at,
    linked_voice_calls,
    normalize_phone,
)
from app.workflows.jobs import drain_tenant_jobs
from app.db.models.company import Company
from app.db.models.contact import Contact
from app.db.models.contact_company import ContactCompany
from app.db.models.conversation import Conversation
from app.db.models.crm_activity import CrmActivity
from app.db.models.crm_view import TenantCrmSettings
from app.db.models.membership import Membership
from app.db.models.user import User
from app.db.models.voice_message import VoiceMessage
from app.deps import get_db
from app.integrations.vobiz_recordings import (
    attach_recording_to_call,
    list_recent_recordings,
)

router = APIRouter(prefix="/v1/contacts", tags=["contacts"])

CONTACT_SORT_KEYS = frozenset({"created", "updated", "name", "email"})


class ContactCreate(BaseModel):
    full_name: str | None = Field(default=None, max_length=255)
    first_name: str | None = Field(default=None, max_length=120)
    last_name: str | None = Field(default=None, max_length=120)
    phone_e164: str | None = Field(default=None, max_length=32)
    email: str | None = Field(default=None, max_length=320)
    company: str | None = Field(default=None, max_length=255)
    company_id: UUID | None = None
    lifecycle_status: str | None = Field(default="lead", max_length=32)
    lead_status: str | None = Field(default=None, max_length=64)
    job_title: str | None = Field(default=None, max_length=120)
    city: str | None = Field(default=None, max_length=120)
    owner_user_id: UUID | None = None
    source: str | None = Field(default=None, max_length=64)
    notes: str | None = None
    metadata: dict | None = None


class ContactUpdate(BaseModel):
    full_name: str | None = Field(default=None, max_length=255)
    phone_e164: str | None = Field(default=None, max_length=32)
    email: str | None = Field(default=None, max_length=320)
    company: str | None = Field(default=None, max_length=255)
    company_id: UUID | None = None
    clear_company_id: bool = False
    lifecycle_status: str | None = Field(default=None, max_length=32)
    source: str | None = Field(default=None, max_length=64)
    notes: str | None = None
    metadata: dict | None = None
    owner_user_id: UUID | None = None
    clear_owner: bool = False
    city: str | None = Field(default=None, max_length=120)
    lead_status: str | None = Field(default=None, max_length=64)
    job_title: str | None = Field(default=None, max_length=120)


class ContactBulkBody(BaseModel):
    action: str = Field(
        ...,
        pattern="^(delete|restore|change_lifecycle|assign)$",
    )
    ids: list[UUID] = Field(..., min_length=1, max_length=200)
    lifecycle_status: str | None = Field(default=None, max_length=32)
    owner_user_id: UUID | None = None


class ActivityCreate(BaseModel):
    activity_type: str = Field(default="note", max_length=32)
    subject: str | None = Field(default=None, max_length=255)
    body: str | None = None
    occurred_at: datetime | None = None
    metadata: dict | None = None


class ActivityUpdate(BaseModel):
    subject: str | None = Field(default=None, max_length=255)
    body: str | None = None
    occurred_at: datetime | None = None
    metadata: dict | None = None


def _compose_full_name(
    full_name: str | None,
    first_name: str | None,
    last_name: str | None,
) -> str | None:
    if full_name and full_name.strip():
        return full_name.strip()
    parts = [p.strip() for p in (first_name or "", last_name or "") if p and p.strip()]
    return " ".join(parts) or None


def _item(c: Contact) -> dict:
    return {
        "id": str(c.id),
        "full_name": c.full_name,
        "phone_e164": c.phone_e164,
        "email": c.email,
        "company": c.company,
        "company_id": str(c.company_id) if c.company_id else None,
        "lifecycle_status": c.lifecycle_status,
        "lead_status": c.lead_status,
        "job_title": c.job_title,
        "city": c.city,
        "owner_user_id": str(c.owner_user_id) if c.owner_user_id else None,
        "source": c.source,
        "notes": c.notes,
        "metadata": c.metadata_json,
        "soft_deleted_at": (
            c.soft_deleted_at.isoformat() if c.soft_deleted_at else None
        ),
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "updated_at": c.updated_at.isoformat() if c.updated_at else None,
    }


async def contact_companies_payload(
    db: AsyncSession, tenant_id: str, contact_id: UUID
) -> list[dict]:
    rows = (
        await db.execute(
            select(ContactCompany, Company)
            .join(Company, Company.id == ContactCompany.company_id)
            .where(
                ContactCompany.tenant_id == tenant_id,
                ContactCompany.contact_id == contact_id,
            )
            .order_by(ContactCompany.is_primary.desc(), Company.name.asc())
        )
    ).all()
    return [
        {
            "company_id": str(company.id),
            "name": company.name,
            "domain": company.domain,
            "phone": company.phone,
            "is_primary": link.is_primary,
            "label": link.label,
        }
        for link, company in rows
    ]


async def _detail(db: AsyncSession, tenant_id: str, c: Contact) -> dict:
    data = _item(c)
    owner = None
    if c.owner_user_id:
        user = await db.get(User, c.owner_user_id)
        if user is not None:
            owner = {
                "user_id": str(user.id),
                "email": user.email,
                "full_name": user.full_name,
            }
    data["owner"] = owner
    data["companies"] = await contact_companies_payload(db, tenant_id, c.id)
    last = await last_contacted_at(db, tenant_id=tenant_id, contact=c)
    data["last_contacted_at"] = last.isoformat() if last else None
    return data


def _activity_item(a: CrmActivity) -> dict:
    return {
        "id": str(a.id),
        "contact_id": str(a.contact_id),
        "company_id": str(a.company_id) if a.company_id else None,
        "activity_type": a.activity_type,
        "subject": a.subject,
        "body": a.body,
        "occurred_at": a.occurred_at.isoformat() if a.occurred_at else None,
        "source_type": a.source_type,
        "source_id": a.source_id,
        "metadata": a.metadata_json or {},
        "editable": a.source_type == "manual",
        "created_at": a.created_at.isoformat() if a.created_at else None,
    }


def _label(value: str | None) -> str:
    return (value or "—").replace("_", " ").strip().title() or "—"


async def _ensure_member(db: AsyncSession, tenant_id: str, user_id: UUID) -> User:
    membership = await db.scalar(
        select(Membership).where(
            Membership.tenant_id == tenant_id, Membership.user_id == user_id
        )
    )
    user = await db.get(User, user_id)
    if membership is None or user is None:
        raise HTTPException(status_code=400, detail="Owner must be a member of this tenant")
    return user


async def get_tenant_contact(db: AsyncSession, tenant_id: str, contact_id: UUID) -> Contact:
    row = await db.get(Contact, contact_id)
    if row is None or row.tenant_id != tenant_id:
        raise HTTPException(status_code=404, detail="Contact not found")
    return row


async def _ensure_company(
    db: AsyncSession, tenant_id: str, company_id: UUID | None
) -> None:
    if company_id is None:
        return
    row = await db.get(Company, company_id)
    if row is None or row.tenant_id != tenant_id:
        raise HTTPException(status_code=400, detail="Invalid company_id")


@router.get("")
async def list_contacts(
    ctx: AuthContext = Depends(get_auth_context),
    q: str | None = Query(default=None),
    lifecycle_status: str | None = Query(default=None),
    lead_status: str | None = Query(default=None),
    owner_user_id: UUID | None = Query(default=None),
    unassigned: bool = Query(default=False),
    created_after: datetime | None = Query(default=None),
    deleted_only: bool = Query(default=False),
    sort: str | None = Query(default="updated"),
    sort_dir: str = Query(default="desc"),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "contacts.read")
    stmt = select(Contact).where(Contact.tenant_id == ctx.tenant_id)
    if deleted_only:
        stmt = stmt.where(Contact.soft_deleted_at.is_not(None))
    else:
        stmt = stmt.where(Contact.soft_deleted_at.is_(None))
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Contact.full_name.ilike(like),
                Contact.phone_e164.ilike(like),
                Contact.email.ilike(like),
                Contact.company.ilike(like),
                Contact.job_title.ilike(like),
            )
        )
    if lifecycle_status and lifecycle_status.strip():
        stmt = stmt.where(
            Contact.lifecycle_status == lifecycle_status.strip().lower()
        )
    if lead_status and lead_status.strip():
        stmt = stmt.where(Contact.lead_status == lead_status.strip().lower())
    if unassigned:
        stmt = stmt.where(Contact.owner_user_id.is_(None))
    elif owner_user_id is not None:
        stmt = stmt.where(Contact.owner_user_id == owner_user_id)
    if created_after is not None:
        stmt = stmt.where(Contact.created_at >= created_after)

    sort_key = (sort or "updated").strip().lower()
    if sort_key not in CONTACT_SORT_KEYS:
        sort_key = "updated"
    ascending = (sort_dir or "desc").strip().lower() == "asc"
    if sort_key == "name":
        col = Contact.full_name
    elif sort_key == "email":
        col = Contact.email
    elif sort_key == "created":
        col = Contact.created_at
    else:
        col = Contact.updated_at
    order = col.asc().nulls_last() if ascending else col.desc().nulls_last()

    total = await db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = (await db.scalars(stmt.order_by(order).offset(offset).limit(limit))).all()
    return {"items": [_item(c) for c in rows], "total": int(total or 0)}


@router.post("")
async def create_contact(
    payload: ContactCreate,
    background_tasks: BackgroundTasks,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    await require_permission(ctx, db, "contacts.write")
    phone = normalize_phone(payload.phone_e164)
    await _ensure_company(db, ctx.tenant_id, payload.company_id)
    full_name = _compose_full_name(
        payload.full_name, payload.first_name, payload.last_name
    )
    email = (payload.email or "").strip().lower() or None
    if not full_name and not email and not phone:
        raise HTTPException(
            status_code=400,
            detail="Provide a name, email, or phone",
        )
    if phone:
        existing = await db.scalar(
            select(Contact).where(
                Contact.tenant_id == ctx.tenant_id,
                Contact.phone_e164 == phone,
                Contact.soft_deleted_at.is_(None),
            )
        )
        if existing is not None:
            raise HTTPException(
                status_code=409, detail="Contact with this phone already exists"
            )

    owner = payload.owner_user_id
    if owner is None and getattr(ctx, "user_id", None):
        owner = ctx.user_id
    if owner is not None:
        await _ensure_member(db, ctx.tenant_id, owner)

    row = Contact(
        tenant_id=ctx.tenant_id,
        full_name=full_name,
        phone_e164=phone,
        email=email,
        company=payload.company,
        company_id=payload.company_id,
        lifecycle_status=(payload.lifecycle_status or "lead").strip().lower(),
        lead_status=(payload.lead_status.strip().lower() if payload.lead_status else None),
        job_title=(payload.job_title.strip() if payload.job_title else None),
        city=(payload.city.strip() if payload.city else None),
        owner_user_id=owner,
        source=payload.source,
        notes=payload.notes,
        metadata_json=payload.metadata,
    )
    db.add(row)
    await db.flush()
    if payload.company_id:
        await sync_primary_company_link(db, ctx.tenant_id, row.id, payload.company_id)
    await publish_crm_event(
        db,
        tenant_id=ctx.tenant_id,
        event_type="contact.created",
        aggregate_type="contact",
        aggregate_id=row.id,
        payload={
            "contact_id": str(row.id),
            "email": row.email,
            "full_name": row.full_name,
            "lifecycle_status": row.lifecycle_status,
            "owner_user_id": str(row.owner_user_id) if row.owner_user_id else None,
            "company_id": str(row.company_id) if row.company_id else None,
        },
    )
    await db.commit()
    await db.refresh(row)
    background_tasks.add_task(drain_tenant_jobs, ctx.tenant_id, settings.database_url)
    return _item(row)


@router.post("/bulk")
async def bulk_contacts(
    payload: ContactBulkBody,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "contacts.write")
    rows = (
        await db.scalars(
            select(Contact).where(
                Contact.tenant_id == ctx.tenant_id,
                Contact.id.in_(payload.ids),
            )
        )
    ).all()
    if len(rows) != len(set(payload.ids)):
        raise HTTPException(status_code=404, detail="One or more contacts not found")

    now = datetime.now(timezone.utc)
    if payload.action == "delete":
        for row in rows:
            row.soft_deleted_at = now
            row.updated_at = now
    elif payload.action == "restore":
        for row in rows:
            row.soft_deleted_at = None
            row.updated_at = now
    elif payload.action == "change_lifecycle":
        if not payload.lifecycle_status or not payload.lifecycle_status.strip():
            raise HTTPException(status_code=400, detail="lifecycle_status required")
        status = payload.lifecycle_status.strip().lower()
        for row in rows:
            row.lifecycle_status = status
            row.updated_at = now
    elif payload.action == "assign":
        if payload.owner_user_id is not None:
            await _ensure_member(db, ctx.tenant_id, payload.owner_user_id)
        for row in rows:
            row.owner_user_id = payload.owner_user_id
            row.updated_at = now

    await db.commit()
    return {"ok": True, "count": len(rows)}


@router.get("/export")
async def export_contacts(
    ctx: AuthContext = Depends(get_auth_context),
    q: str | None = Query(default=None),
    lifecycle_status: str | None = Query(default=None),
    owner_user_id: UUID | None = Query(default=None),
    unassigned: bool = Query(default=False),
    deleted_only: bool = Query(default=False),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "contacts.read")
    stmt = select(Contact).where(Contact.tenant_id == ctx.tenant_id)
    if deleted_only:
        stmt = stmt.where(Contact.soft_deleted_at.is_not(None))
    else:
        stmt = stmt.where(Contact.soft_deleted_at.is_(None))
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Contact.full_name.ilike(like),
                Contact.email.ilike(like),
                Contact.phone_e164.ilike(like),
                Contact.company.ilike(like),
            )
        )
    if lifecycle_status and lifecycle_status.strip():
        stmt = stmt.where(
            Contact.lifecycle_status == lifecycle_status.strip().lower()
        )
    if unassigned:
        stmt = stmt.where(Contact.owner_user_id.is_(None))
    elif owner_user_id is not None:
        stmt = stmt.where(Contact.owner_user_id == owner_user_id)

    rows = (
        await db.scalars(stmt.order_by(Contact.updated_at.desc()).limit(2000))
    ).all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "full_name",
            "email",
            "phone_e164",
            "company",
            "lifecycle_status",
            "lead_status",
            "job_title",
            "city",
            "owner_user_id",
            "notes",
        ]
    )
    for row in rows:
        writer.writerow(
            [
                row.full_name or "",
                row.email or "",
                row.phone_e164 or "",
                row.company or "",
                row.lifecycle_status or "",
                row.lead_status or "",
                row.job_title or "",
                row.city or "",
                str(row.owner_user_id) if row.owner_user_id else "",
                (row.notes or "").replace("\n", " ").strip(),
            ]
        )
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={
            "Content-Disposition": 'attachment; filename="contacts-export.csv"'
        },
    )


@router.post("/import")
async def import_contacts(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    file: UploadFile = File(...),
):
    await require_permission(ctx, db, "contacts.write")
    raw = await file.read()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail="CSV must be UTF-8") from exc

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise HTTPException(status_code=400, detail="CSV has no header row")

    def _cell(row: dict, *keys: str) -> str:
        lower = {
            str(k).strip().lower(): (v or "") for k, v in row.items() if k is not None
        }
        for key in keys:
            val = lower.get(key.lower())
            if val is not None and str(val).strip():
                return str(val).strip()
        return ""

    batch_id = uuid.uuid4().hex[:16]
    created = 0
    errors: list[dict] = []
    owner_default = getattr(ctx, "user_id", None)

    for i, row in enumerate(reader, start=2):
        first = _cell(row, "first_name", "First name", "First Name")
        last = _cell(row, "last_name", "Last name", "Last Name")
        full_name = _compose_full_name(
            _cell(row, "full_name", "name", "Name", "Contact name", "Contact Name")
            or None,
            first or None,
            last or None,
        )
        email = (_cell(row, "email", "Email", "E-mail") or "").lower() or None
        phone_raw = _cell(row, "phone_e164", "phone", "Phone", "Phone Number", "Phone number")
        phone = normalize_phone(phone_raw) if phone_raw else None
        if not full_name and not email and not phone:
            errors.append({"row": i, "error": "name, email, or phone required"})
            continue

        lifecycle = (
            _cell(
                row,
                "lifecycle_status",
                "lifecycle stage",
                "Lifecycle Stage",
                "Lifecycle stage",
            )
            or "lead"
        ).strip().lower().replace(" ", "_")
        lead = _cell(row, "lead_status", "Lead Status", "Lead status") or None
        if lead:
            lead = lead.strip().lower().replace(" ", "_")
        job_title = _cell(row, "job_title", "Job Title", "Job title", "Title") or None
        city = _cell(row, "city", "City") or None
        company = _cell(row, "company", "Company", "Primary company") or None
        notes = _cell(row, "notes", "Notes", "Description") or None

        if phone:
            existing = await db.scalar(
                select(Contact).where(
                    Contact.tenant_id == ctx.tenant_id,
                    Contact.phone_e164 == phone,
                    Contact.soft_deleted_at.is_(None),
                )
            )
            if existing is not None:
                errors.append({"row": i, "error": "phone already exists"})
                continue

        db.add(
            Contact(
                tenant_id=ctx.tenant_id,
                full_name=full_name[:255] if full_name else None,
                email=email[:320] if email else None,
                phone_e164=phone,
                company=company[:255] if company else None,
                lifecycle_status=lifecycle[:32],
                lead_status=lead[:64] if lead else None,
                job_title=job_title[:120] if job_title else None,
                city=city[:120] if city else None,
                notes=notes,
                owner_user_id=owner_default,
                metadata_json={"import_batch_id": batch_id},
            )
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


@router.get("/{contact_id}")
async def get_contact(
    contact_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "contacts.read")
    row = await get_tenant_contact(db, ctx.tenant_id, contact_id)
    return await _detail(db, ctx.tenant_id, row)


@router.get("/{contact_id}/timeline")
async def get_contact_timeline(
    contact_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    limit: int = Query(default=50, ge=1, le=200),
    types: str | None = Query(
        default=None,
        description="Comma-separated categories: note,email,call,task,meeting,message,system",
    ),
    before: datetime | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "contacts.read")
    await require_permission(ctx, db, "activities.read")
    await get_tenant_contact(db, ctx.tenant_id, contact_id)
    wanted = {t.strip().lower() for t in (types or "").split(",") if t.strip()}
    return await contact_timeline_page(
        db,
        tenant_id=ctx.tenant_id,
        contact_id=contact_id,
        types=wanted or None,
        before=before,
        limit=limit,
    )


@router.get("/{contact_id}/calls")
async def list_contact_calls(
    contact_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    limit: int = Query(default=20, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """Voice calls for this contact (phone match + metadata.contact_id) with recordings."""
    await require_permission(ctx, db, "contacts.read")
    row = await db.get(Contact, contact_id)
    if row is None or row.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Contact not found")

    try:
        await require_permission(ctx, db, "voice.read")
    except HTTPException:
        return {"items": []}

    linked = (
        await linked_voice_calls(db, tenant_id=ctx.tenant_id, contact=row, scan_limit=100)
    )[:limit]

    recordings = await list_recent_recordings(settings, limit=50)
    dirty = False
    items: list[dict] = []
    for call in linked:
        messages = (
            await db.scalars(
                select(VoiceMessage)
                .where(
                    VoiceMessage.call_id == call.id,
                    VoiceMessage.tenant_id == ctx.tenant_id,
                )
                .order_by(VoiceMessage.created_at.asc())
            )
        ).all()
        rec = await attach_recording_to_call(
            db, settings, call, recordings_cache=recordings
        )
        if rec:
            dirty = True
        cmeta = call.metadata_json or {}
        recording_url = (
            (rec or {}).get("recording_url")
            or cmeta.get("recording_url")
            or cmeta.get("recording")
            or cmeta.get("vobiz_recording_url")
        )
        items.append(
            {
                "id": str(call.id),
                "provider_call_id": call.provider_call_id,
                "direction": call.direction,
                "from_e164": call.from_e164,
                "to_e164": call.to_e164,
                "status": call.status,
                "started_at": call.started_at.isoformat() if call.started_at else None,
                "ended_at": call.ended_at.isoformat() if call.ended_at else None,
                "duration_sec": call.duration_sec,
                "summary": call.summary,
                "recording_url": recording_url,
                "recording_play_url": (
                    f"/v1/calls/{call.id}/recording" if recording_url else None
                ),
                "messages": [
                    {
                        "id": str(m.id),
                        "role": m.role,
                        "text": m.text,
                        "created_at": m.created_at.isoformat()
                        if m.created_at
                        else None,
                    }
                    for m in messages
                ],
            }
        )
    if dirty:
        await db.commit()
    return {"items": items}


@router.get("/{contact_id}/conversations")
async def list_contact_conversations(
    contact_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "contacts.read")
    await require_permission(ctx, db, "conversations.read")
    row = await db.get(Contact, contact_id)
    if row is None or row.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Contact not found")
    rows = (
        await db.scalars(
            select(Conversation)
            .where(
                Conversation.tenant_id == ctx.tenant_id,
                Conversation.contact_id == contact_id,
            )
            .order_by(Conversation.last_activity_at.desc().nullslast())
            .limit(limit)
        )
    ).all()
    return {
        "items": [
            {
                "id": str(c.id),
                "channel": c.channel,
                "status": c.status,
                "subject": c.subject,
                "last_activity_at": (
                    c.last_activity_at.isoformat() if c.last_activity_at else None
                ),
            }
            for c in rows
        ]
    }


@router.get("/{contact_id}/activities")
async def list_contact_activities(
    contact_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "activities.read")
    row = await db.get(Contact, contact_id)
    if row is None or row.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Contact not found")
    rows = (
        await db.scalars(
            select(CrmActivity)
            .where(
                CrmActivity.tenant_id == ctx.tenant_id,
                CrmActivity.contact_id == contact_id,
            )
            .order_by(CrmActivity.occurred_at.desc())
            .limit(limit)
        )
    ).all()
    return {"items": [_activity_item(a) for a in rows]}


@router.post("/{contact_id}/activities")
async def create_contact_activity(
    contact_id: UUID,
    payload: ActivityCreate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "activities.write")
    row = await db.get(Contact, contact_id)
    if row is None or row.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Contact not found")
    activity = await append_activity(
        db,
        tenant_id=ctx.tenant_id,
        contact_id=contact_id,
        company_id=row.company_id,
        activity_type=(payload.activity_type or "note").strip(),
        subject=payload.subject,
        body=payload.body,
        occurred_at=payload.occurred_at,
        source_type="manual",
        metadata=payload.metadata,
    )
    await db.commit()
    await db.refresh(activity)
    return _activity_item(activity)


async def _manual_activity(
    db: AsyncSession, tenant_id: str, contact_id: UUID, activity_id: UUID
) -> CrmActivity:
    activity = await db.get(CrmActivity, activity_id)
    if (
        activity is None
        or activity.tenant_id != tenant_id
        or activity.contact_id != contact_id
    ):
        raise HTTPException(status_code=404, detail="Activity not found")
    if activity.source_type != "manual":
        raise HTTPException(
            status_code=409, detail="Only manually logged activities can be changed"
        )
    return activity


@router.patch("/{contact_id}/activities/{activity_id}")
async def update_contact_activity(
    contact_id: UUID,
    activity_id: UUID,
    payload: ActivityUpdate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "activities.write")
    activity = await _manual_activity(db, ctx.tenant_id, contact_id, activity_id)
    data = payload.model_dump(exclude_unset=True)
    if "metadata" in data:
        activity.metadata_json = {**(activity.metadata_json or {}), **(data.pop("metadata") or {})}
    for key, value in data.items():
        if key == "occurred_at" and value is None:
            continue
        setattr(activity, key, value)
    await db.commit()
    await db.refresh(activity)
    return _activity_item(activity)


@router.delete("/{contact_id}/activities/{activity_id}")
async def delete_contact_activity(
    contact_id: UUID,
    activity_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "activities.write")
    activity = await _manual_activity(db, ctx.tenant_id, contact_id, activity_id)
    await db.delete(activity)
    await db.commit()
    return {"ok": True}


@router.patch("/{contact_id}")
async def update_contact(
    contact_id: UUID,
    payload: ContactUpdate,
    background_tasks: BackgroundTasks,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    await require_permission(ctx, db, "contacts.write")
    row = await get_tenant_contact(db, ctx.tenant_id, contact_id)
    data = payload.model_dump(exclude_unset=True)
    clear_company = data.pop("clear_company_id", False)
    clear_owner = data.pop("clear_owner", False)
    if "metadata" in data:
        row.metadata_json = data.pop("metadata")
    if "phone_e164" in data:
        data["phone_e164"] = normalize_phone(data["phone_e164"])
    if "email" in data and data["email"]:
        data["email"] = str(data["email"]).strip().lower()
    if "company_id" in data:
        await _ensure_company(db, ctx.tenant_id, data["company_id"])
    if clear_company:
        data["company_id"] = None
    if data.get("owner_user_id") is not None:
        await _ensure_member(db, ctx.tenant_id, data["owner_user_id"])
    elif "owner_user_id" in data:
        data.pop("owner_user_id")
    if clear_owner:
        data["owner_user_id"] = None
    if "lifecycle_status" in data and data["lifecycle_status"]:
        data["lifecycle_status"] = str(data["lifecycle_status"]).strip().lower()

    events: list[tuple[str, str, dict]] = []
    owner_changed = False
    prev_owner = row.owner_user_id
    changed_fields: list[str] = []
    if "lifecycle_status" in data and data["lifecycle_status"] != row.lifecycle_status:
        changed_fields.append("lifecycle_status")
        events.append(
            (
                f"Lifecycle stage changed to {_label(data['lifecycle_status'])}",
                f"From {_label(row.lifecycle_status)}",
                {"field": "lifecycle_status", "from": row.lifecycle_status, "to": data["lifecycle_status"]},
            )
        )
    if "lead_status" in data and data["lead_status"] != row.lead_status:
        changed_fields.append("lead_status")
        events.append(
            (
                f"Lead status changed to {_label(data['lead_status'])}",
                f"From {_label(row.lead_status)}",
                {"field": "lead_status", "from": row.lead_status, "to": data["lead_status"]},
            )
        )
    if "owner_user_id" in data and data["owner_user_id"] != row.owner_user_id:
        owner_changed = True
        changed_fields.append("owner_user_id")
        new_owner = data["owner_user_id"]
        owner_name = "nobody"
        if new_owner is not None:
            user = await db.get(User, new_owner)
            owner_name = (user.full_name or user.email) if user else str(new_owner)
        events.append(
            (
                f"Contact owner set to {owner_name}" if new_owner else "Contact owner removed",
                None,
                {
                    "field": "owner_user_id",
                    "from": str(row.owner_user_id) if row.owner_user_id else None,
                    "to": str(new_owner) if new_owner else None,
                },
            )
        )

    for key, value in data.items():
        if key not in changed_fields and getattr(row, key, None) != value:
            changed_fields.append(key)
        setattr(row, key, value)
    row.updated_at = datetime.now(timezone.utc)
    if "company_id" in data:
        await sync_primary_company_link(db, ctx.tenant_id, row.id, data["company_id"])
    for subject, body, meta in events:
        await append_activity(
            db,
            tenant_id=ctx.tenant_id,
            contact_id=row.id,
            company_id=row.company_id,
            activity_type="lifecycle_change",
            subject=subject,
            body=body,
            source_type="system",
            source_id=str(ctx.user_id) if ctx.user_id else None,
            metadata=meta,
        )
    if changed_fields:
        await publish_crm_event(
            db,
            tenant_id=ctx.tenant_id,
            event_type="contact.updated",
            aggregate_type="contact",
            aggregate_id=row.id,
            payload={
                "contact_id": str(row.id),
                "email": row.email,
                "lifecycle_status": row.lifecycle_status,
                "owner_user_id": str(row.owner_user_id) if row.owner_user_id else None,
                "company_id": str(row.company_id) if row.company_id else None,
                "changed_fields": changed_fields,
            },
        )
    if owner_changed:
        await publish_crm_event(
            db,
            tenant_id=ctx.tenant_id,
            event_type="contact.owner_changed",
            aggregate_type="contact",
            aggregate_id=row.id,
            payload={
                "contact_id": str(row.id),
                "owner_user_id": str(row.owner_user_id) if row.owner_user_id else None,
                "previous_owner_user_id": str(prev_owner) if prev_owner else None,
                "changed_fields": ["owner_user_id"],
            },
        )
    await db.commit()
    await db.refresh(row)
    if changed_fields:
        background_tasks.add_task(drain_tenant_jobs, ctx.tenant_id, settings.database_url)
    return await _detail(db, ctx.tenant_id, row)


async def sync_primary_company_link(
    db: AsyncSession, tenant_id: str, contact_id: UUID, company_id: UUID | None
) -> None:
    """Keep contact_companies.is_primary aligned with contacts.company_id."""
    links = (
        await db.scalars(
            select(ContactCompany).where(
                ContactCompany.tenant_id == tenant_id,
                ContactCompany.contact_id == contact_id,
            )
        )
    ).all()
    found = False
    for link in links:
        link.is_primary = company_id is not None and link.company_id == company_id
        found = found or link.is_primary
    if company_id is not None and not found:
        db.add(
            ContactCompany(
                tenant_id=tenant_id,
                contact_id=contact_id,
                company_id=company_id,
                is_primary=True,
            )
        )
    await db.flush()


@router.post("/{contact_id}/enrich")
async def enrich_contact(
    contact_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    """Fill sparse company/notes/lifecycle hints from public email domain."""
    await require_permission(ctx, db, "contacts.write")
    row = await db.get(Contact, contact_id)
    if row is None or row.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Contact not found")

    settings_row = await db.get(TenantCrmSettings, ctx.tenant_id)
    if settings_row is None or not settings_row.contact_enrichment_enabled:
        raise HTTPException(
            status_code=400,
            detail="Contact enrichment is disabled. Turn it on in Integrations.",
        )

    enriched: list[str] = []
    email = (row.email or "").strip().lower()
    if email and "@" in email:
        domain = email.split("@", 1)[1]
        free = {
            "gmail.com",
            "yahoo.com",
            "outlook.com",
            "hotmail.com",
            "icloud.com",
            "proton.me",
            "protonmail.com",
            "aol.com",
            "mail.com",
        }
        if domain and domain not in free:
            company_guess = domain.split(".")[0].replace("-", " ").title()
            if not row.company:
                row.company = company_guess
                enriched.append("company")
            if not row.notes:
                row.notes = (
                    f"Auto-enriched from email domain {domain}. "
                    f"Likely organization: {company_guess}."
                )
                enriched.append("notes")
            if (row.lifecycle_status or "").lower() in {"", "subscriber", "lead"}:
                # Soft upgrade hint for work emails
                if row.lifecycle_status != "marketing_qualified_lead":
                    row.lifecycle_status = "marketing_qualified_lead"
                    enriched.append("lifecycle_status")

    if row.phone_e164 and not row.full_name:
        # Keep name empty; note that phone-only contacts need manual naming
        if not row.notes:
            row.notes = "Phone-only contact — add a name when available."
            enriched.append("notes")

    if not enriched:
        return {"contact": _item(row), "enriched": []}

    row.updated_at = datetime.now(timezone.utc)
    meta = dict(row.metadata_json or {})
    meta["enriched_at"] = datetime.now(timezone.utc).isoformat()
    meta["enriched_fields"] = enriched
    row.metadata_json = meta
    await db.commit()
    await db.refresh(row)
    return {"contact": _item(row), "enriched": enriched}


@router.post("/{contact_id}/restore")
async def restore_contact(
    contact_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "contacts.write")
    row = await get_tenant_contact(db, ctx.tenant_id, contact_id)
    row.soft_deleted_at = None
    row.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(row)
    return _item(row)


@router.delete("/{contact_id}")
async def delete_contact(
    contact_id: UUID,
    hard: bool = Query(default=False),
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "contacts.write")
    row = await get_tenant_contact(db, ctx.tenant_id, contact_id)
    if hard:
        await db.delete(row)
    else:
        row.soft_deleted_at = datetime.now(timezone.utc)
        row.updated_at = datetime.now(timezone.utc)
    await db.commit()
    return {"ok": True}
