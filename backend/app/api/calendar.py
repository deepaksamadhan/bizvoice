"""Calendar event APIs."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import AuthContext, get_auth_context
from app.auth.rbac import require_permission
from app.db.models.calendar_event import CalendarEvent
from app.db.models.contact import Contact
from app.deps import get_db


async def _validate_contact(
    db: AsyncSession, tenant_id: str, contact_id: UUID | None
) -> None:
    if contact_id is None:
        return
    row = await db.get(Contact, contact_id)
    if row is None or row.tenant_id != tenant_id:
        raise HTTPException(status_code=400, detail="Invalid contact_id")

router = APIRouter(prefix="/v1/calendar/events", tags=["calendar"])


class EventCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    description: str | None = None
    starts_at: datetime
    ends_at: datetime | None = None
    contact_phone: str | None = Field(default=None, max_length=32)
    contact_id: UUID | None = None
    status: str = Field(default="scheduled", max_length=32)


class EventUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=255)
    description: str | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    contact_phone: str | None = Field(default=None, max_length=32)
    contact_id: UUID | None = None
    status: str | None = Field(default=None, max_length=32)


def _item(e: CalendarEvent) -> dict:
    return {
        "id": str(e.id),
        "title": e.title,
        "description": e.description,
        "starts_at": e.starts_at.isoformat() if e.starts_at else None,
        "ends_at": e.ends_at.isoformat() if e.ends_at else None,
        "contact_phone": e.contact_phone,
        "contact_id": str(e.contact_id) if e.contact_id else None,
        "status": e.status,
        "created_at": e.created_at.isoformat() if e.created_at else None,
    }


@router.get("")
async def list_events(
    ctx: AuthContext = Depends(get_auth_context),
    limit: int = Query(default=100, ge=1, le=500),
    contact_id: UUID | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "calendar.read")
    stmt = select(CalendarEvent).where(CalendarEvent.tenant_id == ctx.tenant_id)
    if contact_id is not None:
        stmt = stmt.where(CalendarEvent.contact_id == contact_id)
    rows = (
        await db.scalars(stmt.order_by(CalendarEvent.starts_at.asc()).limit(limit))
    ).all()
    return {"items": [_item(e) for e in rows]}


@router.post("")
async def create_event(
    payload: EventCreate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "calendar.write")
    await _validate_contact(db, ctx.tenant_id, payload.contact_id)
    row = CalendarEvent(
        tenant_id=ctx.tenant_id,
        title=payload.title.strip(),
        description=payload.description,
        starts_at=payload.starts_at,
        ends_at=payload.ends_at,
        contact_phone=payload.contact_phone,
        contact_id=payload.contact_id,
        status=payload.status or "scheduled",
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return _item(row)


@router.patch("/{event_id}")
async def update_event(
    event_id: UUID,
    payload: EventUpdate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "calendar.write")
    row = await db.get(CalendarEvent, event_id)
    if row is None or row.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Event not found")
    data = payload.model_dump(exclude_unset=True)
    if "contact_id" in data:
        await _validate_contact(db, ctx.tenant_id, data["contact_id"])
    for key, value in data.items():
        setattr(row, key, value)
    await db.commit()
    await db.refresh(row)
    return _item(row)


@router.delete("/{event_id}")
async def delete_event(
    event_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "calendar.write")
    row = await db.get(CalendarEvent, event_id)
    if row is None or row.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Event not found")
    await db.delete(row)
    await db.commit()
    return {"ok": True}
