"""Leads APIs (M10)."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import AuthContext, get_auth_context
from app.auth.rbac import require_permission
from app.config import Settings, get_settings
from app.crm.events import publish_crm_event
from app.crm.service import contact_timeline, normalize_phone, phones_match
from app.db.models.company import Company
from app.db.models.contact import Contact
from app.db.models.lead import Lead
from app.db.models.voice_call import VoiceCall
from app.db.models.voice_message import VoiceMessage
from app.deps import get_db
from app.integrations.vobiz_recordings import (
    attach_recording_to_call,
    list_recent_recordings,
)
from app.workflows.jobs import drain_tenant_jobs

router = APIRouter(prefix="/v1/leads", tags=["leads"])

LEAD_STATUSES = frozenset({"new", "qualified", "disqualified", "converted"})


class LeadCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    contact_id: UUID | None = None
    company_id: UUID | None = None
    status: str = Field(default="new", max_length=32)
    source: str | None = Field(default=None, max_length=64)
    metadata: dict | None = None


class LeadUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=255)
    contact_id: UUID | None = None
    company_id: UUID | None = None
    clear_contact_id: bool = False
    clear_company_id: bool = False
    status: str | None = Field(default=None, max_length=32)
    source: str | None = Field(default=None, max_length=64)
    metadata: dict | None = None


def _item(row: Lead) -> dict:
    return {
        "id": str(row.id),
        "title": row.title,
        "contact_id": str(row.contact_id) if row.contact_id else None,
        "company_id": str(row.company_id) if row.company_id else None,
        "status": row.status,
        "source": row.source,
        "owner_user_id": str(row.owner_user_id) if row.owner_user_id else None,
        "metadata": row.metadata_json,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


async def _validate_refs(
    db: AsyncSession,
    tenant_id: str,
    *,
    contact_id: UUID | None,
    company_id: UUID | None,
) -> None:
    if contact_id is not None:
        c = await db.get(Contact, contact_id)
        if c is None or c.tenant_id != tenant_id:
            raise HTTPException(status_code=400, detail="Invalid contact_id")
    if company_id is not None:
        co = await db.get(Company, company_id)
        if co is None or co.tenant_id != tenant_id:
            raise HTTPException(status_code=400, detail="Invalid company_id")


@router.get("")
async def list_leads(
    ctx: AuthContext = Depends(get_auth_context),
    status: str | None = Query(default=None),
    q: str | None = Query(default=None),
    contact_id: UUID | None = Query(default=None),
    company_id: UUID | None = Query(default=None),
    owner_user_id: UUID | None = Query(default=None),
    unassigned: bool = Query(default=False),
    limit: int = Query(default=100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "leads.read")
    stmt = select(Lead).where(Lead.tenant_id == ctx.tenant_id)
    if status:
        stmt = stmt.where(Lead.status == status.strip().lower())
    if contact_id:
        stmt = stmt.where(Lead.contact_id == contact_id)
    if company_id:
        stmt = stmt.where(Lead.company_id == company_id)
    if owner_user_id is not None:
        stmt = stmt.where(Lead.owner_user_id == owner_user_id)
    if unassigned:
        stmt = stmt.where(Lead.owner_user_id.is_(None))
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Lead.title.ilike(like), Lead.source.ilike(like)))
    rows = (
        await db.scalars(stmt.order_by(Lead.updated_at.desc()).limit(limit))
    ).all()
    return {"items": [_item(r) for r in rows]}


@router.post("")
async def create_lead(
    payload: LeadCreate,
    background_tasks: BackgroundTasks,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    await require_permission(ctx, db, "leads.write")
    status = (payload.status or "new").strip().lower()
    if status not in LEAD_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid lead status")
    await _validate_refs(
        db, ctx.tenant_id, contact_id=payload.contact_id, company_id=payload.company_id
    )
    row = Lead(
        tenant_id=ctx.tenant_id,
        title=payload.title.strip(),
        contact_id=payload.contact_id,
        company_id=payload.company_id,
        status=status,
        source=payload.source,
        owner_user_id=ctx.user_id if getattr(ctx, "user_id", None) else None,
        metadata_json=payload.metadata,
    )
    db.add(row)
    await db.flush()
    await publish_crm_event(
        db,
        tenant_id=ctx.tenant_id,
        event_type="lead.created",
        aggregate_type="lead",
        aggregate_id=row.id,
        payload={
            "lead_id": str(row.id),
            "title": row.title,
            "status": row.status,
            "contact_id": str(row.contact_id) if row.contact_id else None,
            "company_id": str(row.company_id) if row.company_id else None,
            "owner_user_id": str(row.owner_user_id) if row.owner_user_id else None,
        },
    )
    await db.commit()
    await db.refresh(row)
    background_tasks.add_task(drain_tenant_jobs, ctx.tenant_id, settings.database_url)
    return _item(row)


@router.get("/{lead_id}")
async def get_lead(
    lead_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    await require_permission(ctx, db, "leads.read")
    row = await db.get(Lead, lead_id)
    if row is None or row.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Lead not found")

    meta = row.metadata_json or {}
    contact_payload = None
    if row.contact_id:
        contact = await db.get(Contact, row.contact_id)
        if contact is not None and contact.tenant_id == ctx.tenant_id:
            contact_payload = {
                "id": str(contact.id),
                "full_name": contact.full_name,
                "phone_e164": contact.phone_e164,
                "email": contact.email,
                "company": contact.company,
                "lifecycle_status": contact.lifecycle_status,
                "metadata": contact.metadata_json,
            }

    company_payload = None
    if row.company_id:
        company = await db.get(Company, row.company_id)
        if company is not None and company.tenant_id == ctx.tenant_id:
            company_payload = {"id": str(company.id), "name": company.name}

    # Calls linked via metadata.lead_id, or same contact phone match.
    call_rows = (
        await db.scalars(
            select(VoiceCall)
            .where(VoiceCall.tenant_id == ctx.tenant_id)
            .order_by(VoiceCall.started_at.desc())
            .limit(100)
        )
    ).all()
    linked_calls: list[VoiceCall] = []
    lead_id_str = str(row.id)
    contact_phone = (contact_payload or {}).get("phone_e164")
    meta_mobile = meta.get("mobile")
    phone_candidates = [
        p
        for p in (
            normalize_phone(contact_phone),
            normalize_phone(meta_mobile if isinstance(meta_mobile, str) else None),
        )
        if p
    ]
    for call in call_rows:
        cmeta = call.metadata_json or {}
        if str(cmeta.get("lead_id") or "") == lead_id_str:
            linked_calls.append(call)
            continue
        if phone_candidates and any(
            phones_match(p, call.from_e164) or phones_match(p, call.to_e164)
            for p in phone_candidates
        ):
            linked_calls.append(call)
    linked_calls = linked_calls[:20]

    recordings = await list_recent_recordings(settings, limit=50)
    dirty = False
    calls_out: list[dict] = []
    for call in linked_calls:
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
        from app.voice.costing import build_call_cost

        calls_out.append(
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
                "cost": build_call_cost(
                    settings,
                    metadata=cmeta,
                    duration_sec=call.duration_sec,
                    inbound_api=str(cmeta.get("openai_api") or "realtime"),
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

    timeline: list[dict] = []
    if row.contact_id:
        timeline = await contact_timeline(
            db, tenant_id=ctx.tenant_id, contact_id=row.contact_id, limit=50
        )

    return {
        **_item(row),
        "details": {
            "full_name": meta.get("full_name"),
            "mobile": meta.get("mobile"),
            "email": meta.get("email"),
            "scheme_details": meta.get("scheme_details"),
            "sector": meta.get("sector"),
            "industry": meta.get("industry"),
            "age": meta.get("age"),
            "city": meta.get("city"),
            "state": meta.get("state"),
            "country": meta.get("country"),
            "pincode": meta.get("pincode"),
            "notes": meta.get("notes"),
            "direction": meta.get("direction"),
        },
        "contact": contact_payload,
        "company": company_payload,
        "calls": calls_out,
        "timeline": timeline,
    }


@router.patch("/{lead_id}")
async def update_lead(
    lead_id: UUID,
    payload: LeadUpdate,
    background_tasks: BackgroundTasks,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    await require_permission(ctx, db, "leads.write")
    row = await db.get(Lead, lead_id)
    if row is None or row.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Lead not found")
    data = payload.model_dump(exclude_unset=True)
    clear_contact = data.pop("clear_contact_id", False)
    clear_company = data.pop("clear_company_id", False)
    if "metadata" in data:
        row.metadata_json = data.pop("metadata")
    prev_status = row.status
    if "status" in data and data["status"]:
        status = str(data["status"]).strip().lower()
        if status not in LEAD_STATUSES:
            raise HTTPException(status_code=400, detail="Invalid lead status")
        data["status"] = status
    if "title" in data and data["title"]:
        data["title"] = str(data["title"]).strip()
    contact_id = data.get("contact_id", row.contact_id)
    company_id = data.get("company_id", row.company_id)
    if clear_contact:
        contact_id = None
        data["contact_id"] = None
    if clear_company:
        company_id = None
        data["company_id"] = None
    await _validate_refs(
        db, ctx.tenant_id, contact_id=contact_id, company_id=company_id
    )
    for key, value in data.items():
        setattr(row, key, value)
    row.updated_at = datetime.now(timezone.utc)
    status_changed = prev_status != row.status
    if status_changed:
        await publish_crm_event(
            db,
            tenant_id=ctx.tenant_id,
            event_type="lead.status_changed",
            aggregate_type="lead",
            aggregate_id=row.id,
            payload={
                "lead_id": str(row.id),
                "status": row.status,
                "previous_status": prev_status,
                "contact_id": str(row.contact_id) if row.contact_id else None,
                "company_id": str(row.company_id) if row.company_id else None,
                "changed_fields": ["status"],
            },
        )
    await db.commit()
    await db.refresh(row)
    if status_changed:
        background_tasks.add_task(drain_tenant_jobs, ctx.tenant_id, settings.database_url)
    return _item(row)


@router.delete("/{lead_id}")
async def delete_lead(
    lead_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "leads.write")
    row = await db.get(Lead, lead_id)
    if row is None or row.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Lead not found")
    await db.delete(row)
    await db.commit()
    return {"ok": True}
