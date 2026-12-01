"""Authenticated CRM email APIs (log/send + tracking analytics)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import AuthContext, get_auth_context
from app.auth.rbac import require_permission
from app.config import Settings, get_settings
from app.db.models.contact import Contact
from app.db.models.email_message import EmailMessage, EmailTrackingEvent
from app.deps import get_db
from app.emailing.service import create_tracked_email
from app.workflows.jobs import drain_tenant_jobs

router = APIRouter(prefix="/v1/emails", tags=["emails"])


class EmailCreate(BaseModel):
    to_addresses: str = Field(..., min_length=3, max_length=1024)
    subject: str = Field(..., min_length=1, max_length=512)
    body_html: str | None = None
    body_text: str | None = None
    from_address: str | None = Field(default=None, max_length=255)
    cc_addresses: str | None = Field(default=None, max_length=1024)
    contact_id: UUID | None = None
    company_id: UUID | None = None
    deal_id: UUID | None = None
    provider: str = Field(default="log", max_length=32)


def _item(row: EmailMessage) -> dict:
    return {
        "id": str(row.id),
        "contact_id": str(row.contact_id) if row.contact_id else None,
        "company_id": str(row.company_id) if row.company_id else None,
        "deal_id": str(row.deal_id) if row.deal_id else None,
        "direction": row.direction,
        "provider": row.provider,
        "from_address": row.from_address,
        "to_addresses": row.to_addresses,
        "cc_addresses": row.cc_addresses,
        "subject": row.subject,
        "status": row.status,
        "open_count": row.open_count,
        "click_count": row.click_count,
        "first_opened_at": row.first_opened_at.isoformat()
        if row.first_opened_at
        else None,
        "last_opened_at": row.last_opened_at.isoformat()
        if row.last_opened_at
        else None,
        "sent_at": row.sent_at.isoformat() if row.sent_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "tracking_token": row.tracking_token,
        "metadata": row.metadata_json,
    }


@router.get("")
async def list_emails(
    ctx: AuthContext = Depends(get_auth_context),
    contact_id: UUID | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "email.read")
    stmt = select(EmailMessage).where(EmailMessage.tenant_id == ctx.tenant_id)
    if contact_id:
        stmt = stmt.where(EmailMessage.contact_id == contact_id)
    rows = (
        await db.scalars(stmt.order_by(EmailMessage.created_at.desc()).limit(limit))
    ).all()
    return {"items": [_item(r) for r in rows]}


@router.post("")
async def create_email(
    payload: EmailCreate,
    background_tasks: BackgroundTasks,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    await require_permission(ctx, db, "email.write")
    if payload.contact_id:
        contact = await db.get(Contact, payload.contact_id)
        if contact is None or contact.tenant_id != ctx.tenant_id:
            raise HTTPException(status_code=400, detail="Invalid contact_id")
    msg = await create_tracked_email(
        db,
        tenant_id=ctx.tenant_id,
        to_addresses=payload.to_addresses,
        subject=payload.subject,
        body_html=payload.body_html,
        body_text=payload.body_text,
        from_address=payload.from_address,
        cc_addresses=payload.cc_addresses,
        contact_id=payload.contact_id,
        company_id=payload.company_id,
        deal_id=payload.deal_id,
        created_by_user_id=ctx.user_id,
        provider=(payload.provider or "log")[:32],
        status="logged",
        settings=settings,
    )
    await db.commit()
    await db.refresh(msg)
    background_tasks.add_task(drain_tenant_jobs, ctx.tenant_id, settings.database_url)
    return _item(msg)


@router.get("/{email_id}")
async def get_email(
    email_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "email.read")
    row = await db.get(EmailMessage, email_id)
    if row is None or row.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Email not found")
    events = (
        await db.scalars(
            select(EmailTrackingEvent)
            .where(
                EmailTrackingEvent.tenant_id == ctx.tenant_id,
                EmailTrackingEvent.email_message_id == row.id,
            )
            .order_by(EmailTrackingEvent.occurred_at.desc())
            .limit(100)
        )
    ).all()
    return {
        **_item(row),
        "body_html": row.body_html,
        "body_text": row.body_text,
        "events": [
            {
                "id": str(e.id),
                "event_type": e.event_type,
                "url": e.url,
                "occurred_at": e.occurred_at.isoformat() if e.occurred_at else None,
                "metadata": e.metadata_json,
            }
            for e in events
        ],
    }
