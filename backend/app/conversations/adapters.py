"""Dual-write adapters: channel tables → platform conversation engine."""

from __future__ import annotations

import logging
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.conversations.service import (
    append_message,
    ensure_participant,
    get_or_create_for_external,
    touch_activity,
)
from app.crm.service import append_activity, link_conversation_contact
from app.db.models.voice_call import VoiceCall
from app.db.models.whatsapp_conversation import WhatsAppConversation
from app.db.models.whatsapp_message import WhatsAppMessage

logger = logging.getLogger(__name__)

EXT_WA_CONVERSATION = "whatsapp_conversation"
EXT_VOICE_CALL = "voice_call"


async def sync_whatsapp_message(
    session: AsyncSession,
    *,
    wa_conversation: WhatsAppConversation,
    wa_message: WhatsAppMessage,
) -> None:
    """Upsert platform conversation for a WA thread and append the message."""
    try:
        conv = await get_or_create_for_external(
            session,
            tenant_id=wa_conversation.tenant_id,
            channel="whatsapp",
            external_type=EXT_WA_CONVERSATION,
            external_id=wa_conversation.id,
            status=wa_conversation.status or "open",
            subject=wa_conversation.contact_name or wa_conversation.customer_phone,
            metadata={
                "whatsapp_account_id": str(wa_conversation.account_id),
                "customer_phone": wa_conversation.customer_phone,
            },
        )
        await ensure_participant(
            session,
            conversation=conv,
            role="customer",
            external_id=wa_conversation.customer_phone,
            display_name=wa_conversation.contact_name,
        )
        contact = await link_conversation_contact(
            session,
            conversation=conv,
            phone_e164=wa_conversation.customer_phone,
            display_name=wa_conversation.contact_name,
            source="whatsapp",
        )
        direction = wa_message.direction or "inbound"
        sender_role = "customer" if direction == "inbound" else "agent"
        msg = await append_message(
            session,
            conversation=conv,
            direction=direction,
            sender_role=sender_role,
            body=wa_message.body,
            content_type=wa_message.message_type or "text",
            channel_message_id=(
                wa_message.wa_message_id or f"wa-row:{wa_message.id}"
            ),
            metadata={
                "whatsapp_message_id": str(wa_message.id),
                "status": wa_message.status,
            },
        )
        if contact is not None:
            from sqlalchemy import select

            from app.db.models.crm_activity import CrmActivity

            prior = await session.scalar(
                select(CrmActivity.id).where(
                    CrmActivity.tenant_id == wa_conversation.tenant_id,
                    CrmActivity.source_type == "whatsapp_message",
                    CrmActivity.source_id == str(wa_message.id),
                )
            )
            if prior is None:
                await append_activity(
                    session,
                    tenant_id=wa_conversation.tenant_id,
                    contact_id=contact.id,
                    company_id=contact.company_id,
                    activity_type="message",
                    subject=f"WhatsApp {direction}",
                    body=wa_message.body,
                    source_type="whatsapp_message",
                    source_id=str(wa_message.id),
                    metadata={
                        "conversation_id": str(conv.id),
                        "message_id": str(msg.id),
                    },
                )
    except Exception:
        logger.exception(
            "Platform dual-write failed for WhatsApp message id=%s",
            getattr(wa_message, "id", None),
        )
        raise


async def sync_voice_call(
    session: AsyncSession,
    *,
    call: VoiceCall,
    assigned_agent_id: UUID | None = None,
) -> None:
    """Upsert platform conversation for a voice call."""
    try:
        customer = call.from_e164 if call.direction == "inbound" else call.to_e164
        subject = customer or call.provider_call_id
        conv = await get_or_create_for_external(
            session,
            tenant_id=call.tenant_id,
            channel="voice",
            external_type=EXT_VOICE_CALL,
            external_id=call.id,
            status="open" if call.status in {"ringing", "active", "queued"} else "closed",
            subject=subject,
            assigned_agent_id=assigned_agent_id,
            metadata={
                "provider_call_id": call.provider_call_id,
                "direction": call.direction,
                "from_e164": call.from_e164,
                "to_e164": call.to_e164,
                "voice_status": call.status,
            },
        )
        if customer:
            await ensure_participant(
                session,
                conversation=conv,
                role="customer",
                external_id=customer,
            )
            contact = await link_conversation_contact(
                session,
                conversation=conv,
                phone_e164=customer,
                source="voice",
            )
            if contact is not None and call.status in {
                "completed",
                "failed",
                "busy",
                "no-answer",
                "canceled",
            }:
                await append_activity(
                    session,
                    tenant_id=call.tenant_id,
                    contact_id=contact.id,
                    company_id=contact.company_id,
                    activity_type="call",
                    subject=f"Voice {call.direction or 'call'} · {call.status}",
                    body=None,
                    source_type="voice_call",
                    source_id=str(call.id),
                    metadata={"conversation_id": str(conv.id)},
                )
    except Exception:
        logger.exception(
            "Platform dual-write failed for voice call id=%s", call.id
        )
        raise


async def sync_voice_transcript(
    session: AsyncSession,
    *,
    call_id: UUID,
    tenant_id: str,
    role: str,
    text: str,
    voice_message_id: UUID | None = None,
) -> None:
    """Append a transcript line onto the platform conversation for a voice call."""
    try:
        conv = await get_or_create_for_external(
            session,
            tenant_id=tenant_id,
            channel="voice",
            external_type=EXT_VOICE_CALL,
            external_id=call_id,
            status="open",
        )
        if role == "user":
            direction, sender_role = "inbound", "customer"
        elif role == "assistant":
            direction, sender_role = "outbound", "assistant"
        else:
            direction, sender_role = "system", "tool"
        channel_message_id = (
            f"voice-msg:{voice_message_id}" if voice_message_id else None
        )
        await append_message(
            session,
            conversation=conv,
            direction=direction,
            sender_role=sender_role,
            body=text,
            content_type="text",
            channel_message_id=channel_message_id,
            metadata={"voice_role": role},
        )
    except Exception:
        logger.exception(
            "Platform dual-write failed for voice transcript call_id=%s", call_id
        )
        raise


async def close_voice_conversation(
    session: AsyncSession,
    *,
    call: VoiceCall,
) -> None:
    try:
        conv = await get_or_create_for_external(
            session,
            tenant_id=call.tenant_id,
            channel="voice",
            external_type=EXT_VOICE_CALL,
            external_id=call.id,
            status="closed",
            metadata={"voice_status": call.status, "summary": call.summary},
        )
        await touch_activity(session, conv, status="closed")
    except Exception:
        logger.exception(
            "Platform close failed for voice call id=%s", call.id
        )
        raise
