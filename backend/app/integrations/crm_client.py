"""CRM notify helpers — route through Integration Engine (M5).

Preserves legacy fallback via tenant.crm_webhook_url / CRM_BASE_URL when no
integration_connection is configured.
"""

from __future__ import annotations

import logging
from typing import Any

from app.config import Settings
from app.db.session import AsyncSessionLocal
from app.integrations.engine import (
    ACTION_CRM_LEAD_SYNC,
    ACTION_VOICE_CALL_COMPLETED,
    ACTION_WHATSAPP_MESSAGE,
    dispatch_action,
)

logger = logging.getLogger(__name__)


async def notify_whatsapp_message(
    settings: Settings,
    *,
    tenant_id: str,
    customer_phone: str,
    direction: str,
    body: str | None,
    conversation_id: str | None = None,
    crm_webhook_url: str | None = None,
) -> dict[str, Any] | None:
    """
    Notify external CRM that a WhatsApp message was stored.

    ``crm_webhook_url`` is accepted for call-site compatibility but ignored —
    dispatch uses the Integration Engine (connection row or tenant/settings fallback).
    """
    _ = crm_webhook_url
    payload = {
        "tenant_id": tenant_id,
        "customer_phone": customer_phone,
        "direction": direction,
        "body": body,
        "conversation_id": conversation_id,
        "channel": "whatsapp",
    }
    async with AsyncSessionLocal() as session:
        result = await dispatch_action(
            session,
            settings,
            tenant_id=tenant_id,
            action_key=ACTION_WHATSAPP_MESSAGE,
            payload=payload,
            timeout=10.0,
        )
    if result.get("status") == "skipped":
        return None
    if not result.get("ok"):
        return None
    return result.get("result") or {"ok": True}


async def notify_call_completed(
    settings: Settings,
    *,
    tenant_id: str,
    voice_call_id: str,
    direction: str,
    from_e164: str | None,
    to_e164: str | None,
    started_at: str | None,
    ended_at: str | None,
    duration_sec: int | None,
    summary: str | None,
    transcript: list[dict[str, Any]],
    metadata: dict[str, Any] | None = None,
    crm_webhook_url: str | None = None,
) -> dict[str, Any] | None:
    """Notify CRM that a voice call finished (via Integration Engine)."""
    _ = crm_webhook_url
    payload = {
        "tenant_id": tenant_id,
        "voice_call_id": voice_call_id,
        "direction": direction,
        "from": from_e164,
        "to": to_e164,
        "started_at": started_at,
        "ended_at": ended_at,
        "duration_sec": duration_sec,
        "summary": summary,
        "transcript": transcript,
        "metadata": metadata or {},
    }
    async with AsyncSessionLocal() as session:
        result = await dispatch_action(
            session,
            settings,
            tenant_id=tenant_id,
            action_key=ACTION_VOICE_CALL_COMPLETED,
            payload=payload,
            timeout=15.0,
        )
    if result.get("status") == "skipped":
        return None
    if not result.get("ok"):
        return None
    return result.get("result") or {"ok": True}


async def notify_lead_created(
    settings: Settings,
    *,
    tenant_id: str,
    payload: dict[str, Any],
) -> dict[str, Any] | None:
    """Push a newly captured voice lead to external CRM (crm.lead_sync)."""
    body = dict(payload)
    body.setdefault("channel", "voice")
    async with AsyncSessionLocal() as session:
        result = await dispatch_action(
            session,
            settings,
            tenant_id=tenant_id,
            action_key=ACTION_CRM_LEAD_SYNC,
            payload=body,
            timeout=15.0,
        )
    if result.get("status") == "skipped":
        return None
    if not result.get("ok"):
        return None
    return result.get("result") or {"ok": True}
