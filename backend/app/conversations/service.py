"""Platform conversation helpers (tenant-scoped)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.conversation import (
    Conversation,
    ConversationExternalRef,
    ConversationMessage,
    ConversationParticipant,
)


async def get_by_external_ref(
    session: AsyncSession,
    *,
    tenant_id: str,
    channel: str,
    external_type: str,
    external_id: UUID,
) -> Conversation | None:
    ref = await session.scalar(
        select(ConversationExternalRef).where(
            ConversationExternalRef.tenant_id == tenant_id,
            ConversationExternalRef.channel == channel,
            ConversationExternalRef.external_type == external_type,
            ConversationExternalRef.external_id == external_id,
        )
    )
    if ref is None:
        return None
    conv = await session.get(Conversation, ref.conversation_id)
    if conv is None or conv.tenant_id != tenant_id:
        return None
    return conv


async def get_or_create_for_external(
    session: AsyncSession,
    *,
    tenant_id: str,
    channel: str,
    external_type: str,
    external_id: UUID,
    status: str = "open",
    subject: str | None = None,
    assigned_agent_id: UUID | None = None,
    metadata: dict[str, Any] | None = None,
) -> Conversation:
    existing = await get_by_external_ref(
        session,
        tenant_id=tenant_id,
        channel=channel,
        external_type=external_type,
        external_id=external_id,
    )
    if existing is not None:
        if status:
            existing.status = status
        if subject is not None:
            existing.subject = subject
        if assigned_agent_id is not None:
            existing.assigned_agent_id = assigned_agent_id
        if metadata:
            existing.metadata_json = {**(existing.metadata_json or {}), **metadata}
        existing.last_activity_at = datetime.now(timezone.utc)
        await session.flush()
        return existing

    conv = Conversation(
        tenant_id=tenant_id,
        channel=channel,
        status=status,
        subject=subject,
        assigned_agent_id=assigned_agent_id,
        last_activity_at=datetime.now(timezone.utc),
        metadata_json=metadata,
    )
    session.add(conv)
    await session.flush()
    session.add(
        ConversationExternalRef(
            conversation_id=conv.id,
            tenant_id=tenant_id,
            channel=channel,
            external_type=external_type,
            external_id=external_id,
        )
    )
    await session.flush()
    return conv


async def ensure_participant(
    session: AsyncSession,
    *,
    conversation: Conversation,
    role: str,
    external_id: str | None = None,
    display_name: str | None = None,
) -> ConversationParticipant:
    stmt = select(ConversationParticipant).where(
        ConversationParticipant.conversation_id == conversation.id,
        ConversationParticipant.role == role,
    )
    if external_id is not None:
        stmt = stmt.where(ConversationParticipant.external_id == external_id)
    else:
        stmt = stmt.where(ConversationParticipant.external_id.is_(None))
    row = await session.scalar(stmt)
    if row is not None:
        if display_name and display_name != row.display_name:
            row.display_name = display_name
        return row
    row = ConversationParticipant(
        conversation_id=conversation.id,
        tenant_id=conversation.tenant_id,
        role=role,
        external_id=external_id,
        display_name=display_name,
    )
    session.add(row)
    await session.flush()
    return row


async def append_message(
    session: AsyncSession,
    *,
    conversation: Conversation,
    direction: str,
    sender_role: str,
    body: str | None,
    content_type: str = "text",
    channel_message_id: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> ConversationMessage:
    # Idempotent when channel_message_id is set
    if channel_message_id:
        existing = await session.scalar(
            select(ConversationMessage).where(
                ConversationMessage.conversation_id == conversation.id,
                ConversationMessage.channel_message_id == channel_message_id,
            )
        )
        if existing is not None:
            return existing

    msg = ConversationMessage(
        conversation_id=conversation.id,
        tenant_id=conversation.tenant_id,
        direction=direction,
        sender_role=sender_role,
        body=body,
        content_type=content_type or "text",
        channel_message_id=channel_message_id,
        metadata_json=metadata,
    )
    session.add(msg)
    conversation.last_activity_at = datetime.now(timezone.utc)
    if conversation.status == "closed":
        conversation.status = "open"
    await session.flush()
    return msg


async def touch_activity(
    session: AsyncSession,
    conversation: Conversation,
    *,
    status: str | None = None,
) -> None:
    conversation.last_activity_at = datetime.now(timezone.utc)
    if status is not None:
        conversation.status = status
    await session.flush()
