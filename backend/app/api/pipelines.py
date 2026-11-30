"""Sales pipelines and stages APIs (M10 + HubSpot parity)."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import AuthContext, get_auth_context
from app.auth.rbac import require_permission
from app.crm.sales import ensure_default_pipeline, list_stages, seed_default_stages
from app.db.models.pipeline import Pipeline, PipelineStage
from app.deps import get_db

router = APIRouter(prefix="/v1/pipelines", tags=["pipelines"])


class PipelineCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    is_default: bool = False


class PipelineUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=128)
    is_default: bool | None = None


class StageCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    position: int | None = None
    is_closed_won: bool = False
    is_closed_lost: bool = False
    probability: Decimal | None = Field(default=None, ge=0, le=100)
    color: str | None = Field(default=None, max_length=32)


class StageUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=128)
    position: int | None = None
    is_closed_won: bool | None = None
    is_closed_lost: bool | None = None
    probability: Decimal | None = Field(default=None, ge=0, le=100)
    color: str | None = Field(default=None, max_length=32)


def _stage_item(s: PipelineStage) -> dict:
    return {
        "id": str(s.id),
        "pipeline_id": str(s.pipeline_id),
        "name": s.name,
        "position": s.position,
        "is_closed_won": s.is_closed_won,
        "is_closed_lost": s.is_closed_lost,
        "probability": float(s.probability) if s.probability is not None else 0,
        "color": s.color,
        "created_at": s.created_at.isoformat() if s.created_at else None,
    }


def _pipeline_item(p: Pipeline, stages: list[PipelineStage] | None = None) -> dict:
    return {
        "id": str(p.id),
        "name": p.name,
        "is_default": p.is_default,
        "stages": [_stage_item(s) for s in (stages or [])],
        "created_at": p.created_at.isoformat() if p.created_at else None,
        "updated_at": p.updated_at.isoformat() if p.updated_at else None,
    }


async def _get_pipeline(
    db: AsyncSession, pipeline_id: UUID, tenant_id: str
) -> Pipeline:
    row = await db.get(Pipeline, pipeline_id)
    if row is None or row.tenant_id != tenant_id:
        raise HTTPException(status_code=404, detail="Pipeline not found")
    return row


@router.get("")
async def list_pipelines(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "pipelines.read")
    await ensure_default_pipeline(db, tenant_id=ctx.tenant_id)
    await db.commit()
    rows = (
        await db.scalars(
            select(Pipeline)
            .where(Pipeline.tenant_id == ctx.tenant_id)
            .order_by(Pipeline.is_default.desc(), Pipeline.name.asc())
        )
    ).all()
    items = []
    for p in rows:
        stages = await list_stages(db, tenant_id=ctx.tenant_id, pipeline_id=p.id)
        items.append(_pipeline_item(p, stages))
    return {"items": items}


@router.post("")
async def create_pipeline(
    payload: PipelineCreate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "pipelines.write")
    if payload.is_default:
        existing = (
            await db.scalars(
                select(Pipeline).where(
                    Pipeline.tenant_id == ctx.tenant_id,
                    Pipeline.is_default.is_(True),
                )
            )
        ).all()
        for p in existing:
            p.is_default = False
    row = Pipeline(
        tenant_id=ctx.tenant_id,
        name=payload.name.strip(),
        is_default=payload.is_default,
    )
    db.add(row)
    await db.flush()
    seed_default_stages(db, tenant_id=ctx.tenant_id, pipeline_id=row.id)
    await db.commit()
    await db.refresh(row)
    stages = await list_stages(db, tenant_id=ctx.tenant_id, pipeline_id=row.id)
    return _pipeline_item(row, stages)


@router.get("/{pipeline_id}")
async def get_pipeline(
    pipeline_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "pipelines.read")
    row = await _get_pipeline(db, pipeline_id, ctx.tenant_id)
    stages = await list_stages(db, tenant_id=ctx.tenant_id, pipeline_id=row.id)
    return _pipeline_item(row, stages)


@router.patch("/{pipeline_id}")
async def update_pipeline(
    pipeline_id: UUID,
    payload: PipelineUpdate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "pipelines.write")
    row = await _get_pipeline(db, pipeline_id, ctx.tenant_id)
    data = payload.model_dump(exclude_unset=True)
    if data.get("is_default") is True:
        others = (
            await db.scalars(
                select(Pipeline).where(
                    Pipeline.tenant_id == ctx.tenant_id,
                    Pipeline.id != row.id,
                    Pipeline.is_default.is_(True),
                )
            )
        ).all()
        for p in others:
            p.is_default = False
    if "name" in data and data["name"]:
        data["name"] = str(data["name"]).strip()
    for key, value in data.items():
        setattr(row, key, value)
    row.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(row)
    stages = await list_stages(db, tenant_id=ctx.tenant_id, pipeline_id=row.id)
    return _pipeline_item(row, stages)


@router.delete("/{pipeline_id}")
async def delete_pipeline(
    pipeline_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "pipelines.write")
    row = await _get_pipeline(db, pipeline_id, ctx.tenant_id)
    if row.is_default:
        raise HTTPException(status_code=400, detail="Cannot delete default pipeline")
    await db.delete(row)
    await db.commit()
    return {"ok": True}


@router.post("/{pipeline_id}/stages")
async def create_stage(
    pipeline_id: UUID,
    payload: StageCreate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "pipelines.write")
    await _get_pipeline(db, pipeline_id, ctx.tenant_id)
    stages = await list_stages(db, tenant_id=ctx.tenant_id, pipeline_id=pipeline_id)
    position = (
        payload.position
        if payload.position is not None
        else (max((s.position for s in stages), default=-1) + 1)
    )
    probability = payload.probability
    if probability is None:
        if payload.is_closed_won:
            probability = Decimal("100")
        elif payload.is_closed_lost:
            probability = Decimal("0")
        else:
            probability = Decimal("50")
    row = PipelineStage(
        tenant_id=ctx.tenant_id,
        pipeline_id=pipeline_id,
        name=payload.name.strip(),
        position=position,
        is_closed_won=payload.is_closed_won,
        is_closed_lost=payload.is_closed_lost,
        probability=probability,
        color=payload.color,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return _stage_item(row)


@router.patch("/{pipeline_id}/stages/{stage_id}")
async def update_stage(
    pipeline_id: UUID,
    stage_id: UUID,
    payload: StageUpdate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "pipelines.write")
    await _get_pipeline(db, pipeline_id, ctx.tenant_id)
    row = await db.get(PipelineStage, stage_id)
    if (
        row is None
        or row.tenant_id != ctx.tenant_id
        or row.pipeline_id != pipeline_id
    ):
        raise HTTPException(status_code=404, detail="Stage not found")
    data = payload.model_dump(exclude_unset=True)
    if "name" in data and data["name"]:
        data["name"] = str(data["name"]).strip()
    for key, value in data.items():
        setattr(row, key, value)
    await db.commit()
    await db.refresh(row)
    return _stage_item(row)
