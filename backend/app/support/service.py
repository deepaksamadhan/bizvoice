"""Support ticket + conversation handover helpers."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.crm.service import append_activity
from app.db.models.conversation import Conversation
from app.db.models.membership import Membership
from app.db.models.support_ticket import SupportTicket, SupportTicketEvent

TICKET_STATUSES = frozenset({"open", "pending", "resolved", "closed"})
TICKET_PRIORITIES = frozenset({"low", "normal", "high"})


async def next_ticket_number(session: AsyncSession, *, tenant_id: str) -> int:
    current = await session.scalar(
        select(func.coalesce(func.max(SupportTicket.number), 0)).where(
            SupportTicket.tenant_id == tenant_id
        )
    )
    return int(current or 0) + 1


async def ensure_member(
    session: AsyncSession, *, tenant_id: str, user_id: UUID
) -> None:
    membership = await session.scalar(
        select(Membership).where(
            Membership.tenant_id == tenant_id,
            Membership.user_id == user_id,
        )
    )
    if membership is None:
        raise HTTPException(
            status_code=400, detail="assigned_user_id is not a tenant member"
        )


async def add_event(
    session: AsyncSession,
    *,
    ticket: SupportTicket,
    event_type: str,
    body: str | None = None,
    actor_user_id: UUID | None = None,
    is_internal: bool = True,
    metadata: dict[str, Any] | None = None,
) -> SupportTicketEvent:
    row = SupportTicketEvent(
        tenant_id=ticket.tenant_id,
        ticket_id=ticket.id,
        event_type=event_type,
        body=body,
        is_internal=is_internal,
        actor_user_id=actor_user_id,
        metadata_json=metadata,
    )
    session.add(row)
    await session.flush()
    return row


async def create_ticket(
    session: AsyncSession,
    *,
    tenant_id: str,
    subject: str,
    description: str | None = None,
    status: str = "open",
    priority: str = "normal",
    source_channel: str | None = None,
    conversation_id: UUID | None = None,
    contact_id: UUID | None = None,
    assigned_user_id: UUID | None = None,
    created_by_user_id: UUID | None = None,
    metadata: dict[str, Any] | None = None,
) -> SupportTicket:
    status_n = (status or "open").strip().lower()
    priority_n = (priority or "normal").strip().lower()
    if status_n not in TICKET_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid ticket status")
    if priority_n not in TICKET_PRIORITIES:
        raise HTTPException(status_code=400, detail="Invalid ticket priority")
    if assigned_user_id is not None:
        await ensure_member(session, tenant_id=tenant_id, user_id=assigned_user_id)

    number = await next_ticket_number(session, tenant_id=tenant_id)
    ticket = SupportTicket(
        tenant_id=tenant_id,
        number=number,
        subject=subject.strip(),
        description=description,
        status=status_n,
        priority=priority_n,
        source_channel=source_channel,
        conversation_id=conversation_id,
        contact_id=contact_id,
        assigned_user_id=assigned_user_id,
        created_by_user_id=created_by_user_id,
        metadata_json=metadata,
        resolved_at=(
            datetime.now(timezone.utc)
            if status_n in {"resolved", "closed"}
            else None
        ),
    )
    session.add(ticket)
    await session.flush()
    await add_event(
        session,
        ticket=ticket,
        event_type="created",
        body=description,
        actor_user_id=created_by_user_id,
        metadata={"status": status_n, "priority": priority_n},
    )
    if assigned_user_id is not None:
        await add_event(
            session,
            ticket=ticket,
            event_type="assigned",
            actor_user_id=created_by_user_id,
            metadata={"assigned_user_id": str(assigned_user_id)},
        )
    if contact_id is not None:
        await append_activity(
            session,
            tenant_id=tenant_id,
            contact_id=contact_id,
            activity_type="system",
            subject=f"Ticket #{number} created",
            body=subject,
            source_type="support_ticket",
            source_id=str(ticket.id),
        )
    from app.workflows.service import dispatch_trigger

    await dispatch_trigger(
        session,
        tenant_id=tenant_id,
        trigger_type="ticket.created",
        payload={
            "ticket_id": str(ticket.id),
            "number": ticket.number,
            "subject": ticket.subject,
            "conversation_id": str(conversation_id) if conversation_id else None,
            "contact_id": str(contact_id) if contact_id else None,
            "assigned_user_id": str(assigned_user_id) if assigned_user_id else None,
        },
    )
    return ticket


async def handover_conversation(
    session: AsyncSession,
    *,
    conversation: Conversation,
    assigned_user_id: UUID | None,
    subject: str | None = None,
    note: str | None = None,
    actor_user_id: UUID | None = None,
    priority: str = "normal",
) -> SupportTicket:
    if assigned_user_id is not None:
        await ensure_member(
            session, tenant_id=conversation.tenant_id, user_id=assigned_user_id
        )

    ticket_subject = (subject or conversation.subject or "Handover").strip()
    ticket = await create_ticket(
        session,
        tenant_id=conversation.tenant_id,
        subject=ticket_subject,
        description=note,
        status="open",
        priority=priority,
        source_channel=conversation.channel,
        conversation_id=conversation.id,
        contact_id=conversation.contact_id,
        assigned_user_id=assigned_user_id,
        created_by_user_id=actor_user_id,
        metadata={"handover": True},
    )
    await add_event(
        session,
        ticket=ticket,
        event_type="handover",
        body=note,
        actor_user_id=actor_user_id,
        metadata={
            "conversation_id": str(conversation.id),
            "channel": conversation.channel,
        },
    )
    if note and note.strip():
        await add_event(
            session,
            ticket=ticket,
            event_type="note",
            body=note.strip(),
            actor_user_id=actor_user_id,
            is_internal=True,
        )

    conversation.assigned_user_id = assigned_user_id
    conversation.last_activity_at = datetime.now(timezone.utc)
    meta = dict(conversation.metadata_json or {})
    meta["support_ticket_id"] = str(ticket.id)
    meta["support_ticket_number"] = ticket.number
    conversation.metadata_json = meta
    await session.flush()
    from app.workflows.service import dispatch_trigger

    await dispatch_trigger(
        session,
        tenant_id=conversation.tenant_id,
        trigger_type="conversation.handover",
        payload={
            "conversation_id": str(conversation.id),
            "ticket_id": str(ticket.id),
            "assigned_user_id": str(assigned_user_id) if assigned_user_id else None,
            "channel": conversation.channel,
        },
    )
    return ticket
