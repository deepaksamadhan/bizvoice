"""Channel-independent conversation APIs (M4 read + M11 inbox writes)."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import AuthContext, get_auth_context
from app.auth.rbac import require_permission
from app.config import Settings, get_settings
from app.conversations.reply import (
    reply_platform_conversation,
    sync_whatsapp_status_from_platform,
)
from app.db.models.conversation import (
    Conversation,
    ConversationExternalRef,
    ConversationMessage,
    ConversationParticipant,
)
from app.db.models.membership import Membership
from app.db.models.tenant import Tenant
from app.deps import get_db
from app.security.rate_limit import enforce_rate_limit

router = APIRouter(prefix="/v1/platform/conversations", tags=["platform-conversations"])


class ConversationUpdate(BaseModel):
    status: str | None = Field(default=None, max_length=32)
    subject: str | None = Field(default=None, max_length=255)
    assigned_user_id: UUID | None = None
    clear_assigned_user_id: bool = False


class ReplyRequest(BaseModel):
    body: str = Field(..., min_length=1)


class HandoverRequest(BaseModel):
    assigned_user_id: UUID | None = None
    subject: str | None = Field(default=None, max_length=255)
    note: str | None = None
    priority: str = Field(default="normal", max_length=16)


def _conv_item(
    c: Conversation,
    *,
    refs: list[ConversationExternalRef] | None = None,
    participants: list[ConversationParticipant] | None = None,
) -> dict:
    return {
        "id": str(c.id),
        "tenant_id": c.tenant_id,
        "channel": c.channel,
        "status": c.status,
        "subject": c.subject,
        "assigned_agent_id": (
            str(c.assigned_agent_id) if c.assigned_agent_id else None
        ),
        "assigned_user_id": (
            str(c.assigned_user_id) if c.assigned_user_id else None
        ),
        "contact_id": str(c.contact_id) if c.contact_id else None,
        "last_activity_at": (
            c.last_activity_at.isoformat() if c.last_activity_at else None
        ),
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "metadata": c.metadata_json,
        "support_ticket_id": (
            (c.metadata_json or {}).get("support_ticket_id")
            if isinstance(c.metadata_json, dict)
            else None
        ),
        "channel_refs": [
            {
                "channel": r.channel,
                "external_type": r.external_type,
                "external_id": str(r.external_id),
            }
            for r in (refs or [])
        ],
        "participants": [
            {
                "role": p.role,
                "display_name": p.display_name,
                "external_id": p.external_id,
            }
            for p in (participants or [])
        ],
    }


def _msg_item(m: ConversationMessage) -> dict:
    return {
        "id": str(m.id),
        "conversation_id": str(m.conversation_id),
        "direction": m.direction,
        "sender_role": m.sender_role,
        "body": m.body,
        "content_type": m.content_type,
        "channel_message_id": m.channel_message_id,
        "created_at": m.created_at.isoformat() if m.created_at else None,
        "metadata": m.metadata_json,
    }


async def _get_conversation(
    db: AsyncSession, conversation_id: UUID, tenant_id: str
) -> Conversation:
    row = await db.get(Conversation, conversation_id)
    if row is None or row.tenant_id != tenant_id:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return row


@router.get("")
async def list_platform_conversations(
    ctx: AuthContext = Depends(get_auth_context),
    channel: str | None = Query(default=None),
    status: str | None = Query(default=None),
    assigned_user_id: UUID | None = Query(default=None),
    unassigned: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "conversations.read")
    stmt = (
        select(Conversation)
        .where(Conversation.tenant_id == ctx.tenant_id)
        .order_by(
            Conversation.last_activity_at.desc().nullslast(),
            Conversation.created_at.desc(),
        )
        .limit(limit)
    )
    if channel:
        stmt = stmt.where(Conversation.channel == channel.strip().lower())
    if status:
        stmt = stmt.where(Conversation.status == status.strip().lower())
    if unassigned:
        stmt = stmt.where(Conversation.assigned_user_id.is_(None))
    elif assigned_user_id is not None:
        stmt = stmt.where(Conversation.assigned_user_id == assigned_user_id)
    rows = (await db.scalars(stmt)).all()
    return {"items": [_conv_item(c) for c in rows]}


@router.get("/{conversation_id}")
async def get_platform_conversation(
    conversation_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "conversations.read")
    row = await _get_conversation(db, conversation_id, ctx.tenant_id)
    refs = (
        await db.scalars(
            select(ConversationExternalRef).where(
                ConversationExternalRef.conversation_id == row.id
            )
        )
    ).all()
    participants = (
        await db.scalars(
            select(ConversationParticipant).where(
                ConversationParticipant.conversation_id == row.id
            )
        )
    ).all()
    return _conv_item(row, refs=list(refs), participants=list(participants))


@router.get("/{conversation_id}/messages")
async def list_platform_messages(
    conversation_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    limit: int = Query(default=200, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "conversations.read")
    row = await _get_conversation(db, conversation_id, ctx.tenant_id)
    messages = (
        await db.scalars(
            select(ConversationMessage)
            .where(
                ConversationMessage.conversation_id == row.id,
                ConversationMessage.tenant_id == ctx.tenant_id,
            )
            .order_by(ConversationMessage.created_at.asc())
            .limit(limit)
        )
    ).all()
    return {"items": [_msg_item(m) for m in messages]}


@router.patch("/{conversation_id}")
async def update_platform_conversation(
    conversation_id: UUID,
    payload: ConversationUpdate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "conversations.write")
    row = await _get_conversation(db, conversation_id, ctx.tenant_id)
    data = payload.model_dump(exclude_unset=True)
    clear_assignee = data.pop("clear_assigned_user_id", False)

    if "status" in data and data["status"]:
        status = str(data["status"]).strip().lower()
        if status not in {"open", "closed"}:
            raise HTTPException(status_code=400, detail="status must be open|closed")
        data["status"] = status

    if "subject" in data and data["subject"] is not None:
        data["subject"] = str(data["subject"]).strip() or None

    if clear_assignee:
        data["assigned_user_id"] = None
    elif "assigned_user_id" in data and data["assigned_user_id"] is not None:
        uid = data["assigned_user_id"]
        membership = await db.scalar(
            select(Membership).where(
                Membership.tenant_id == ctx.tenant_id,
                Membership.user_id == uid,
            )
        )
        if membership is None:
            raise HTTPException(
                status_code=400, detail="assigned_user_id is not a tenant member"
            )

    for key, value in data.items():
        setattr(row, key, value)
    row.last_activity_at = datetime.now(timezone.utc)
    if "status" in data:
        await sync_whatsapp_status_from_platform(db, conversation=row)
    await db.commit()
    await db.refresh(row)
    return _conv_item(row)


@router.post("/{conversation_id}/reply")
async def reply_to_platform_conversation(
    conversation_id: UUID,
    payload: ReplyRequest,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    await require_permission(ctx, db, "conversations.write")
    row = await _get_conversation(db, conversation_id, ctx.tenant_id)

    if row.channel == "whatsapp":
        await require_permission(ctx, db, "whatsapp.send")
        tenant = await db.get(Tenant, ctx.tenant_id)
        if tenant is None or not tenant.whatsapp_enabled:
            raise HTTPException(
                status_code=403, detail="WhatsApp is disabled for this tenant"
            )
        enforce_rate_limit(
            request,
            bucket="whatsapp.send",
            limit=max(1, settings.rate_limit_whatsapp_per_minute),
            window_sec=60.0,
        )

    result = await reply_platform_conversation(
        db, settings, conversation=row, body=payload.body
    )
    await db.commit()
    return result


@router.post("/{conversation_id}/handover")
async def handover_platform_conversation(
    conversation_id: UUID,
    payload: HandoverRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "conversations.write")
    await require_permission(ctx, db, "tickets.write")
    row = await _get_conversation(db, conversation_id, ctx.tenant_id)

    from app.support.service import handover_conversation
    from app.api.support_tickets import _ticket_item

    ticket = await handover_conversation(
        db,
        conversation=row,
        assigned_user_id=payload.assigned_user_id,
        subject=payload.subject,
        note=payload.note,
        actor_user_id=ctx.user_id,
        priority=payload.priority,
    )
    await db.commit()
    await db.refresh(ticket)
    await db.refresh(row)
    return {
        "ok": True,
        "ticket": _ticket_item(ticket),
        "conversation": _conv_item(row),
    }
