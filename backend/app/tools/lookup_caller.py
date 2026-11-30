"""Realtime tool: lookup_caller — find CRM contact/lead by mobile."""

from __future__ import annotations

import logging
import time
from typing import Any
from uuid import UUID

from app.config import Settings, get_settings
from app.crm.caller_profile import lookup_caller_profile
from app.crm.service import normalize_phone
from app.db.models.voice_call import VoiceCall
from app.db.session import AsyncSessionLocal

logger = logging.getLogger(__name__)

TOOL_SCHEMA: dict[str, Any] = {
    "type": "function",
    "name": "lookup_caller",
    "description": (
        "Look up whether this caller/callee is already registered using their mobile. "
        "Call this right after language is confirmed (or sooner) before collecting details. "
        "Returns known fields, missing fields, and prior enquiry topics."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "mobile": {
                "type": "string",
                "description": "Mobile to search (E.164). Omit to use the caller's number.",
            }
        },
        "required": [],
    },
}


async def run_lookup_caller(
    *,
    tenant_id: str,
    arguments: dict[str, Any],
    call_row_id: UUID | None = None,
    provider_call_id: str | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    _ = settings or get_settings()
    started = time.perf_counter()
    mobile = normalize_phone(str(arguments.get("mobile") or "").strip() or None)

    async with AsyncSessionLocal() as session:
        if not mobile and call_row_id:
            call = await session.get(VoiceCall, call_row_id)
            if call is not None and call.tenant_id == tenant_id:
                # Inbound: caller is from; outbound: customer is to
                if (call.direction or "inbound") == "outbound":
                    mobile = normalize_phone(call.to_e164)
                else:
                    mobile = normalize_phone(call.from_e164) or normalize_phone(
                        call.to_e164
                    )
        profile = await lookup_caller_profile(
            session, tenant_id=tenant_id, phone_e164=mobile
        )

    latency_ms = int((time.perf_counter() - started) * 1000)
    logger.info(
        "tool=lookup_caller tenant=%s registered=%s latency_ms=%s provider=%s",
        tenant_id,
        profile.get("registered"),
        latency_ms,
        provider_call_id,
    )
    return {
        "ok": True,
        "registered": profile.get("registered"),
        "mobile": profile.get("mobile"),
        "known": profile.get("known") or {},
        "missing": profile.get("missing") or [],
        "recent_topics": profile.get("recent_topics") or [],
        "contact": profile.get("contact"),
        "lead": profile.get("lead"),
        "guidance": profile.get("summary_for_agent"),
    }
