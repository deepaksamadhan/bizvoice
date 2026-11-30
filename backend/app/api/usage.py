"""Usage metering + billing stub APIs (M19)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import AuthContext, get_auth_context
from app.auth.rbac import require_permission
from app.db.models.usage import Subscription
from app.deps import get_db
from app.usage.service import (
    emit_usage,
    get_or_create_subscription,
    set_subscription,
    usage_summary,
)

router = APIRouter(tags=["usage"])


class UsageEmit(BaseModel):
    event_type: str = Field(..., min_length=1, max_length=64)
    quantity: float = Field(default=1, gt=0)
    unit: str = Field(default="count", max_length=32)
    metadata: dict | None = None


class SubscriptionPut(BaseModel):
    plan_code: str = Field(..., min_length=1, max_length=64)
    status: str = Field(default="active", max_length=32)


def _sub_item(s: Subscription) -> dict:
    return {
        "id": str(s.id),
        "tenant_id": s.tenant_id,
        "plan_code": s.plan_code,
        "status": s.status,
        "current_period_start": (
            s.current_period_start.isoformat() if s.current_period_start else None
        ),
        "current_period_end": (
            s.current_period_end.isoformat() if s.current_period_end else None
        ),
        "metadata": s.metadata_json,
        "created_at": s.created_at.isoformat() if s.created_at else None,
        "updated_at": s.updated_at.isoformat() if s.updated_at else None,
    }


@router.post("/v1/usage/events")
async def create_usage_event(
    payload: UsageEmit,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "usage.write")
    row = await emit_usage(
        db,
        tenant_id=ctx.tenant_id,
        event_type=payload.event_type,
        quantity=payload.quantity,
        unit=payload.unit,
        metadata=payload.metadata,
    )
    await db.commit()
    await db.refresh(row)
    return {
        "id": str(row.id),
        "event_type": row.event_type,
        "quantity": float(row.quantity),
        "unit": row.unit,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


@router.get("/v1/usage/summary")
async def get_usage_summary(
    ctx: AuthContext = Depends(get_auth_context),
    days: int = Query(default=30, ge=1, le=365),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "usage.read")
    return await usage_summary(db, tenant_id=ctx.tenant_id, days=days)


@router.get("/v1/billing/subscription")
async def get_subscription(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "billing.read")
    row = await get_or_create_subscription(db, tenant_id=ctx.tenant_id)
    await db.commit()
    await db.refresh(row)
    return _sub_item(row)


@router.put("/v1/billing/subscription")
async def put_subscription(
    payload: SubscriptionPut,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "billing.write")
    row = await set_subscription(
        db,
        tenant_id=ctx.tenant_id,
        plan_code=payload.plan_code,
        status=payload.status,
    )
    await db.commit()
    await db.refresh(row)
    return _sub_item(row)
