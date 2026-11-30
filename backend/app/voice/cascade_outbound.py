"""Economy cascade outbound via Vobiz Call API → Answer URL → Stream WS."""

from __future__ import annotations

import logging
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy.orm.attributes import flag_modified

from app.config import Settings
from app.db.models.voice_call import VoiceCall
from app.db.session import AsyncSessionLocal
from app.integrations.vobiz_calls import create_outbound_call
from app.conversations.adapters import sync_voice_call
from app.voice.engines import ENGINE_ECONOMY

logger = logging.getLogger(__name__)


def _digits(raw: str | None) -> str:
    return "".join(ch for ch in str(raw or "") if ch.isdigit())


async def place_cascade_outbound(
    settings: Settings,
    *,
    tenant_id: str,
    to_e164: str,
    metadata: dict[str, Any] | None = None,
    time_limit_sec: int = 600,
) -> dict[str, Any]:
    """
    Create a voice_call row, dial via Vobiz Call API with Answer URL that
    returns Stream XML for this ``vcid``.
    """
    public = (getattr(settings, "public_base_url", None) or "").strip().rstrip("/")
    if not public:
        raise ValueError(
            "PUBLIC_BASE_URL required for Economy Stream outbound (Answer + WSS)"
        )
    to_digits = _digits(to_e164)
    if not to_digits:
        raise ValueError("Invalid destination number")
    from_digits = _digits(settings.vobiz_phone_number)
    if not from_digits:
        raise ValueError("VOBIZ_PHONE_NUMBER required for Economy Stream outbound")

    meta = dict(metadata or {})
    meta.setdefault("openai_api", "cascade")
    meta.setdefault("voice_engine", ENGINE_ECONOMY)
    meta.setdefault("cascade_phase", 2)
    meta.setdefault("answer_source", "vobiz_stream")
    meta.setdefault("outbound_transport", "vobiz_stream")
    meta["cascade_asr_model"] = getattr(settings, "openai_cascade_asr_model", None)
    meta["cascade_tts_model"] = getattr(settings, "openai_cascade_tts_model", None)
    meta["cascade_llm_model"] = settings.openai_responses_model

    # Placeholder until Vobiz returns request_uuid
    pending_id = f"cascade-out-{uuid4()}"
    async with AsyncSessionLocal() as session:
        call = VoiceCall(
            tenant_id=tenant_id,
            provider_call_id=pending_id,
            direction="outbound",
            from_e164=from_digits,
            to_e164=to_digits,
            status="queued",
            transfer_requested=False,
            metadata_json=meta,
        )
        session.add(call)
        await session.flush()
        await sync_voice_call(session, call=call)
        await session.commit()
        await session.refresh(call)
        call_row_id: UUID = call.id

    answer_url = f"{public}/webhooks/vobiz/answer?vcid={call_row_id}"
    hangup_url = f"{public}/webhooks/vobiz"
    try:
        fired = await create_outbound_call(
            settings,
            to_e164=to_digits,
            from_e164=from_digits,
            answer_url=answer_url,
            hangup_url=hangup_url,
            time_limit_sec=time_limit_sec,
        )
    except Exception:
        async with AsyncSessionLocal() as session:
            row = await session.get(VoiceCall, call_row_id)
            if row is not None:
                row.status = "failed"
                m = dict(row.metadata_json or {})
                m["error"] = "vobiz_call_api_failed"
                row.metadata_json = m
                flag_modified(row, "metadata_json")
                await session.commit()
        raise

    request_uuid = (fired.get("request_uuid") or "").strip() or pending_id
    async with AsyncSessionLocal() as session:
        row = await session.get(VoiceCall, call_row_id)
        if row is not None:
            row.provider_call_id = request_uuid
            row.status = "ringing"
            m = dict(row.metadata_json or {})
            m["vobiz_call_uuid"] = request_uuid
            m["vobiz_call_api"] = fired.get("raw")
            row.metadata_json = m
            flag_modified(row, "metadata_json")
            await sync_voice_call(session, call=row)
            await session.commit()

    logger.info(
        "Cascade outbound placed vcid=%s request_uuid=%s to=%s",
        call_row_id,
        request_uuid,
        to_digits,
    )
    return {
        "id": str(call_row_id),
        "status": "ringing",
        "call_row_id": call_row_id,
        "provider_ref": request_uuid,
        "answer_url": answer_url,
        "from_e164": from_digits,
        "to_e164": to_digits,
        "to": to_digits,
        "from": from_digits,
    }
