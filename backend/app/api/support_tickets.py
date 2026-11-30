"""Support tickets APIs (M13)."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import AuthContext, get_auth_context
from app.auth.rbac import require_permission
from app.db.models.contact import Contact
from app.db.models.conversation import Conversation
from app.db.models.support_ticket import SupportTicket, SupportTicketEvent
from app.deps import get_db
from app.support.service import (
    TICKET_PRIORITIES,
    TICKET_STATUSES,
    add_event,
    create_ticket,
    ensure_member,
)

router = APIRouter(prefix="/v1/support/tickets", tags=["support"])


class TicketCreate(BaseModel):
    subject: str = Field(..., min_length=1, max_length=255)
    description: str | None = None
    status: str = Field(default="open", max_length=32)
    priority: str = Field(default="normal", max_length=16)
    source_channel: str | None = Field(default=None, max_length=32)
    conversation_id: UUID | None = None
    contact_id: UUID | None = None
    assigned_user_id: UUID | None = None


class TicketUpdate(BaseModel):
    subject: str | None = Field(default=None, max_length=255)
    description: str | None = None
    status: str | None = Field(default=None, max_length=32)
    priority: str | None = Field(default=None, max_length=16)
    assigned_user_id: UUID | None = None
    clear_assigned_user_id: bool = False
    contact_id: UUID | None = None
    clear_contact_id: bool = False


class NoteCreate(BaseModel):
    body: str = Field(..., min_length=1)


def _ticket_item(t: SupportTicket) -> dict:
    return {
        "id": str(t.id),
        "number": t.number,
        "subject": t.subject,
        "description": t.description,
        "status": t.status,
        "priority": t.priority,
        "source_channel": t.source_channel,
        "conversation_id": str(t.conversation_id) if t.conversation_id else None,
        "contact_id": str(t.contact_id) if t.contact_id else None,
        "assigned_user_id": str(t.assigned_user_id) if t.assigned_user_id else None,
        "created_by_user_id": (
            str(t.created_by_user_id) if t.created_by_user_id else None
        ),
        "metadata": t.metadata_json,
        "resolved_at": t.resolved_at.isoformat() if t.resolved_at else None,
        "created_at": t.created_at.isoformat() if t.created_at else None,
        "updated_at": t.updated_at.isoformat() if t.updated_at else None,
    }


def _event_item(e: SupportTicketEvent) -> dict:
    return {
        "id": str(e.id),
        "ticket_id": str(e.ticket_id),
        "event_type": e.event_type,
        "body": e.body,
        "is_internal": e.is_internal,
        "actor_user_id": str(e.actor_user_id) if e.actor_user_id else None,
        "metadata": e.metadata_json,
        "created_at": e.created_at.isoformat() if e.created_at else None,
    }


async def _get_ticket(
    db: AsyncSession, ticket_id: UUID, tenant_id: str
) -> SupportTicket:
    row = await db.get(SupportTicket, ticket_id)
    if row is None or row.tenant_id != tenant_id:
        raise HTTPException(status_code=404, detail="Ticket not found")
    return row


@router.get("")
async def list_tickets(
    ctx: AuthContext = Depends(get_auth_context),
    status: str | None = Query(default=None),
    assigned_user_id: UUID | None = Query(default=None),
    unassigned: bool = Query(default=False),
    contact_id: UUID | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "tickets.read")
    stmt = select(SupportTicket).where(SupportTicket.tenant_id == ctx.tenant_id)
    if status:
        stmt = stmt.where(SupportTicket.status == status.strip().lower())
    if contact_id:
        stmt = stmt.where(SupportTicket.contact_id == contact_id)
    if unassigned:
        stmt = stmt.where(SupportTicket.assigned_user_id.is_(None))
    elif assigned_user_id is not None:
        stmt = stmt.where(SupportTicket.assigned_user_id == assigned_user_id)
    rows = (
        await db.scalars(stmt.order_by(SupportTicket.updated_at.desc()).limit(limit))
    ).all()
    return {"items": [_ticket_item(t) for t in rows]}


@router.post("")
async def create_support_ticket(
    payload: TicketCreate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "tickets.write")
    if payload.conversation_id is not None:
        conv = await db.get(Conversation, payload.conversation_id)
        if conv is None or conv.tenant_id != ctx.tenant_id:
            raise HTTPException(status_code=400, detail="Invalid conversation_id")
    if payload.contact_id is not None:
        contact = await db.get(Contact, payload.contact_id)
        if contact is None or contact.tenant_id != ctx.tenant_id:
            raise HTTPException(status_code=400, detail="Invalid contact_id")
    ticket = await create_ticket(
        db,
        tenant_id=ctx.tenant_id,
        subject=payload.subject,
        description=payload.description,
        status=payload.status,
        priority=payload.priority,
        source_channel=payload.source_channel,
        conversation_id=payload.conversation_id,
        contact_id=payload.contact_id,
        assigned_user_id=payload.assigned_user_id,
        created_by_user_id=ctx.user_id,
    )
    await db.commit()
    await db.refresh(ticket)
    return _ticket_item(ticket)


@router.get("/{ticket_id}")
async def get_ticket(
    ticket_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "tickets.read")
    return _ticket_item(await _get_ticket(db, ticket_id, ctx.tenant_id))


@router.patch("/{ticket_id}")
async def update_ticket(
    ticket_id: UUID,
    payload: TicketUpdate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "tickets.write")
    row = await _get_ticket(db, ticket_id, ctx.tenant_id)
    data = payload.model_dump(exclude_unset=True)
    clear_assignee = data.pop("clear_assigned_user_id", False)
    if data.pop("clear_contact_id", False):
        data["contact_id"] = None
    elif data.get("contact_id") is not None:
        contact = await db.get(Contact, data["contact_id"])
        if contact is None or contact.tenant_id != ctx.tenant_id:
            raise HTTPException(status_code=400, detail="Invalid contact_id")
    elif "contact_id" in data:
        data.pop("contact_id")

    if "status" in data and data["status"]:
        status = str(data["status"]).strip().lower()
        if status not in TICKET_STATUSES:
            raise HTTPException(status_code=400, detail="Invalid ticket status")
        if status != row.status:
            await add_event(
                db,
                ticket=row,
                event_type="status_changed",
                actor_user_id=ctx.user_id,
                metadata={"from": row.status, "to": status},
            )
        data["status"] = status
        if status in {"resolved", "closed"} and row.resolved_at is None:
            data["resolved_at"] = datetime.now(timezone.utc)
        elif status not in {"resolved", "closed"}:
            data["resolved_at"] = None

    if "priority" in data and data["priority"]:
        priority = str(data["priority"]).strip().lower()
        if priority not in TICKET_PRIORITIES:
            raise HTTPException(status_code=400, detail="Invalid ticket priority")
        data["priority"] = priority

    if "subject" in data and data["subject"]:
        data["subject"] = str(data["subject"]).strip()

    if clear_assignee:
        if row.assigned_user_id is not None:
            await add_event(
                db,
                ticket=row,
                event_type="assigned",
                actor_user_id=ctx.user_id,
                metadata={"assigned_user_id": None},
            )
        data["assigned_user_id"] = None
    elif "assigned_user_id" in data:
        uid = data["assigned_user_id"]
        if uid is not None:
            await ensure_member(db, tenant_id=ctx.tenant_id, user_id=uid)
        if uid != row.assigned_user_id:
            await add_event(
                db,
                ticket=row,
                event_type="assigned",
                actor_user_id=ctx.user_id,
                metadata={"assigned_user_id": str(uid) if uid else None},
            )

    for key, value in data.items():
        setattr(row, key, value)
    row.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(row)
    return _ticket_item(row)


@router.get("/{ticket_id}/events")
async def list_ticket_events(
    ticket_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "tickets.read")
    await _get_ticket(db, ticket_id, ctx.tenant_id)
    rows = (
        await db.scalars(
            select(SupportTicketEvent)
            .where(
                SupportTicketEvent.tenant_id == ctx.tenant_id,
                SupportTicketEvent.ticket_id == ticket_id,
            )
            .order_by(SupportTicketEvent.created_at.asc())
        )
    ).all()
    return {"items": [_event_item(e) for e in rows]}


@router.post("/{ticket_id}/notes")
async def add_ticket_note(
    ticket_id: UUID,
    payload: NoteCreate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "tickets.write")
    ticket = await _get_ticket(db, ticket_id, ctx.tenant_id)
    event = await add_event(
        db,
        ticket=ticket,
        event_type="note",
        body=payload.body.strip(),
        actor_user_id=ctx.user_id,
        is_internal=True,
    )
    ticket.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(event)
    return _event_item(event)
