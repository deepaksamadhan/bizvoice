"""Vobiz SIP trunk webhooks (Hangup + recording.completed)."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Request
from sqlalchemy import select
from sqlalchemy.orm.attributes import flag_modified

from app.crm.service import phones_match
from app.db.models.voice_call import VoiceCall
from app.db.session import AsyncSessionLocal

logger = logging.getLogger(__name__)
router = APIRouter(tags=["webhooks"])


def _event_name(payload: dict[str, Any], header_event: str | None) -> str:
    raw = (
        header_event
        or payload.get("event")
        or payload.get("Event")
        or ""
    )
    return str(raw).strip()


def _phones(payload: dict[str, Any]) -> tuple[str | None, str | None]:
    frm = (
        payload.get("from_number")
        or payload.get("From")
        or payload.get("from")
    )
    to = payload.get("to_number") or payload.get("To") or payload.get("to")
    return (
        str(frm).strip() if frm else None,
        str(to).strip() if to else None,
    )


def _recording_fields(payload: dict[str, Any]) -> tuple[str | None, str | None, Any]:
    """Normalize recording.completed / RecordStop field names."""
    recording_url = (
        payload.get("recording_url")
        or payload.get("RecordUrl")
        or payload.get("RecordFile")
        or payload.get("record_url")
        or payload.get("record_file")
    )
    recording_id = (
        payload.get("recording_id")
        or payload.get("RecordingID")
        or payload.get("recordingId")
    )
    duration_ms = (
        payload.get("recording_duration_ms")
        or payload.get("RecordingDurationMs")
        or payload.get("recordingDurationMs")
    )
    if duration_ms is None and payload.get("RecordingDuration") is not None:
        try:
            duration_ms = int(float(payload["RecordingDuration"]) * 1000)
        except (TypeError, ValueError):
            duration_ms = None
    return (
        str(recording_url).strip() if recording_url else None,
        str(recording_id).strip() if recording_id else None,
        duration_ms,
    )


async def _apply_recording(payload: dict[str, Any]) -> None:
    recording_url, recording_id, duration_ms = _recording_fields(payload)
    if not recording_url:
        logger.warning("Vobiz recording callback missing recording URL")
        return
    from_number, to_number = _phones(payload)
    call_uuid = (
        payload.get("CallUUID")
        or payload.get("call_uuid")
        or payload.get("sip_call_id")
        or payload.get("RequestUUID")
    )
    ts_raw = (
        payload.get("timestamp")
        or payload.get("RecordingEndMs")
        or payload.get("SessionStart")
    )
    ended_hint = None
    if isinstance(ts_raw, str) and ts_raw.strip():
        try:
            if ts_raw.isdigit():
                ended_hint = datetime.fromtimestamp(
                    int(ts_raw) / 1000.0, tz=timezone.utc
                )
            else:
                ended_hint = datetime.fromisoformat(ts_raw.replace("Z", "+00:00"))
        except ValueError:
            ended_hint = None

    async with AsyncSessionLocal() as session:
        best: VoiceCall | None = None
        if call_uuid:
            best = await session.scalar(
                select(VoiceCall)
                .where(VoiceCall.provider_call_id == str(call_uuid))
                .order_by(VoiceCall.started_at.desc())
                .limit(1)
            )
        if best is None:
            rows = (
                await session.scalars(
                    select(VoiceCall)
                    .order_by(VoiceCall.started_at.desc())
                    .limit(40)
                )
            ).all()
            best_score = -1e18
            for call in rows:
                from_ok = phones_match(from_number, call.from_e164) or phones_match(
                    from_number, call.to_e164
                )
                to_ok = phones_match(to_number, call.from_e164) or phones_match(
                    to_number, call.to_e164
                )
                if not (from_ok or to_ok):
                    continue
                score = 10.0 if (from_ok and to_ok) else 5.0
                anchor = call.ended_at or call.started_at
                if ended_hint and anchor:
                    a = anchor if anchor.tzinfo else anchor.replace(tzinfo=timezone.utc)
                    e = (
                        ended_hint
                        if ended_hint.tzinfo
                        else ended_hint.replace(tzinfo=timezone.utc)
                    )
                    delta = abs((a - e).total_seconds())
                    if delta > 2 * 3600:
                        continue
                    score -= delta / 60.0
                if score > best_score:
                    best = call
                    best_score = score
        if best is None:
            logger.warning(
                "Vobiz recording no matching call from=%s to=%s id=%s uuid=%s",
                from_number,
                to_number,
                recording_id,
                call_uuid,
            )
            return
        meta = dict(best.metadata_json or {})
        meta["recording_url"] = str(recording_url)
        if recording_id:
            meta["recording_id"] = str(recording_id)
        if payload.get("recording_format") or payload.get("fileFormat"):
            meta["recording_format"] = (
                payload.get("recording_format") or payload.get("fileFormat")
            )
        if duration_ms is not None:
            meta["recording_duration_ms"] = duration_ms
        if call_uuid:
            meta["vobiz_call_uuid"] = str(call_uuid)
        meta["vobiz_recording_source"] = "webhook"
        best.metadata_json = meta
        flag_modified(best, "metadata_json")
        await session.commit()
        logger.info(
            "Vobiz recording attached call_id=%s recording_id=%s",
            best.id,
            recording_id,
        )


def _call_needs_hangup_cost(call: VoiceCall) -> bool:
    meta = call.metadata_json if isinstance(call.metadata_json, dict) else {}
    hangup = meta.get("vobiz_hangup") if isinstance(meta.get("vobiz_hangup"), dict) else {}
    return hangup.get("cost") is None


def _hangup_status(payload: dict[str, Any]) -> str:
    """Map Vobiz hangup fields to a voice_call status."""
    status_raw = str(payload.get("Status") or payload.get("CallStatus") or "").lower()
    cause = str(
        payload.get("HangupCauseName")
        or payload.get("HangupCause")
        or payload.get("Reason")
        or ""
    ).lower()
    if "busy" in cause or status_raw == "busy":
        return "busy"
    if any(
        x in cause
        for x in ("no answer", "no-answer", "no_answer", "timeout", "not answered")
    ) or status_raw in {"no-answer", "no_answer"}:
        return "no-answer"
    if "cancel" in cause or status_raw in {"canceled", "cancelled"}:
        return "canceled"
    if status_raw in {"failed", "busy", "no-answer", "canceled"}:
        return status_raw
    if status_raw in {"completed", "answered", ""}:
        # Unanswered completed (0 billsec) with a carrier reject → not success.
        try:
            bill = int(payload.get("Billsec") if payload.get("Billsec") is not None else -1)
        except (TypeError, ValueError):
            bill = -1
        if bill == 0 and cause and "normal" not in cause:
            if "busy" in cause:
                return "busy"
            return "no-answer"
        return "completed"
    return "completed"


async def _apply_hangup(payload: dict[str, Any]) -> None:
    from_number, to_number = _phones(payload)
    billsec = payload.get("Billsec")
    duration = payload.get("Duration")
    status = _hangup_status(payload)
    call_uuid = str(
        payload.get("CallUUID")
        or payload.get("RequestUUID")
        or payload.get("call_uuid")
        or ""
    ).strip() or None

    async with AsyncSessionLocal() as session:
        best: VoiceCall | None = None
        if call_uuid:
            best = await session.scalar(
                select(VoiceCall).where(VoiceCall.provider_call_id == call_uuid)
            )
            if best is None:
                # Outbound cascade may still have pending id; match meta uuid.
                rows = (
                    await session.scalars(
                        select(VoiceCall)
                        .order_by(VoiceCall.started_at.desc())
                        .limit(40)
                    )
                ).all()
                for call in rows:
                    meta = call.metadata_json if isinstance(call.metadata_json, dict) else {}
                    if str(meta.get("vobiz_call_uuid") or "") == call_uuid:
                        best = call
                        break

        if best is None:
            live_rows = (
                await session.scalars(
                    select(VoiceCall)
                    .where(VoiceCall.status.in_(["active", "ringing", "queued"]))
                    .order_by(VoiceCall.started_at.desc())
                    .limit(30)
                )
            ).all()
            recent_rows = (
                await session.scalars(
                    select(VoiceCall)
                    .where(VoiceCall.status.in_(["completed", "failed", "busy", "no-answer"]))
                    .order_by(VoiceCall.started_at.desc())
                    .limit(40)
                )
            ).all()

            def _phone_hit(call: VoiceCall) -> bool:
                return bool(
                    phones_match(from_number, call.from_e164)
                    or phones_match(from_number, call.to_e164)
                    or phones_match(to_number, call.from_e164)
                    or phones_match(to_number, call.to_e164)
                )

            for call in live_rows:
                if _phone_hit(call):
                    best = call
                    break
            if best is None:
                for call in recent_rows:
                    if _phone_hit(call) and _call_needs_hangup_cost(call):
                        best = call
                        break
        if best is None:
            logger.info(
                "Vobiz Hangup no call match from=%s to=%s uuid=%s",
                from_number,
                to_number,
                call_uuid,
            )
            return

        # Update status for live legs, or overwrite "completed" when never answered.
        if best.status in {"active", "ringing", "queued"}:
            best.status = status
        elif status in {"failed", "busy", "no-answer", "canceled"} and (
            best.status == "completed" and not best.duration_sec
        ):
            best.status = status
        elif status == "failed" and best.status == "completed":
            best.status = "failed"

        if best.ended_at is None:
            best.ended_at = datetime.now(timezone.utc)
        try:
            secs = int(billsec if billsec is not None else duration or 0)
            if secs > 0:
                best.duration_sec = max(int(best.duration_sec or 0), secs)
        except (TypeError, ValueError):
            pass
        cause = payload.get("HangupCauseName") or payload.get("Reason")
        meta = dict(best.metadata_json or {})
        meta["vobiz_hangup"] = {
            "cause": cause,
            "source": payload.get("HangupSource"),
            "cost": payload.get("Cost"),
            "currency": payload.get("Currency"),
            "sip_call_id": payload.get("SIPCallID"),
            "call_uuid": payload.get("CallUUID") or call_uuid,
        }
        if status in {"busy", "no-answer", "canceled", "failed"} and cause:
            meta["error"] = str(cause)
        if call_uuid and not best.provider_call_id.startswith("cascade-out-"):
            pass
        elif call_uuid:
            best.provider_call_id = call_uuid
        best.metadata_json = meta
        flag_modified(best, "metadata_json")
        from app.config import get_settings
        from app.voice.persist import refresh_call_cost

        refresh_call_cost(best, get_settings())
        await session.commit()
        logger.info(
            "Vobiz Hangup applied call_id=%s status=%s duration=%s cause=%s cost=%s %s",
            best.id,
            best.status,
            best.duration_sec,
            cause,
            payload.get("Cost"),
            payload.get("Currency"),
        )


@router.post("/webhooks/vobiz")
@router.post("/webhooks/vobiz/trunk")
async def vobiz_trunk_webhook(request: Request) -> dict[str, str]:
    """Receive Vobiz trunk events (CallInitiated, Hangup, recording.completed)."""
    ctype = (request.headers.get("content-type") or "").lower()
    payload: dict[str, Any] = {}
    try:
        if "application/json" in ctype:
            body = await request.json()
            payload = body if isinstance(body, dict) else {}
        else:
            # Application Hangup URL often posts form-urlencoded.
            from urllib.parse import parse_qs

            raw = (await request.body()).decode("utf-8", errors="replace")
            parsed = parse_qs(raw, keep_blank_values=False)
            payload = {k: (v[0] if len(v) == 1 else v) for k, v in parsed.items()}
            if not payload:
                try:
                    body = await request.json()
                    payload = body if isinstance(body, dict) else {}
                except Exception:
                    payload = {}
    except Exception:
        logger.warning("Vobiz webhook body parse failed ctype=%s", ctype)
        return {"ok": "true"}
    if not isinstance(payload, dict):
        return {"ok": "true"}

    header_event = request.headers.get("X-Vobiz-Event")
    event = _event_name(payload, header_event)
    logger.info(
        "Vobiz webhook event=%s request_id=%s",
        event,
        request.headers.get("X-Vobiz-Request-ID"),
    )

    try:
        ev = event.lower()
        has_record_file = bool(
            payload.get("RecordUrl")
            or payload.get("RecordFile")
            or payload.get("recording_url")
        )
        if ev in {
            "recording.completed",
            "recording_completed",
            "recordstop",
            "record_stop",
        } or (not ev and has_record_file):
            await _apply_recording(payload)
        elif ev in {"hangup"}:
            await _apply_hangup(payload)
        # CallInitiated / inbound ringing — acknowledge only for now
    except Exception:
        logger.exception("Vobiz webhook handler error event=%s", event)

    return {"ok": "true"}
