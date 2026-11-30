"""AI catch-up insights for a contact record."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.contacts import get_tenant_contact
from app.auth.deps import AuthContext, get_auth_context
from app.auth.rbac import require_permission
from app.config import Settings, get_settings
from app.crm import insights as crm_insights
from app.crm.service import contact_timeline_page
from app.deps import get_db

router = APIRouter(prefix="/v1/contacts", tags=["contacts"])


class AskPayload(BaseModel):
    question: str = Field(..., min_length=2, max_length=1000)


async def _newest_activity(db: AsyncSession, tenant_id: str, contact_id: UUID) -> datetime | None:
    page = await contact_timeline_page(db, tenant_id=tenant_id, contact_id=contact_id, limit=1)
    if not page["items"] or not page["items"][0].get("occurred_at"):
        return None
    try:
        return datetime.fromisoformat(page["items"][0]["occurred_at"])
    except ValueError:
        return None


@router.get("/{contact_id}/insights")
async def get_insights(
    contact_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    await require_permission(ctx, db, "contacts.read")
    await get_tenant_contact(db, ctx.tenant_id, contact_id)
    enabled = crm_insights.insights_enabled(settings)
    row = await crm_insights.get_cached(db, tenant_id=ctx.tenant_id, contact_id=contact_id)
    newest = await _newest_activity(db, ctx.tenant_id, contact_id)
    return crm_insights.serialize(row, enabled=enabled, newest=newest)


@router.post("/{contact_id}/insights/refresh")
async def refresh_insights(
    contact_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    await require_permission(ctx, db, "contacts.read")
    contact = await get_tenant_contact(db, ctx.tenant_id, contact_id)
    if not crm_insights.insights_enabled(settings):
        return crm_insights.serialize(None, enabled=False)
    try:
        row = await crm_insights.refresh_insights(
            db, settings, tenant_id=ctx.tenant_id, contact=contact
        )
    except Exception as exc:  # noqa: BLE001 - surface provider errors as 502
        raise HTTPException(status_code=502, detail=f"Insights generation failed: {exc}") from exc
    await db.commit()
    await db.refresh(row)
    return crm_insights.serialize(row, enabled=True)


@router.post("/{contact_id}/insights/ask")
async def ask_insights(
    contact_id: UUID,
    payload: AskPayload,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    await require_permission(ctx, db, "contacts.read")
    contact = await get_tenant_contact(db, ctx.tenant_id, contact_id)
    if not crm_insights.insights_enabled(settings):
        return {"enabled": False, "answer": None, "sources": []}
    try:
        result = await crm_insights.ask_about_contact(
            db, settings, tenant_id=ctx.tenant_id, contact=contact, question=payload.question
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"Insights question failed: {exc}") from exc
    return {"enabled": True, **result}
