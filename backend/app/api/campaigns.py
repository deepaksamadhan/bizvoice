"""Campaign Engine APIs (M14)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import AuthContext, get_auth_context
from app.auth.rbac import require_permission
from app.campaigns.service import (
    add_recipients,
    default_stats,
    refresh_stats,
    run_campaign,
    set_campaign_status,
)
from app.config import Settings, get_settings
from app.db.models.campaign import Campaign, CampaignRecipient
from app.deps import get_db

router = APIRouter(prefix="/v1/campaigns", tags=["campaigns"])


class CampaignCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    channel: str = Field(default="whatsapp", max_length=32)
    status: str = Field(default="draft", max_length=32)
    message_template: str | None = None
    template_name: str | None = Field(default=None, max_length=255)
    language_code: str | None = Field(default=None, max_length=16)
    scheduled_at: datetime | None = None
    goal: str | None = None
    notes: str | None = None
    start_at: datetime | None = None
    end_at: datetime | None = None
    create_path: str | None = None
    folder_id: UUID | None = None
    canvas_json: dict | None = None


class CampaignUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=255)
    channel: str | None = Field(default=None, max_length=32)
    status: str | None = Field(default=None, max_length=32)
    message_template: str | None = None
    template_name: str | None = Field(default=None, max_length=255)
    language_code: str | None = Field(default=None, max_length=16)
    scheduled_at: datetime | None = None
    goal: str | None = None
    notes: str | None = None
    start_at: datetime | None = None
    end_at: datetime | None = None
    folder_id: UUID | None = None
    canvas_json: dict | None = None
    audience_json: dict | None = None
    messaging_json: dict | None = None
    color: str | None = None


class RecipientsAdd(BaseModel):
    phones: list[str] = Field(default_factory=list)
    contact_ids: list[UUID] = Field(default_factory=list)


class CampaignRunRequest(BaseModel):
    dry_run: bool = False
    limit: int = Field(default=500, ge=1, le=2000)


def _item(c: Campaign) -> dict:
    return {
        "id": str(c.id),
        "name": c.name,
        "channel": c.channel,
        "status": c.status,
        "message_template": c.message_template,
        "template_name": c.template_name,
        "language_code": c.language_code,
        "scheduled_at": c.scheduled_at.isoformat() if c.scheduled_at else None,
        "stats": c.stats or default_stats(),
        "started_at": c.started_at.isoformat() if c.started_at else None,
        "completed_at": c.completed_at.isoformat() if c.completed_at else None,
        "goal": getattr(c, "goal", None),
        "audience_json": getattr(c, "audience_json", None),
        "messaging_json": getattr(c, "messaging_json", None),
        "budget": float(c.budget) if getattr(c, "budget", None) is not None else None,
        "spend": float(c.spend) if getattr(c, "spend", None) is not None else None,
        "start_at": c.start_at.isoformat() if getattr(c, "start_at", None) else None,
        "end_at": c.end_at.isoformat() if getattr(c, "end_at", None) else None,
        "owner_id": str(c.owner_id) if getattr(c, "owner_id", None) else None,
        "folder_id": str(c.folder_id) if getattr(c, "folder_id", None) else None,
        "canvas_json": getattr(c, "canvas_json", None),
        "brief_files": getattr(c, "brief_files", None),
        "notes": getattr(c, "notes", None),
        "color": getattr(c, "color", None),
        "create_path": getattr(c, "create_path", None),
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "updated_at": c.updated_at.isoformat() if c.updated_at else None,
    }


def _recipient_item(r: CampaignRecipient) -> dict:
    return {
        "id": str(r.id),
        "campaign_id": str(r.campaign_id),
        "contact_id": str(r.contact_id) if r.contact_id else None,
        "phone_e164": r.phone_e164,
        "status": r.status,
        "error": r.error,
        "provider_message_id": r.provider_message_id,
        "sent_at": r.sent_at.isoformat() if r.sent_at else None,
        "created_at": r.created_at.isoformat() if r.created_at else None,
    }


async def _get_campaign(
    db: AsyncSession, campaign_id: UUID, tenant_id: str
) -> Campaign:
    row = await db.get(Campaign, campaign_id)
    if row is None or row.tenant_id != tenant_id:
        raise HTTPException(status_code=404, detail="Campaign not found")
    return row


@router.get("")
async def list_campaigns(
    ctx: AuthContext = Depends(get_auth_context),
    status: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "campaigns.read")
    stmt = select(Campaign).where(Campaign.tenant_id == ctx.tenant_id)
    if status:
        stmt = stmt.where(Campaign.status == status.strip().lower())
    rows = (
        await db.scalars(stmt.order_by(Campaign.created_at.desc()).limit(limit))
    ).all()
    return {"items": [_item(c) for c in rows]}


@router.post("")
async def create_campaign(
    payload: CampaignCreate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "campaigns.write")
    channel = (payload.channel or "whatsapp").strip().lower()
    if channel not in {"whatsapp", "email"}:
        raise HTTPException(
            status_code=400,
            detail="Supported channels: whatsapp, email",
        )
    row = Campaign(
        tenant_id=ctx.tenant_id,
        name=payload.name.strip(),
        channel=channel,
        status=payload.status or "draft",
        message_template=payload.message_template,
        template_name=payload.template_name,
        language_code=payload.language_code,
        scheduled_at=payload.scheduled_at,
        goal=payload.goal,
        notes=payload.notes,
        start_at=payload.start_at,
        end_at=payload.end_at,
        create_path=payload.create_path or "scratch",
        folder_id=payload.folder_id,
        canvas_json=payload.canvas_json or {"nodes": [], "edges": []},
        stats=default_stats(),
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return _item(row)


@router.get("/{campaign_id}")
async def get_campaign(
    campaign_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "campaigns.read")
    return _item(await _get_campaign(db, campaign_id, ctx.tenant_id))


@router.patch("/{campaign_id}")
async def update_campaign(
    campaign_id: UUID,
    payload: CampaignUpdate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "campaigns.write")
    row = await _get_campaign(db, campaign_id, ctx.tenant_id)
    data = payload.model_dump(exclude_unset=True)
    if "status" in data and data["status"]:
        await set_campaign_status(db, campaign=row, status=str(data.pop("status")))
    if "channel" in data and data["channel"]:
        channel = str(data["channel"]).strip().lower()
        if channel not in {"whatsapp", "email"}:
            raise HTTPException(
                status_code=400,
                detail="Supported channels: whatsapp, email",
            )
        data["channel"] = channel
    for key, value in data.items():
        setattr(row, key, value)
    await db.commit()
    await db.refresh(row)
    return _item(row)


@router.delete("/{campaign_id}")
async def delete_campaign(
    campaign_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "campaigns.write")
    row = await _get_campaign(db, campaign_id, ctx.tenant_id)
    await db.delete(row)
    await db.commit()
    return {"ok": True}


@router.get("/{campaign_id}/recipients")
async def list_recipients(
    campaign_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    status: str | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=2000),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "campaigns.read")
    await _get_campaign(db, campaign_id, ctx.tenant_id)
    stmt = select(CampaignRecipient).where(
        CampaignRecipient.tenant_id == ctx.tenant_id,
        CampaignRecipient.campaign_id == campaign_id,
    )
    if status:
        stmt = stmt.where(CampaignRecipient.status == status.strip().lower())
    rows = (
        await db.scalars(stmt.order_by(CampaignRecipient.created_at.asc()).limit(limit))
    ).all()
    return {"items": [_recipient_item(r) for r in rows]}


@router.post("/{campaign_id}/recipients")
async def add_campaign_recipients(
    campaign_id: UUID,
    payload: RecipientsAdd,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "campaigns.write")
    if not payload.phones and not payload.contact_ids:
        raise HTTPException(status_code=400, detail="phones or contact_ids required")
    campaign = await _get_campaign(db, campaign_id, ctx.tenant_id)
    created = await add_recipients(
        db,
        campaign=campaign,
        phones=payload.phones,
        contact_ids=payload.contact_ids,
    )
    await db.commit()
    for row in created:
        await db.refresh(row)
    await db.refresh(campaign)
    return {
        "added": len(created),
        "items": [_recipient_item(r) for r in created],
        "campaign": _item(campaign),
    }


@router.post("/{campaign_id}/run")
async def run_campaign_endpoint(
    campaign_id: UUID,
    payload: CampaignRunRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    await require_permission(ctx, db, "campaigns.write")
    if not payload.dry_run:
        await require_permission(ctx, db, "whatsapp.send")
    campaign = await _get_campaign(db, campaign_id, ctx.tenant_id)
    result = await run_campaign(
        db,
        settings=settings,
        campaign=campaign,
        dry_run=payload.dry_run,
        limit=payload.limit,
    )
    await db.commit()
    await db.refresh(campaign)
    return {"ok": True, "campaign": _item(campaign), **result}


@router.post("/{campaign_id}/pause")
async def pause_campaign(
    campaign_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "campaigns.write")
    campaign = await _get_campaign(db, campaign_id, ctx.tenant_id)
    if campaign.status != "running":
        raise HTTPException(status_code=400, detail="Only running campaigns can pause")
    await set_campaign_status(db, campaign=campaign, status="paused")
    await db.commit()
    await db.refresh(campaign)
    return _item(campaign)


@router.post("/{campaign_id}/cancel")
async def cancel_campaign(
    campaign_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "campaigns.write")
    campaign = await _get_campaign(db, campaign_id, ctx.tenant_id)
    await set_campaign_status(db, campaign=campaign, status="cancelled")
    await db.commit()
    await db.refresh(campaign)
    return _item(campaign)


@router.post("/{campaign_id}/refresh-stats")
async def refresh_campaign_stats(
    campaign_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "campaigns.read")
    campaign = await _get_campaign(db, campaign_id, ctx.tenant_id)
    await refresh_stats(db, campaign)
    await db.commit()
    await db.refresh(campaign)
    return _item(campaign)
