"""Channel-routed reply from platform conversation (M11)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bizchat.conversations import get_or_create_conversation
from app.config import Settings
from app.conversations.adapters import EXT_WA_CONVERSATION, sync_whatsapp_message
from app.conversations.service import append_message
from app.db.models.conversation import Conversation, ConversationExternalRef
from app.db.models.whatsapp_account import WhatsAppAccount
from app.db.models.whatsapp_conversation import WhatsAppConversation
from app.db.models.whatsapp_message import WhatsAppMessage
from app.integrations.whatsapp_client import (
    WhatsAppAPIError,
    WhatsAppConfigError,
    send_text_message,
)
from app.integrations.whatsapp_credentials import resolve_tenant_whatsapp_credentials
from app.integrations.whatsapp_redact import public_send_result, sanitize_meta_error_detail


def _digits(value: str) -> str:
    return "".join(ch for ch in value if ch.isdigit())


async def reply_platform_conversation(
    session: AsyncSession,
    settings: Settings,
    *,
    conversation: Conversation,
    body: str,
) -> dict[str, Any]:
    text = (body or "").strip()
    if not text:
        raise HTTPException(status_code=422, detail="body is required")

    channel = (conversation.channel or "").strip().lower()
    if channel == "whatsapp":
        return await _reply_whatsapp(
            session, settings, conversation=conversation, body=text
        )
    if channel == "website":
        return await _reply_website(session, conversation=conversation, body=text)
    if channel == "voice":
        raise HTTPException(
            status_code=422,
            detail="Voice threads are read-only in Unified Inbox; use Calls for ops",
        )
    raise HTTPException(
        status_code=422, detail=f"Reply not supported for channel={channel!r}"
    )


async def _reply_website(
    session: AsyncSession,
    *,
    conversation: Conversation,
    body: str,
) -> dict[str, Any]:
    msg = await append_message(
        session,
        conversation=conversation,
        direction="outbound",
        sender_role="agent",
        body=body,
        content_type="text",
    )
    return {
        "ok": True,
        "channel": "website",
        "conversation_id": str(conversation.id),
        "message_id": str(msg.id),
    }


async def _resolve_wa_phone(
    session: AsyncSession, conversation: Conversation
) -> tuple[str, WhatsAppConversation | None]:
    meta = conversation.metadata_json or {}
    phone = meta.get("customer_phone")
    if phone:
        return _digits(str(phone)), None

    ref = await session.scalar(
        select(ConversationExternalRef).where(
            ConversationExternalRef.conversation_id == conversation.id,
            ConversationExternalRef.channel == "whatsapp",
            ConversationExternalRef.external_type == EXT_WA_CONVERSATION,
        )
    )
    if ref is not None:
        wa = await session.get(WhatsAppConversation, ref.external_id)
        if wa is not None and wa.tenant_id == conversation.tenant_id:
            return _digits(wa.customer_phone), wa

    raise HTTPException(
        status_code=422,
        detail="Cannot resolve WhatsApp customer phone for this conversation",
    )


async def _reply_whatsapp(
    session: AsyncSession,
    settings: Settings,
    *,
    conversation: Conversation,
    body: str,
) -> dict[str, Any]:
    to_digits, wa_existing = await _resolve_wa_phone(session, conversation)
    if not to_digits:
        raise HTTPException(status_code=422, detail="Customer phone is empty")

    try:
        creds = await resolve_tenant_whatsapp_credentials(
            session, tenant_id=conversation.tenant_id, settings=settings
        )
        result = await send_text_message(
            settings,
            to=to_digits,
            body=body,
            access_token=creds.access_token,
            phone_number_id=creds.phone_number_id,
        )
    except WhatsAppConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except WhatsAppAPIError as exc:
        status = 502 if exc.status_code in {401, 403} else exc.status_code
        raise HTTPException(
            status_code=status, detail=sanitize_meta_error_detail(exc.body)
        ) from exc

    wa_message_id = (result.get("messages") or [{}])[0].get("id")
    account = await session.get(WhatsAppAccount, creds.account_id)
    from_phone = (
        (account.display_phone_number if account else None)
        or creds.phone_number_id
        or "unknown"
    )
    safe_result = public_send_result(result)

    if wa_existing is not None:
        wa_conv = wa_existing
    else:
        wa_conv = await get_or_create_conversation(
            session,
            tenant_id=conversation.tenant_id,
            account_id=creds.account_id,
            customer_phone=to_digits,
            contact_name=conversation.subject,
        )

    outbound = WhatsAppMessage(
        tenant_id=conversation.tenant_id,
        account_id=creds.account_id,
        conversation_id=wa_conv.id,
        direction="outbound",
        wa_message_id=wa_message_id,
        from_phone=_digits(from_phone) or from_phone,
        to_phone=to_digits,
        message_type="text",
        body=body,
        status="sent",
        phone_number_id=creds.phone_number_id,
        raw_payload={"prepared_by": "unified_inbox_reply", "result": safe_result},
    )
    session.add(outbound)
    await session.flush()
    await sync_whatsapp_message(
        session, wa_conversation=wa_conv, wa_message=outbound
    )
    await session.flush()
    return {
        "ok": True,
        "channel": "whatsapp",
        "conversation_id": str(conversation.id),
        "whatsapp_conversation_id": str(wa_conv.id),
        "message_id": str(outbound.id),
        "result": safe_result,
    }


async def sync_whatsapp_status_from_platform(
    session: AsyncSession,
    *,
    conversation: Conversation,
) -> None:
    """Best-effort mirror platform status onto WhatsApp conversation row."""
    if conversation.channel != "whatsapp":
        return
    ref = await session.scalar(
        select(ConversationExternalRef).where(
            ConversationExternalRef.conversation_id == conversation.id,
            ConversationExternalRef.channel == "whatsapp",
            ConversationExternalRef.external_type == EXT_WA_CONVERSATION,
        )
    )
    if ref is None:
        return
    wa = await session.get(WhatsAppConversation, ref.external_id)
    if wa is None or wa.tenant_id != conversation.tenant_id:
        return
    wa.status = conversation.status
    await session.flush()
