"""Deals APIs (M10)."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import AuthContext, get_auth_context
from app.auth.rbac import require_permission
from app.crm.sales import ensure_default_pipeline, list_stages, move_deal_stage
from app.db.models.company import Company
from app.db.models.contact import Contact
from app.db.models.deal import Deal
from app.db.models.lead import Lead
from app.db.models.pipeline import Pipeline, PipelineStage
from app.deps import get_db

router = APIRouter(prefix="/v1/deals", tags=["deals"])


class DealCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    pipeline_id: UUID | None = None
    stage_id: UUID | None = None
    contact_id: UUID | None = None
    company_id: UUID | None = None
    lead_id: UUID | None = None
    amount: Decimal | None = None
    currency: str = Field(default="USD", max_length=3)
    expected_close_date: date | None = None
    metadata: dict | None = None


class DealUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=255)
    contact_id: UUID | None = None
    company_id: UUID | None = None
    lead_id: UUID | None = None
    amount: Decimal | None = None
    currency: str | None = Field(default=None, max_length=3)
    expected_close_date: date | None = None
    status: str | None = Field(default=None, max_length=32)
    metadata: dict | None = None
    clear_contact_id: bool = False
    clear_company_id: bool = False
    clear_lead_id: bool = False


class DealStageMove(BaseModel):
    stage_id: UUID


def _item(row: Deal) -> dict:
    return {
        "id": str(row.id),
        "name": row.name,
        "pipeline_id": str(row.pipeline_id),
        "stage_id": str(row.stage_id),
        "contact_id": str(row.contact_id) if row.contact_id else None,
        "company_id": str(row.company_id) if row.company_id else None,
        "lead_id": str(row.lead_id) if row.lead_id else None,
        "amount": float(row.amount) if row.amount is not None else None,
        "currency": row.currency,
        "expected_close_date": (
            row.expected_close_date.isoformat() if row.expected_close_date else None
        ),
        "status": row.status,
        "owner_user_id": str(row.owner_user_id) if row.owner_user_id else None,
        "metadata": row.metadata_json,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


async def _validate_optional(
    db: AsyncSession,
    tenant_id: str,
    *,
    contact_id: UUID | None,
    company_id: UUID | None,
    lead_id: UUID | None,
) -> None:
    if contact_id is not None:
        c = await db.get(Contact, contact_id)
        if c is None or c.tenant_id != tenant_id:
            raise HTTPException(status_code=400, detail="Invalid contact_id")
    if company_id is not None:
        co = await db.get(Company, company_id)
        if co is None or co.tenant_id != tenant_id:
            raise HTTPException(status_code=400, detail="Invalid company_id")
    if lead_id is not None:
        lead = await db.get(Lead, lead_id)
        if lead is None or lead.tenant_id != tenant_id:
            raise HTTPException(status_code=400, detail="Invalid lead_id")


@router.get("")
async def list_deals(
    ctx: AuthContext = Depends(get_auth_context),
    pipeline_id: UUID | None = Query(default=None),
    stage_id: UUID | None = Query(default=None),
    status: str | None = Query(default=None),
    contact_id: UUID | None = Query(default=None),
    company_id: UUID | None = Query(default=None),
    lead_id: UUID | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "deals.read")
    stmt = select(Deal).where(Deal.tenant_id == ctx.tenant_id)
    if pipeline_id:
        stmt = stmt.where(Deal.pipeline_id == pipeline_id)
    if stage_id:
        stmt = stmt.where(Deal.stage_id == stage_id)
    if status:
        stmt = stmt.where(Deal.status == status.strip().lower())
    if contact_id:
        stmt = stmt.where(Deal.contact_id == contact_id)
    if company_id:
        stmt = stmt.where(Deal.company_id == company_id)
    if lead_id:
        stmt = stmt.where(Deal.lead_id == lead_id)
    rows = (
        await db.scalars(stmt.order_by(Deal.updated_at.desc()).limit(limit))
    ).all()
    return {"items": [_item(r) for r in rows]}


@router.post("")
async def create_deal(
    payload: DealCreate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "deals.write")
    await _validate_optional(
        db,
        ctx.tenant_id,
        contact_id=payload.contact_id,
        company_id=payload.company_id,
        lead_id=payload.lead_id,
    )

    if payload.pipeline_id:
        pipeline = await db.get(Pipeline, payload.pipeline_id)
        if pipeline is None or pipeline.tenant_id != ctx.tenant_id:
            raise HTTPException(status_code=400, detail="Invalid pipeline_id")
    else:
        pipeline = await ensure_default_pipeline(db, tenant_id=ctx.tenant_id)

    stages = await list_stages(db, tenant_id=ctx.tenant_id, pipeline_id=pipeline.id)
    if not stages:
        raise HTTPException(status_code=400, detail="Pipeline has no stages")

    if payload.stage_id:
        stage = await db.get(PipelineStage, payload.stage_id)
        if (
            stage is None
            or stage.tenant_id != ctx.tenant_id
            or stage.pipeline_id != pipeline.id
        ):
            raise HTTPException(status_code=400, detail="Invalid stage_id")
    else:
        stage = stages[0]

    status = "open"
    if stage.is_closed_won:
        status = "won"
    elif stage.is_closed_lost:
        status = "lost"

    row = Deal(
        tenant_id=ctx.tenant_id,
        name=payload.name.strip(),
        pipeline_id=pipeline.id,
        stage_id=stage.id,
        contact_id=payload.contact_id,
        company_id=payload.company_id,
        lead_id=payload.lead_id,
        amount=payload.amount,
        currency=(payload.currency or "USD").upper()[:3],
        expected_close_date=payload.expected_close_date,
        status=status,
        owner_user_id=ctx.user_id if getattr(ctx, "user_id", None) else None,
        metadata_json=payload.metadata,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return _item(row)


@router.get("/{deal_id}")
async def get_deal(
    deal_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "deals.read")
    row = await db.get(Deal, deal_id)
    if row is None or row.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Deal not found")
    return _item(row)


@router.patch("/{deal_id}")
async def update_deal(
    deal_id: UUID,
    payload: DealUpdate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "deals.write")
    row = await db.get(Deal, deal_id)
    if row is None or row.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Deal not found")
    data = payload.model_dump(exclude_unset=True)
    clear_contact = data.pop("clear_contact_id", False)
    clear_company = data.pop("clear_company_id", False)
    clear_lead = data.pop("clear_lead_id", False)
    if "metadata" in data:
        row.metadata_json = data.pop("metadata")
    if "name" in data and data["name"]:
        data["name"] = str(data["name"]).strip()
    if "currency" in data and data["currency"]:
        data["currency"] = str(data["currency"]).upper()[:3]
    if "status" in data and data["status"]:
        data["status"] = str(data["status"]).strip().lower()
    if clear_contact:
        data["contact_id"] = None
    if clear_company:
        data["company_id"] = None
    if clear_lead:
        data["lead_id"] = None
    await _validate_optional(
        db,
        ctx.tenant_id,
        contact_id=data.get("contact_id", row.contact_id),
        company_id=data.get("company_id", row.company_id),
        lead_id=data.get("lead_id", row.lead_id),
    )
    for key, value in data.items():
        setattr(row, key, value)
    row.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(row)
    return _item(row)


@router.patch("/{deal_id}/stage")
async def patch_deal_stage(
    deal_id: UUID,
    payload: DealStageMove,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "deals.write")
    row = await db.get(Deal, deal_id)
    if row is None or row.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Deal not found")
    stage = await db.get(PipelineStage, payload.stage_id)
    if stage is None or stage.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=400, detail="Invalid stage_id")
    try:
        await move_deal_stage(db, deal=row, stage=stage)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    await db.commit()
    await db.refresh(row)
    return _item(row)


@router.delete("/{deal_id}")
async def delete_deal(
    deal_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "deals.write")
    row = await db.get(Deal, deal_id)
    if row is None or row.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Deal not found")
    await db.delete(row)
    await db.commit()
    return {"ok": True}
