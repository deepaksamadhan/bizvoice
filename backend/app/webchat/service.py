"""Website chat session + platform conversation helpers."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.conversations.service import (
    append_message,
    ensure_participant,
    get_or_create_for_external,
)
from app.db.models.conversation import Conversation, ConversationMessage
from app.db.models.website_chat import WebsiteChatSession, WebsiteChatWidget
from app.webchat.keys import (
    generate_session_token,
    generate_widget_key,
    hash_secret,
    parse_widget_key_prefix,
    verify_secret,
)

EXT_WEBCHAT_SESSION = "website_chat_session"


def origin_allowed(widget: WebsiteChatWidget, origin: str | None) -> bool:
    allowed = widget.allowed_origins
    if not allowed:
        return True
    if not origin:
        return False
    origin_norm = origin.strip().rstrip("/")
    for item in allowed:
        if str(item).strip().rstrip("/") == origin_norm:
            return True
    return False


async def resolve_widget_by_key(
    session: AsyncSession,
    settings: Settings,
    *,
    raw_key: str,
) -> WebsiteChatWidget:
    prefix = parse_widget_key_prefix(raw_key)
    if not prefix:
        raise HTTPException(status_code=401, detail="Invalid widget key")
    widget = await session.scalar(
        select(WebsiteChatWidget).where(WebsiteChatWidget.key_prefix == prefix)
    )
    if widget is None or not widget.enabled:
        raise HTTPException(status_code=401, detail="Invalid widget key")
    if not verify_secret(raw_key, widget.key_hash, settings):
        raise HTTPException(status_code=401, detail="Invalid widget key")
    return widget


async def create_session(
    session: AsyncSession,
    settings: Settings,
    *,
    widget: WebsiteChatWidget,
    visitor_name: str | None = None,
    visitor_email: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> tuple[WebsiteChatSession, str, Conversation]:
    token = generate_session_token()
    row = WebsiteChatSession(
        tenant_id=widget.tenant_id,
        widget_id=widget.id,
        token_hash=hash_secret(token, settings),
        visitor_name=(visitor_name or "").strip() or None,
        visitor_email=(visitor_email or "").strip().lower() or None,
        metadata_json=metadata,
        last_seen_at=datetime.now(timezone.utc),
    )
    session.add(row)
    await session.flush()

    subject = row.visitor_name or "Website visitor"
    conv = await get_or_create_for_external(
        session,
        tenant_id=widget.tenant_id,
        channel="website",
        external_type=EXT_WEBCHAT_SESSION,
        external_id=row.id,
        status="open",
        subject=subject,
        metadata={
            "widget_id": str(widget.id),
            "visitor_email": row.visitor_email,
            "visitor_name": row.visitor_name,
        },
    )
    await ensure_participant(
        session,
        conversation=conv,
        role="customer",
        external_id=row.visitor_email or str(row.id),
        display_name=row.visitor_name,
    )
    row.platform_conversation_id = conv.id
    await session.flush()
    return row, token, conv


async def authenticate_session(
    session: AsyncSession,
    settings: Settings,
    *,
    session_id: UUID,
    raw_token: str,
) -> tuple[WebsiteChatSession, Conversation]:
    row = await session.get(WebsiteChatSession, session_id)
    if row is None:
        raise HTTPException(status_code=401, detail="Invalid session")
    if not verify_secret(raw_token, row.token_hash, settings):
        raise HTTPException(status_code=401, detail="Invalid session")
    if row.platform_conversation_id is None:
        raise HTTPException(status_code=409, detail="Session has no conversation")
    conv = await session.get(Conversation, row.platform_conversation_id)
    if conv is None or conv.tenant_id != row.tenant_id:
        raise HTTPException(status_code=409, detail="Session conversation missing")
    row.last_seen_at = datetime.now(timezone.utc)
    await session.flush()
    return row, conv


async def post_visitor_message(
    session: AsyncSession,
    *,
    conversation: Conversation,
    body: str,
) -> ConversationMessage:
    text = (body or "").strip()
    if not text:
        raise HTTPException(status_code=422, detail="body is required")
    return await append_message(
        session,
        conversation=conversation,
        direction="inbound",
        sender_role="customer",
        body=text,
        content_type="text",
    )


async def list_session_messages(
    session: AsyncSession,
    *,
    conversation: Conversation,
    since: datetime | None = None,
    limit: int = 100,
) -> list[ConversationMessage]:
    stmt = (
        select(ConversationMessage)
        .where(
            ConversationMessage.conversation_id == conversation.id,
            ConversationMessage.tenant_id == conversation.tenant_id,
        )
        .order_by(ConversationMessage.created_at.asc())
        .limit(limit)
    )
    if since is not None:
        stmt = stmt.where(ConversationMessage.created_at > since)
    return list((await session.scalars(stmt)).all())


def mint_widget_key(settings: Settings, *, env: str = "live"):
    return generate_widget_key(env=env, settings=settings)
