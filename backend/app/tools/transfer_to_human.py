"""Realtime tool: transfer_to_human."""

from __future__ import annotations

import logging
import time
from typing import Any
from uuid import UUID

from app.config import Settings, get_settings
from app.voice.transfer import transfer_call_to_human

logger = logging.getLogger(__name__)

TOOL_SCHEMA: dict[str, Any] = {
    "type": "function",
    "name": "transfer_to_human",
    "description": (
        "Transfer the live call to a human agent when the caller asks for a person, "
        "or when you cannot answer confidently."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "reason": {
                "type": "string",
                "description": "Short reason for the transfer",
            }
        },
        "required": ["reason"],
    },
}


async def run_transfer_to_human(
    *,
    provider_call_id: str,
    call_row_id: UUID | None,
    tenant_id: str,
    reason: str,
    settings: Settings | None = None,
) -> dict[str, Any]:
    cfg = settings or get_settings()
    started = time.perf_counter()
    result = await transfer_call_to_human(
        settings=cfg,
        provider_call_id=provider_call_id,
        call_row_id=call_row_id,
        tenant_id=tenant_id,
        reason=reason,
    )
    latency_ms = int((time.perf_counter() - started) * 1000)
    logger.info(
        "tool=transfer_to_human tenant=%s ok=%s latency_ms=%s",
        tenant_id,
        result.get("ok"),
        latency_ms,
    )
    return result
