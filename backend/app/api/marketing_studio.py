"""Marketing Studio APIs — overview, folders, assets, canvas, analyze, approvals, AI generate."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import AuthContext, get_auth_context
from app.auth.rbac import require_permission
from app.campaigns.service import default_stats
from app.db.models.campaign import (
    Campaign,
    CampaignApproval,
    CampaignAsset,
    CampaignEvent,
    CampaignFolder,
    CampaignInsight,
)
from app.db.models.deal import Deal
from app.deps import get_db

router = APIRouter(prefix="/v1/marketing", tags=["marketing-studio"])


def _dec(v: Decimal | None) -> float | None:
    return float(v) if v is not None else None


def _campaign_item(c: Campaign) -> dict:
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
        "goal": c.goal,
        "audience_json": c.audience_json,
        "messaging_json": c.messaging_json,
        "budget": _dec(c.budget),
        "spend": _dec(c.spend),
        "start_at": c.start_at.isoformat() if c.start_at else None,
        "end_at": c.end_at.isoformat() if c.end_at else None,
        "owner_id": str(c.owner_id) if c.owner_id else None,
        "folder_id": str(c.folder_id) if c.folder_id else None,
        "canvas_json": c.canvas_json,
        "brief_files": c.brief_files,
        "notes": c.notes,
        "color": c.color,
        "create_path": c.create_path,
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "updated_at": c.updated_at.isoformat() if c.updated_at else None,
    }


def _folder_item(f: CampaignFolder) -> dict:
    return {
        "id": str(f.id),
        "name": f.name,
        "parent_id": str(f.parent_id) if f.parent_id else None,
        "created_at": f.created_at.isoformat() if f.created_at else None,
        "updated_at": f.updated_at.isoformat() if f.updated_at else None,
    }


def _asset_item(a: CampaignAsset) -> dict:
    return {
        "id": str(a.id),
        "campaign_id": str(a.campaign_id) if a.campaign_id else None,
        "name": a.name,
        "asset_type": a.asset_type,
        "status": a.status,
        "due_at": a.due_at.isoformat() if a.due_at else None,
        "publish_at": a.publish_at.isoformat() if a.publish_at else None,
        "owner_id": str(a.owner_id) if a.owner_id else None,
        "external_ref": a.external_ref,
        "content_json": a.content_json,
        "board_stage": a.board_stage,
        "created_at": a.created_at.isoformat() if a.created_at else None,
        "updated_at": a.updated_at.isoformat() if a.updated_at else None,
    }


def _insight_item(i: CampaignInsight) -> dict:
    return {
        "id": str(i.id),
        "campaign_id": str(i.campaign_id) if i.campaign_id else None,
        "severity": i.severity,
        "title": i.title,
        "body": i.body,
        "recommendation": i.recommendation,
        "status": i.status,
        "meta_json": i.meta_json,
        "created_at": i.created_at.isoformat() if i.created_at else None,
    }


def _approval_item(a: CampaignApproval) -> dict:
    return {
        "id": str(a.id),
        "campaign_id": str(a.campaign_id) if a.campaign_id else None,
        "asset_id": str(a.asset_id) if a.asset_id else None,
        "status": a.status,
        "requested_by": str(a.requested_by) if a.requested_by else None,
        "assigned_to": str(a.assigned_to) if a.assigned_to else None,
        "notes": a.notes,
        "created_at": a.created_at.isoformat() if a.created_at else None,
        "updated_at": a.updated_at.isoformat() if a.updated_at else None,
    }


async def _get_campaign(db: AsyncSession, campaign_id: UUID, tenant_id: str) -> Campaign:
    row = await db.get(Campaign, campaign_id)
    if row is None or row.tenant_id != tenant_id:
        raise HTTPException(status_code=404, detail="Campaign not found")
    return row


# ---- Overview ----


@router.get("/studio/overview")
@router.post("/studio/overview")
async def studio_overview(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "campaigns.read")
    campaigns = (
        await db.scalars(
            select(Campaign)
            .where(Campaign.tenant_id == ctx.tenant_id)
            .order_by(Campaign.updated_at.desc())
            .limit(50)
        )
    ).all()
    insights = (
        await db.scalars(
            select(CampaignInsight)
            .where(
                CampaignInsight.tenant_id == ctx.tenant_id,
                CampaignInsight.status == "open",
            )
            .order_by(CampaignInsight.created_at.desc())
            .limit(20)
        )
    ).all()
    live = sum(
        1
        for c in campaigns
        if (c.status or "").lower() in {"running", "active", "live"}
    )
    draft = sum(
        1 for c in campaigns if (c.status or "").lower() in {"draft", "planned", "paused"}
    )
    return {
        "stats": {"total": len(campaigns), "live": live, "draft": draft},
        "insights": [_insight_item(i) for i in insights],
        "campaigns": [_campaign_item(c) for c in campaigns[:10]],
        "pipeline": {
            "contacts_influenced": 0,
            "attributed_revenue": 0,
            "message": "Publish campaign assets to start seeing data.",
        },
    }


# ---- Folders ----


class FolderCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    parent_id: UUID | None = None


class FolderUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    parent_id: UUID | None = None


@router.get("/folders")
async def list_folders(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "campaigns.read")
    rows = (
        await db.scalars(
            select(CampaignFolder)
            .where(CampaignFolder.tenant_id == ctx.tenant_id)
            .order_by(CampaignFolder.name.asc())
        )
    ).all()
    return {"items": [_folder_item(f) for f in rows]}


@router.post("/folders")
async def create_folder(
    payload: FolderCreate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "campaigns.write")
    row = CampaignFolder(
        tenant_id=ctx.tenant_id,
        name=payload.name.strip(),
        parent_id=payload.parent_id,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return _folder_item(row)


@router.patch("/folders/{folder_id}")
async def update_folder(
    folder_id: UUID,
    payload: FolderUpdate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "campaigns.write")
    row = await db.get(CampaignFolder, folder_id)
    if row is None or row.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Folder not found")
    data = payload.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(row, k, v.strip() if isinstance(v, str) else v)
    await db.commit()
    await db.refresh(row)
    return _folder_item(row)


@router.delete("/folders/{folder_id}")
async def delete_folder(
    folder_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "campaigns.write")
    row = await db.get(CampaignFolder, folder_id)
    if row is None or row.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Folder not found")
    linked = (
        await db.scalars(
            select(Campaign).where(
                Campaign.tenant_id == ctx.tenant_id,
                Campaign.folder_id == folder_id,
            )
        )
    ).all()
    for c in linked:
        c.folder_id = None
    await db.delete(row)
    await db.commit()
    return {"ok": True}


# ---- Assets ----


class AssetCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    asset_type: str = Field(..., min_length=1, max_length=64)
    campaign_id: UUID | None = None
    status: str = "draft"
    due_at: datetime | None = None
    publish_at: datetime | None = None
    content_json: dict | None = None
    board_stage: str | None = "idea"


class AssetUpdate(BaseModel):
    name: str | None = None
    status: str | None = None
    campaign_id: UUID | None = None
    due_at: datetime | None = None
    publish_at: datetime | None = None
    content_json: dict | None = None
    board_stage: str | None = None


@router.get("/assets")
async def list_assets(
    ctx: AuthContext = Depends(get_auth_context),
    campaign_id: UUID | None = None,
    asset_type: str | None = None,
    status: str | None = None,
    limit: int = Query(default=200, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "campaigns.read")
    stmt = select(CampaignAsset).where(CampaignAsset.tenant_id == ctx.tenant_id)
    if campaign_id:
        stmt = stmt.where(CampaignAsset.campaign_id == campaign_id)
    if asset_type:
        stmt = stmt.where(CampaignAsset.asset_type == asset_type)
    if status:
        stmt = stmt.where(CampaignAsset.status == status)
    rows = (
        await db.scalars(stmt.order_by(CampaignAsset.updated_at.desc()).limit(limit))
    ).all()
    return {"items": [_asset_item(a) for a in rows]}


@router.post("/assets")
async def create_asset(
    payload: AssetCreate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "campaigns.write")
    if payload.campaign_id:
        await _get_campaign(db, payload.campaign_id, ctx.tenant_id)
    row = CampaignAsset(
        tenant_id=ctx.tenant_id,
        campaign_id=payload.campaign_id,
        name=payload.name.strip(),
        asset_type=payload.asset_type.strip().lower(),
        status=payload.status or "draft",
        due_at=payload.due_at,
        publish_at=payload.publish_at,
        content_json=payload.content_json,
        board_stage=payload.board_stage or "idea",
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return _asset_item(row)


@router.patch("/assets/{asset_id}")
async def update_asset(
    asset_id: UUID,
    payload: AssetUpdate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "campaigns.write")
    row = await db.get(CampaignAsset, asset_id)
    if row is None or row.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Asset not found")
    data = payload.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(row, k, v)
    await db.commit()
    await db.refresh(row)
    return _asset_item(row)


@router.delete("/assets/{asset_id}")
async def delete_asset(
    asset_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "campaigns.write")
    row = await db.get(CampaignAsset, asset_id)
    if row is None or row.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Asset not found")
    await db.delete(row)
    await db.commit()
    return {"ok": True}


# ---- Canvas / brief on campaign ----


class CanvasUpdate(BaseModel):
    canvas_json: dict


class BriefUpdate(BaseModel):
    goal: str | None = None
    audience_json: dict | None = None
    messaging_json: dict | None = None
    start_at: datetime | None = None
    end_at: datetime | None = None
    notes: str | None = None
    brief_files: list | None = None
    budget: float | None = None
    color: str | None = None
    folder_id: UUID | None = None
    owner_id: UUID | None = None


@router.put("/campaigns/{campaign_id}/canvas")
async def update_canvas(
    campaign_id: UUID,
    payload: CanvasUpdate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "campaigns.write")
    row = await _get_campaign(db, campaign_id, ctx.tenant_id)
    row.canvas_json = payload.canvas_json
    await db.commit()
    await db.refresh(row)
    return _campaign_item(row)


@router.patch("/campaigns/{campaign_id}/brief")
async def update_brief(
    campaign_id: UUID,
    payload: BriefUpdate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "campaigns.write")
    row = await _get_campaign(db, campaign_id, ctx.tenant_id)
    data = payload.model_dump(exclude_unset=True)
    if "budget" in data and data["budget"] is not None:
        data["budget"] = Decimal(str(data["budget"]))
    for k, v in data.items():
        setattr(row, k, v)
    await db.commit()
    await db.refresh(row)
    return _campaign_item(row)


# ---- Clone / Generate ----


class CloneRequest(BaseModel):
    name: str | None = None
    clone_assets: bool = True


class GenerateRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=4000)
    name: str | None = None


@router.post("/campaigns/{campaign_id}/clone")
async def clone_campaign(
    campaign_id: UUID,
    payload: CloneRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "campaigns.write")
    src = await _get_campaign(db, campaign_id, ctx.tenant_id)
    clone = Campaign(
        tenant_id=ctx.tenant_id,
        name=(payload.name or f"{src.name} (copy)").strip(),
        channel=src.channel,
        status="draft",
        message_template=src.message_template,
        template_name=src.template_name,
        language_code=src.language_code,
        goal=src.goal,
        audience_json=src.audience_json,
        messaging_json=src.messaging_json,
        budget=src.budget,
        spend=Decimal("0"),
        start_at=src.start_at,
        end_at=src.end_at,
        owner_id=src.owner_id,
        folder_id=src.folder_id,
        canvas_json=src.canvas_json if payload.clone_assets else {"nodes": [], "edges": []},
        brief_files=src.brief_files,
        notes=src.notes,
        color=src.color,
        create_path="clone",
        stats=default_stats(),
    )
    db.add(clone)
    await db.flush()
    if payload.clone_assets:
        assets = (
            await db.scalars(
                select(CampaignAsset).where(
                    CampaignAsset.tenant_id == ctx.tenant_id,
                    CampaignAsset.campaign_id == src.id,
                )
            )
        ).all()
        for a in assets:
            db.add(
                CampaignAsset(
                    tenant_id=ctx.tenant_id,
                    campaign_id=clone.id,
                    name=a.name,
                    asset_type=a.asset_type,
                    status="draft",
                    due_at=a.due_at,
                    publish_at=None,
                    content_json=a.content_json,
                    board_stage=a.board_stage or "idea",
                )
            )
    await db.commit()
    await db.refresh(clone)
    return _campaign_item(clone)


@router.post("/campaigns/generate")
async def generate_campaign(
    payload: GenerateRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    """Scaffold AI campaign — never auto-publishes."""
    await require_permission(ctx, db, "campaigns.write")
    name = (payload.name or "AI draft campaign").strip()
    prompt = payload.prompt.strip()
    node_email = str(uuid4())
    node_wa = str(uuid4())
    node_lp = str(uuid4())
    canvas = {
        "nodes": [
            {
                "id": node_email,
                "type": "asset",
                "position": {"x": 80, "y": 120},
                "data": {
                    "asset_type": "email",
                    "label": "Marketing email",
                    "status": "draft",
                },
            },
            {
                "id": node_wa,
                "type": "asset",
                "position": {"x": 360, "y": 120},
                "data": {
                    "asset_type": "whatsapp",
                    "label": "WhatsApp message",
                    "status": "draft",
                },
            },
            {
                "id": node_lp,
                "type": "asset",
                "position": {"x": 220, "y": 280},
                "data": {
                    "asset_type": "landing_page",
                    "label": "Landing page",
                    "status": "draft",
                },
            },
        ],
        "edges": [
            {"id": str(uuid4()), "source": node_email, "target": node_lp},
            {"id": str(uuid4()), "source": node_wa, "target": node_lp},
        ],
    }
    row = Campaign(
        tenant_id=ctx.tenant_id,
        name=name,
        channel="whatsapp",
        status="draft",
        goal=prompt[:2000],
        messaging_json={"tone": "professional", "source": "ai_scaffold"},
        canvas_json=canvas,
        create_path="ai",
        notes=f"Generated from prompt (draft only):\n{prompt[:1500]}",
        stats=default_stats(),
    )
    db.add(row)
    await db.flush()
    for n in canvas["nodes"]:
        db.add(
            CampaignAsset(
                tenant_id=ctx.tenant_id,
                campaign_id=row.id,
                name=n["data"]["label"],
                asset_type=n["data"]["asset_type"],
                status="draft",
                board_stage="idea",
                content_json={"node_id": n["id"], "ai_draft": True},
            )
        )
    await db.commit()
    await db.refresh(row)
    return {
        "campaign": _campaign_item(row),
        "message": "Draft campaign created. Review assets before publishing.",
    }


# ---- Analyze ----


@router.get("/analyze")
async def analyze(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "campaigns.read")
    campaigns = (
        await db.scalars(
            select(Campaign).where(Campaign.tenant_id == ctx.tenant_id).limit(100)
        )
    ).all()
    assets = (
        await db.scalars(
            select(CampaignAsset).where(CampaignAsset.tenant_id == ctx.tenant_id).limit(200)
        )
    ).all()
    event_count = await db.scalar(
        select(func.count())
        .select_from(CampaignEvent)
        .where(CampaignEvent.tenant_id == ctx.tenant_id)
    )
    deal_count = await db.scalar(
        select(func.count()).select_from(Deal).where(Deal.tenant_id == ctx.tenant_id)
    )
    total_spend = sum(float(c.spend or 0) for c in campaigns)
    total_budget = sum(float(c.budget or 0) for c in campaigns)
    by_type: dict[str, int] = {}
    for a in assets:
        by_type[a.asset_type] = by_type.get(a.asset_type, 0) + 1
    return {
        "attribution_model": "last_touch_approx",
        "attribution_note": (
            "BizVoice uses approximate last-touch attribution from campaign_events "
            "when present; otherwise shows zeros. Not HubSpot multi-touch models."
        ),
        "topline": {
            "contacts_influenced": int(event_count or 0),
            "attributed_revenue": 0,
            "total_spend": total_spend,
            "budget": total_budget,
            "roi": None,
            "deals_influenced": int(deal_count or 0),
        },
        "campaigns": [_campaign_item(c) for c in campaigns],
        "asset_performance": [
            {"asset_type": k, "count": v, "opens": 0, "clicks": 0}
            for k, v in sorted(by_type.items())
        ],
        "sections": [
            "topline_metrics",
            "generate_convert",
            "build_awareness",
            "influence_deals",
            "return_on_spend",
            "asset_performance",
        ],
    }


# ---- Approvals ----


@router.get("/approvals")
async def list_approvals(
    ctx: AuthContext = Depends(get_auth_context),
    status: str | None = None,
    scope: str | None = Query(
        default=None, description="all|pending|assigned|requested"
    ),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "campaigns.read")
    stmt = select(CampaignApproval).where(CampaignApproval.tenant_id == ctx.tenant_id)
    if status:
        stmt = stmt.where(CampaignApproval.status == status)
    elif scope == "pending":
        stmt = stmt.where(CampaignApproval.status == "pending")
    elif scope == "assigned" and ctx.user_id:
        stmt = stmt.where(CampaignApproval.assigned_to == UUID(str(ctx.user_id)))
    elif scope == "requested" and ctx.user_id:
        stmt = stmt.where(CampaignApproval.requested_by == UUID(str(ctx.user_id)))
    rows = (
        await db.scalars(stmt.order_by(CampaignApproval.created_at.desc()).limit(100))
    ).all()
    return {"items": [_approval_item(a) for a in rows]}


class ApprovalAction(BaseModel):
    status: str = Field(..., pattern="^(approved|rejected|pending)$")
    notes: str | None = None


@router.post("/approvals/{approval_id}/action")
async def approval_action(
    approval_id: UUID,
    payload: ApprovalAction,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "campaigns.write")
    row = await db.get(CampaignApproval, approval_id)
    if row is None or row.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Approval not found")
    row.status = payload.status
    if payload.notes is not None:
        row.notes = payload.notes
    await db.commit()
    await db.refresh(row)
    return _approval_item(row)


class ApprovalCreate(BaseModel):
    campaign_id: UUID | None = None
    asset_id: UUID | None = None
    assigned_to: UUID | None = None
    notes: str | None = None


@router.post("/approvals")
async def create_approval(
    payload: ApprovalCreate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "campaigns.write")
    row = CampaignApproval(
        tenant_id=ctx.tenant_id,
        campaign_id=payload.campaign_id,
        asset_id=payload.asset_id,
        status="pending",
        requested_by=UUID(str(ctx.user_id)) if ctx.user_id else None,
        assigned_to=payload.assigned_to,
        notes=payload.notes,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return _approval_item(row)
