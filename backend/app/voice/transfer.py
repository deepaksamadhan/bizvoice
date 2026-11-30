"""Warm / REFER transfer to a human via OpenAI Realtime refer API."""

from __future__ import annotations

import logging
from typing import Any
from uuid import UUID

from sqlalchemy import select

from app.config import Settings
from app.db.models import Tenant, VoiceCall
from app.db.session import AsyncSessionLocal
from app.integrations.openai_client import refer_realtime_call

logger = logging.getLogger(__name__)


def _normalize_tel(target: str) -> str:
    raw = (target or "").strip()
    if raw.lower().startswith("tel:"):
        return raw
    digits = "".join(ch for ch in raw if ch.isdigit() or ch == "+")
    if digits and not digits.startswith("+"):
        digits = f"+{digits}"
    return f"tel:{digits}" if digits else raw


async def transfer_call_to_human(
    *,
    settings: Settings,
    provider_call_id: str,
    call_row_id: UUID | None,
    tenant_id: str,
    reason: str,
    target: str | None = None,
) -> dict[str, Any]:
    async with AsyncSessionLocal() as session:
        tenant = await session.get(Tenant, tenant_id)
        transfer_target = (
            (target or "").strip()
            or (tenant.transfer_target if tenant else None)
            or (settings.transfer_target or "").strip()
        )
        call: VoiceCall | None = None
        if call_row_id:
            call = await session.get(VoiceCall, call_row_id)
        if call is None and provider_call_id:
            call = await session.scalar(
                select(VoiceCall).where(VoiceCall.provider_call_id == provider_call_id)
            )

        if not transfer_target:
            return {
                "ok": False,
                "error": "No transfer_target configured for this tenant",
            }

        tel_uri = _normalize_tel(transfer_target)
        try:
            await refer_realtime_call(settings, provider_call_id, target_uri=tel_uri)
        except Exception as exc:
            logger.exception(
                "REFER failed call_id=%s target=%s", provider_call_id, tel_uri
            )
            return {"ok": False, "error": str(exc)[:300], "target": tel_uri}

        if call is not None:
            call.transfer_requested = True
            meta = dict(call.metadata_json or {})
            meta["transfer_reason"] = (reason or "")[:500]
            meta["transfer_target"] = tel_uri
            call.metadata_json = meta
            await session.commit()

        return {
            "ok": True,
            "target": tel_uri,
            "reason": reason,
            "mode": "refer",
        }
