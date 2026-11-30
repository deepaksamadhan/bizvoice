"""Persist Realtime call lifecycle + transcript rows."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import select

from sqlalchemy.orm.attributes import flag_modified

from app.config import Settings, get_settings
from app.conversations.adapters import (
    close_voice_conversation,
    sync_voice_call,
    sync_voice_transcript,
)
from app.db.models import Tenant, VoiceCall, VoiceMessage, VoiceNumber
from app.db.session import AsyncSessionLocal
from app.integrations.crm_client import notify_call_completed
from app.voice.costing import accumulate_usage, build_call_cost, parse_usage_delta

logger = logging.getLogger(__name__)


def _digits(value: str | None) -> str | None:
    if not value:
        return None
    digits = "".join(ch for ch in str(value) if ch.isdigit())
    return digits or None


def _sip_header_value(data: dict[str, Any], name: str) -> str | None:
    headers = data.get("sip_headers")
    if not isinstance(headers, list):
        return None
    want = name.lower()
    for item in headers:
        if not isinstance(item, dict):
            continue
        if str(item.get("name") or "").lower() == want:
            return str(item.get("value") or "") or None
    return None


def _e164_from_sip_uri(raw: str | None) -> str | None:
    if not raw:
        return None
    # "Caller" <sip:+14155550123@host>;tag=… → +14155550123
    value = raw
    if "<" in value and ">" in value:
        value = value.split("<", 1)[1].split(">", 1)[0]
    if ":" in value:
        value = value.split(":", 1)[1]
    value = value.split("@", 1)[0].split(";", 1)[0].strip()
    return _digits(value)


def _extract_parties(event: dict[str, Any] | None) -> tuple[str | None, str | None]:
    """Best-effort from/to E.164 extraction from OpenAI webhook payload."""
    if not event or not isinstance(event, dict):
        return None, None
    data = event.get("data")
    if not isinstance(data, dict):
        return None, None
    sip = data.get("sip") if isinstance(data.get("sip"), dict) else {}
    from_raw = data.get("from") or data.get("caller_id") or sip.get("from")
    to_raw = data.get("to") or data.get("called_number") or sip.get("to")
    from_digits = _digits(str(from_raw) if from_raw else None)
    to_digits = _digits(str(to_raw) if to_raw else None)
    if not from_digits:
        from_digits = _e164_from_sip_uri(_sip_header_value(data, "From"))
    if not to_digits:
        to_digits = _e164_from_sip_uri(_sip_header_value(data, "To"))
    return from_digits, to_digits


def extract_call_parties(event: dict[str, Any] | None) -> tuple[str | None, str | None]:
    return _extract_parties(event)


async def resolve_voice_tenant(
    settings: Settings,
    *,
    to_e164: str | None,
) -> tuple[str, Tenant | None]:
    """
    Resolve tenant for an inbound call.
    Prefer voice_numbers match on called DID; fall back to DEFAULT_TENANT_ID.
    """
    async with AsyncSessionLocal() as session:
        if to_e164:
            row = await session.scalar(
                select(VoiceNumber).where(
                    VoiceNumber.is_active.is_(True),
                    VoiceNumber.e164.in_(
                        {
                            to_e164,
                            f"+{to_e164}",
                            to_e164.lstrip("+"),
                        }
                    ),
                )
            )
            if row is None:
                candidates = (
                    await session.scalars(
                        select(VoiceNumber).where(VoiceNumber.is_active.is_(True))
                    )
                ).all()
                for cand in candidates:
                    cand_digits = _digits(cand.e164) or ""
                    if cand_digits and (
                        to_e164.endswith(cand_digits) or cand_digits.endswith(to_e164)
                    ):
                        row = cand
                        break
            if row is not None:
                tenant = await session.get(Tenant, row.tenant_id)
                return row.tenant_id, tenant

        tenant_id = settings.default_tenant_id or "t_local"
        tenant = await session.get(Tenant, tenant_id)
        return tenant_id, tenant


async def create_inbound_call(
    *,
    tenant_id: str,
    provider_call_id: str,
    from_e164: str | None,
    to_e164: str | None,
    metadata: dict[str, Any] | None = None,
) -> UUID:
    async with AsyncSessionLocal() as session:
        existing = await session.scalar(
            select(VoiceCall).where(VoiceCall.provider_call_id == provider_call_id)
        )
        if existing:
            existing.status = "active"
            await sync_voice_call(session, call=existing)
            await session.commit()
            return existing.id

        call = VoiceCall(
            tenant_id=tenant_id,
            provider_call_id=provider_call_id,
            direction="inbound",
            from_e164=from_e164,
            to_e164=to_e164,
            status="active",
            transfer_requested=False,
            metadata_json=metadata,
        )
        session.add(call)
        await session.flush()
        await sync_voice_call(session, call=call)
        await session.commit()
        await session.refresh(call)
        logger.info(
            "Voice call created id=%s provider_call_id=%s tenant=%s",
            call.id,
            provider_call_id,
            tenant_id,
        )
        return call.id


async def append_transcript(
    *,
    call_id: UUID,
    tenant_id: str,
    role: str,
    text: str,
) -> None:
    body = (text or "").strip()
    if not body:
        return
    async with AsyncSessionLocal() as session:
        row = VoiceMessage(
            call_id=call_id,
            tenant_id=tenant_id,
            role=role,
            text=body,
        )
        session.add(row)
        await session.flush()
        await sync_voice_transcript(
            session,
            call_id=call_id,
            tenant_id=tenant_id,
            role=role,
            text=body,
            voice_message_id=row.id,
        )
        await session.commit()


async def _attach_recording_when_ready(call_id: UUID) -> None:
    """Vobiz often publishes the recording 30–90s after hangup — retry a few times."""
    import asyncio

    from app.integrations.vobiz_recordings import attach_recording_to_call

    settings = get_settings()
    for delay_sec in (20, 45, 90):
        await asyncio.sleep(delay_sec)
        try:
            async with AsyncSessionLocal() as session:
                call = await session.get(VoiceCall, call_id)
                if call is None:
                    return
                meta = call.metadata_json or {}
                if meta.get("recording_url") or meta.get("vobiz_recording_url"):
                    return
                rec = await attach_recording_to_call(session, settings, call)
                if rec:
                    await session.commit()
                    logger.info(
                        "Attached Vobiz recording call_id=%s recording_id=%s after %ss",
                        call_id,
                        rec.get("recording_id"),
                        delay_sec,
                    )
                    return
        except Exception:
            logger.exception("Recording attach retry failed call_id=%s", call_id)


async def record_openai_usage(
    *,
    call_id: UUID,
    usage: dict[str, Any] | None,
    api: str = "realtime",
) -> None:
    """Accumulate Realtime response.usage onto the call metadata."""
    if not usage or not call_id:
        return
    delta = parse_usage_delta(usage)
    try:
        async with AsyncSessionLocal() as session:
            call = await session.get(VoiceCall, call_id)
            if call is None:
                return
            meta = dict(call.metadata_json or {})
            meta["openai_api"] = api
            meta["openai_usage"] = accumulate_usage(meta.get("openai_usage"), delta)
            settings = get_settings()
            meta["cost"] = build_call_cost(
                settings,
                metadata=meta,
                duration_sec=call.duration_sec,
                inbound_api=api,
            )
            call.metadata_json = meta
            flag_modified(call, "metadata_json")
            await session.commit()
    except Exception:
        logger.exception("Failed to record OpenAI usage call_id=%s", call_id)


def refresh_call_cost(
    call: VoiceCall, settings: Settings | None = None
) -> dict[str, Any]:
    """Recompute and attach cost onto call.metadata_json (caller must commit)."""
    cfg = settings or get_settings()
    meta = dict(call.metadata_json or {})
    cost = build_call_cost(
        cfg,
        metadata=meta,
        duration_sec=call.duration_sec,
        inbound_api=str(meta.get("openai_api") or "realtime"),
    )
    meta["cost"] = cost
    call.metadata_json = meta
    flag_modified(call, "metadata_json")
    return cost


async def complete_call(*, call_id: UUID, status: str = "completed") -> None:
    import asyncio

    settings = get_settings()
    notify_payload: dict[str, Any] | None = None
    crm_url: str | None = None

    async with AsyncSessionLocal() as session:
        call = await session.get(VoiceCall, call_id)
        if call is None:
            return
        now = datetime.now(timezone.utc)
        call.ended_at = now
        call.status = status
        if call.started_at:
            started = call.started_at
            if started.tzinfo is None:
                started = started.replace(tzinfo=timezone.utc)
            call.duration_sec = max(0, int((now - started).total_seconds()))

        messages = (
            await session.scalars(
                select(VoiceMessage)
                .where(VoiceMessage.call_id == call.id)
                .order_by(VoiceMessage.created_at.asc())
            )
        ).all()
        tenant = await session.get(Tenant, call.tenant_id)
        crm_url = tenant.crm_webhook_url if tenant else None

        transcript = [{"role": m.role, "text": m.text} for m in messages]
        if not call.summary and transcript:
            # Lightweight summary from first user + assistant lines
            bits = [
                f"{m['role']}: {m['text'][:120]}"
                for m in transcript[:4]
            ]
            call.summary = " | ".join(bits)[:500]

        refresh_call_cost(call, settings)

        notify_payload = {
            "tenant_id": call.tenant_id,
            "voice_call_id": str(call.id),
            "direction": call.direction,
            "from_e164": call.from_e164,
            "to_e164": call.to_e164,
            "started_at": call.started_at.isoformat() if call.started_at else None,
            "ended_at": call.ended_at.isoformat() if call.ended_at else None,
            "duration_sec": call.duration_sec,
            "summary": call.summary,
            "transcript": transcript,
            "metadata": call.metadata_json or {},
        }
        await close_voice_conversation(session, call=call)
        await session.commit()
        logger.info(
            "Voice call completed id=%s status=%s duration=%s",
            call_id,
            status,
            call.duration_sec,
        )

    if status in {"completed", "failed", "transferred"}:
        try:
            asyncio.get_running_loop().create_task(
                _attach_recording_when_ready(call_id)
            )
        except RuntimeError:
            pass

    if notify_payload and status in {"completed", "failed", "transferred"}:
        await notify_call_completed(
            settings,
            tenant_id=notify_payload["tenant_id"],
            voice_call_id=notify_payload["voice_call_id"],
            direction=notify_payload["direction"],
            from_e164=notify_payload["from_e164"],
            to_e164=notify_payload["to_e164"],
            started_at=notify_payload["started_at"],
            ended_at=notify_payload["ended_at"],
            duration_sec=notify_payload["duration_sec"],
            summary=notify_payload["summary"],
            transcript=notify_payload["transcript"],
            metadata=notify_payload["metadata"],
            crm_webhook_url=crm_url,
        )
        try:
            from app.developer.webhooks import dispatch_event

            async with AsyncSessionLocal() as session:
                await dispatch_event(
                    session,
                    settings=settings,
                    tenant_id=notify_payload["tenant_id"],
                    event_type="voice.call_completed",
                    payload=notify_payload,
                )
                await session.commit()
        except Exception:
            logger.exception(
                "voice.call_completed developer webhook failed call=%s",
                notify_payload.get("voice_call_id"),
            )
