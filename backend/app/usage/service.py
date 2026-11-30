"""Emit and aggregate usage events; subscription stub."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.usage import Subscription, UsageEvent

PLAN_CODES = frozenset({"free", "starter", "growth", "enterprise"})
SUB_STATUSES = frozenset({"active", "trialing", "past_due", "canceled"})


async def emit_usage(
    session: AsyncSession,
    *,
    tenant_id: str,
    event_type: str,
    quantity: float | Decimal = 1,
    unit: str = "count",
    metadata: dict[str, Any] | None = None,
) -> UsageEvent:
    row = UsageEvent(
        tenant_id=tenant_id,
        event_type=(event_type or "unknown").strip()[:64],
        quantity=Decimal(str(quantity)),
        unit=(unit or "count").strip()[:32],
        metadata_json=metadata,
    )
    session.add(row)
    await session.flush()
    return row


async def usage_summary(
    session: AsyncSession,
    *,
    tenant_id: str,
    days: int = 30,
) -> dict[str, Any]:
    since = datetime.now(timezone.utc) - timedelta(days=max(1, min(days, 365)))
    rows = (
        await session.execute(
            select(
                UsageEvent.event_type,
                func.coalesce(func.sum(UsageEvent.quantity), 0),
                func.count(),
            )
            .where(
                UsageEvent.tenant_id == tenant_id,
                UsageEvent.created_at >= since,
            )
            .group_by(UsageEvent.event_type)
            .order_by(UsageEvent.event_type.asc())
        )
    ).all()
    by_type = {
        str(event_type): {
            "quantity": float(qty or 0),
            "events": int(count or 0),
        }
        for event_type, qty, count in rows
    }
    return {
        "days": days,
        "since": since.isoformat(),
        "by_type": by_type,
        "total_events": sum(v["events"] for v in by_type.values()),
    }


async def get_or_create_subscription(
    session: AsyncSession, *, tenant_id: str
) -> Subscription:
    row = await session.scalar(
        select(Subscription).where(Subscription.tenant_id == tenant_id)
    )
    if row is not None:
        return row
    now = datetime.now(timezone.utc)
    row = Subscription(
        tenant_id=tenant_id,
        plan_code="free",
        status="active",
        current_period_start=now,
        current_period_end=now + timedelta(days=30),
        metadata_json={"source": "stub"},
    )
    session.add(row)
    await session.flush()
    return row


async def set_subscription(
    session: AsyncSession,
    *,
    tenant_id: str,
    plan_code: str,
    status: str = "active",
) -> Subscription:
    plan = (plan_code or "free").strip().lower()
    status_n = (status or "active").strip().lower()
    if plan not in PLAN_CODES:
        from fastapi import HTTPException

        raise HTTPException(status_code=400, detail=f"plan_code must be one of {sorted(PLAN_CODES)}")
    if status_n not in SUB_STATUSES:
        from fastapi import HTTPException

        raise HTTPException(status_code=400, detail=f"status must be one of {sorted(SUB_STATUSES)}")
    row = await get_or_create_subscription(session, tenant_id=tenant_id)
    row.plan_code = plan
    row.status = status_n
    row.updated_at = datetime.now(timezone.utc)
    await session.flush()
    return row
