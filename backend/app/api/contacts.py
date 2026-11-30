"""Contacts CRM entity APIs (M9 foundation)."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import AuthContext, get_auth_context
from app.auth.rbac import require_permission
from app.config import Settings, get_settings
from app.crm.service import (
    append_activity,
    contact_timeline_page,
    last_contacted_at,
    linked_voice_calls,
    normalize_phone,
)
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


class ContactCreate(BaseModel):
    full_name: str | None = Field(default=None, max_length=255)
    phone_e164: str | None = Field(default=None, max_length=32)
    email: str | None = Field(default=None, max_length=320)
    company: str | None = Field(default=None, max_length=255)
    company_id: UUID | None = None
    lifecycle_status: str | None = Field(default="lead", max_length=32)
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
        "city": c.city,
        "owner_user_id": str(c.owner_user_id) if c.owner_user_id else None,
        "source": c.source,
        "notes": c.notes,
        "metadata": c.metadata_json,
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
    created_after: datetime | None = Query(default=None),
    sort: str | None = Query(default="updated"),
    limit: int = Query(default=100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "contacts.read")
    stmt = select(Contact).where(Contact.tenant_id == ctx.tenant_id)
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Contact.full_name.ilike(like),
                Contact.phone_e164.ilike(like),
                Contact.email.ilike(like),
                Contact.company.ilike(like),
            )
        )
    if lifecycle_status and lifecycle_status.strip():
        stmt = stmt.where(
            Contact.lifecycle_status == lifecycle_status.strip().lower()
        )
    if created_after is not None:
        stmt = stmt.where(Contact.created_at >= created_after)
    sort_key = (sort or "updated").strip().lower()
    if sort_key == "name":
        order = Contact.full_name.asc().nulls_last()
    elif sort_key == "created":
        order = Contact.created_at.desc()
    else:
        order = Contact.updated_at.desc()
    rows = (await db.scalars(stmt.order_by(order).limit(limit))).all()
    return {"items": [_item(c) for c in rows]}


@router.post("")
async def create_contact(
    payload: ContactCreate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "contacts.write")
    phone = normalize_phone(payload.phone_e164)
    await _ensure_company(db, ctx.tenant_id, payload.company_id)
    if phone:
        existing = await db.scalar(
            select(Contact).where(
                Contact.tenant_id == ctx.tenant_id,
                Contact.phone_e164 == phone,
            )
        )
        if existing is not None:
            raise HTTPException(
                status_code=409, detail="Contact with this phone already exists"
            )
    row = Contact(
        tenant_id=ctx.tenant_id,
        full_name=payload.full_name,
        phone_e164=phone,
        email=(payload.email or "").strip().lower() or None,
        company=payload.company,
        company_id=payload.company_id,
        lifecycle_status=(payload.lifecycle_status or "lead").strip(),
        source=payload.source,
        notes=payload.notes,
        metadata_json=payload.metadata,
    )
    db.add(row)
    await db.flush()
    if payload.company_id:
        await sync_primary_company_link(db, ctx.tenant_id, row.id, payload.company_id)
    await db.commit()
    await db.refresh(row)
    return _item(row)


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
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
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
    if "lifecycle_status" in data and data["lifecycle_status"] != row.lifecycle_status:
        events.append(
            (
                f"Lifecycle stage changed to {_label(data['lifecycle_status'])}",
                f"From {_label(row.lifecycle_status)}",
                {"field": "lifecycle_status", "from": row.lifecycle_status, "to": data["lifecycle_status"]},
            )
        )
    if "lead_status" in data and data["lead_status"] != row.lead_status:
        events.append(
            (
                f"Lead status changed to {_label(data['lead_status'])}",
                f"From {_label(row.lead_status)}",
                {"field": "lead_status", "from": row.lead_status, "to": data["lead_status"]},
            )
        )
    if "owner_user_id" in data and data["owner_user_id"] != row.owner_user_id:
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
    await db.commit()
    await db.refresh(row)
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


@router.delete("/{contact_id}")
async def delete_contact(
    contact_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "contacts.write")
    row = await db.get(Contact, contact_id)
    if row is None or row.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Contact not found")
    await db.delete(row)
    await db.commit()
    return {"ok": True}
