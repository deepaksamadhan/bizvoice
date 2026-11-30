"""Simple analytics aggregates for the console."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import AuthContext, get_auth_context
from app.auth.rbac import require_permission
from app.db.models import VoiceCall, WhatsAppMessage
from app.db.models.campaign import Campaign
from app.db.models.company import Company
from app.db.models.contact import Contact
from app.db.models.conversation import Conversation
from app.db.models.deal import Deal
from app.db.models.lead import Lead
from app.db.models.support_ticket import SupportTicket
from app.db.models.workflow import Workflow
from app.deps import get_db
from app.voice.test_calls import production_voice_calls_filter

router = APIRouter(prefix="/v1/analytics", tags=["analytics"])

_PROD_VOICE = production_voice_calls_filter()


async def _count(db: AsyncSession, model, tid: str, *extra) -> int:
    return int(
        await db.scalar(
            select(func.count()).select_from(model).where(model.tenant_id == tid, *extra)
        )
        or 0
    )


async def _module_breakdown(
    db: AsyncSession, tid: str, since: datetime
) -> dict[str, int]:
    """Tenant-scoped counts across modules (flat keys; *_open = active status)."""
    return {
        "contacts": await _count(db, Contact, tid),
        "companies": await _count(db, Company, tid),
        "leads": await _count(db, Lead, tid),
        "deals": await _count(db, Deal, tid),
        "deals_open": await _count(db, Deal, tid, Deal.status == "open"),
        "conversations_open": await _count(
            db, Conversation, tid, Conversation.status == "open"
        ),
        "tickets_open": await _count(
            db, SupportTicket, tid, SupportTicket.status == "open"
        ),
        "campaigns": await _count(db, Campaign, tid),
        "workflows": await _count(db, Workflow, tid),
        "workflows_active": await _count(db, Workflow, tid, Workflow.status == "active"),
        "whatsapp_messages": await _count(
            db, WhatsAppMessage, tid, WhatsAppMessage.created_at >= since
        ),
        "voice_calls": await _count(
            db, VoiceCall, tid, VoiceCall.started_at >= since, _PROD_VOICE
        ),
    }


@router.get("/summary")
async def analytics_summary(
    ctx: AuthContext = Depends(get_auth_context),
    days: int = Query(default=30, ge=1, le=365),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "analytics.read")
    since = datetime.now(timezone.utc) - timedelta(days=days)
    tid = ctx.tenant_id

    total_calls = await db.scalar(
        select(func.count())
        .select_from(VoiceCall)
        .where(
            VoiceCall.tenant_id == tid,
            VoiceCall.started_at >= since,
            _PROD_VOICE,
        )
    ) or 0
    completed = await db.scalar(
        select(func.count())
        .select_from(VoiceCall)
        .where(
            VoiceCall.tenant_id == tid,
            VoiceCall.started_at >= since,
            VoiceCall.status == "completed",
            _PROD_VOICE,
        )
    ) or 0
    failed = await db.scalar(
        select(func.count())
        .select_from(VoiceCall)
        .where(
            VoiceCall.tenant_id == tid,
            VoiceCall.started_at >= since,
            VoiceCall.status == "failed",
            _PROD_VOICE,
        )
    ) or 0
    outbound = await db.scalar(
        select(func.count())
        .select_from(VoiceCall)
        .where(
            VoiceCall.tenant_id == tid,
            VoiceCall.started_at >= since,
            VoiceCall.direction == "outbound",
            _PROD_VOICE,
        )
    ) or 0
    transferred = await db.scalar(
        select(func.count())
        .select_from(VoiceCall)
        .where(
            VoiceCall.tenant_id == tid,
            VoiceCall.started_at >= since,
            VoiceCall.transfer_requested.is_(True),
            _PROD_VOICE,
        )
    ) or 0
    minutes = await db.scalar(
        select(func.coalesce(func.sum(VoiceCall.duration_sec), 0))
        .where(
            VoiceCall.tenant_id == tid,
            VoiceCall.started_at >= since,
            _PROD_VOICE,
        )
    ) or 0
    modules = await _module_breakdown(db, tid, since)

    # Daily call volume (last N days)
    day_rows = (
        await db.execute(
            select(
                func.date_trunc("day", VoiceCall.started_at).label("day"),
                func.count().label("count"),
            )
            .where(
                VoiceCall.tenant_id == tid,
                VoiceCall.started_at >= since,
                _PROD_VOICE,
            )
            .group_by("day")
            .order_by("day")
        )
    ).all()

    return {
        "period_days": days,
        "calls": {
            "total": int(total_calls),
            "completed": int(completed),
            "failed": int(failed),
            "outbound": int(outbound),
            "transferred": int(transferred),
            "minutes": round(int(minutes) / 60, 1),
            "success_rate": round((int(completed) / int(total_calls)) * 100, 1)
            if total_calls
            else 0,
        },
        "whatsapp_messages": modules["whatsapp_messages"],
        "contacts": modules["contacts"],
        "campaigns": modules["campaigns"],
        "modules": modules,
        "daily_calls": [
            {
                "day": row.day.date().isoformat() if row.day else None,
                "count": int(row.count),
            }
            for row in day_rows
        ],
    }


@router.get("/modules")
async def analytics_modules(
    ctx: AuthContext = Depends(get_auth_context),
    days: int = Query(default=30, ge=1, le=365),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "analytics.read")
    since = datetime.now(timezone.utc) - timedelta(days=days)
    return {
        "period_days": days,
        "modules": await _module_breakdown(db, ctx.tenant_id, since),
    }
