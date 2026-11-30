"""Conversation history APIs — JWT + X-BizVoice-Tenant AuthContext (M2.3)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import AuthContext, get_auth_context
from app.auth.rbac import require_permission
from app.db.models import WhatsAppConversation, WhatsAppMessage
from app.db.tenant_scope import apply_tenant_filter, get_for_tenant
from app.deps import get_db

router = APIRouter(prefix="/v1/conversations", tags=["conversations"])


@router.get("")
async def list_conversations(
    ctx: AuthContext = Depends(get_auth_context),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "whatsapp.read")
    stmt = apply_tenant_filter(
        select(WhatsAppConversation).order_by(
            WhatsAppConversation.last_message_at.desc().nullslast()
        ),
        WhatsAppConversation,
        ctx.tenant_id,
    )
    rows = (await db.scalars(stmt.limit(limit))).all()
    return {
        "items": [
            {
                "id": str(c.id),
                "tenant_id": c.tenant_id,
                "account_id": str(c.account_id),
                "customer_phone": c.customer_phone,
                "contact_name": c.contact_name,
                "status": c.status,
                "last_message_at": c.last_message_at.isoformat() if c.last_message_at else None,
            }
            for c in rows
        ]
    }


@router.get("/{conversation_id}/messages")
async def conversation_messages(
    conversation_id: uuid.UUID,
    ctx: AuthContext = Depends(get_auth_context),
    limit: int = Query(default=100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "whatsapp.read")
    conversation = await get_for_tenant(
        db, WhatsAppConversation, conversation_id, ctx.tenant_id
    )
    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")

    stmt = apply_tenant_filter(
        select(WhatsAppMessage)
        .where(WhatsAppMessage.conversation_id == conversation_id)
        .order_by(WhatsAppMessage.created_at.asc())
        .limit(limit),
        WhatsAppMessage,
        ctx.tenant_id,
    )
    rows = (await db.scalars(stmt)).all()

    return {
        "conversation": {
            "id": str(conversation.id),
            "tenant_id": conversation.tenant_id,
            "customer_phone": conversation.customer_phone,
            "contact_name": conversation.contact_name,
            "status": conversation.status,
        },
        "messages": [
            {
                "id": str(m.id),
                "direction": m.direction,
                "from_phone": m.from_phone,
                "to_phone": m.to_phone,
                "message_type": m.message_type,
                "body": m.body,
                "status": m.status,
                "wa_message_id": m.wa_message_id,
                "created_at": m.created_at.isoformat() if m.created_at else None,
            }
            for m in rows
        ],
    }
