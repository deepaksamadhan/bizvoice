"""Fetch / match Vobiz call recordings for BizVoice call rows."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.crm.service import normalize_phone, phones_match
from app.db.models.voice_call import VoiceCall

logger = logging.getLogger(__name__)

VOBIZ_API = "https://api.vobiz.ai/api/v1"


def _auth_headers(settings: Settings) -> dict[str, str] | None:
    auth_id = (settings.vobiz_auth_id or "").strip()
    token = (settings.vobiz_auth_token or "").strip()
    if not auth_id or not token:
        return None
    return {
        "X-Auth-ID": auth_id,
        "X-Auth-Token": token,
        "Content-Type": "application/json",
    }


def _parse_vobiz_time(value: str | None) -> datetime | None:
    if not value:
        return None
    text = str(value).strip().replace(" ", "T", 1)
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


async def list_recent_recordings(
    settings: Settings,
    *,
    limit: int = 50,
) -> list[dict[str, Any]]:
    headers = _auth_headers(settings)
    if not headers:
        return []
    auth_id = headers["X-Auth-ID"]
    url = f"{VOBIZ_API}/Account/{auth_id}/Recording/?limit={limit}&offset=0"
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(url, headers=headers)
        if resp.status_code >= 400:
            logger.warning(
                "Vobiz Recording list failed status=%s body=%s",
                resp.status_code,
                (resp.text or "")[:200],
            )
            return []
        data = resp.json()
        objects = data.get("objects") if isinstance(data, dict) else None
        return [o for o in (objects or []) if isinstance(o, dict)]
    except Exception:
        logger.exception("Vobiz Recording list error")
        return []


def match_recording_for_call(
    call: VoiceCall,
    recordings: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """Pick the best Vobiz recording for a BizVoice call by phones + time."""
    from_phone = normalize_phone(call.from_e164)
    to_phone = normalize_phone(call.to_e164)
    if not from_phone and not to_phone:
        return None

    # Prefer start time: long/stale ended_at (never cleaned up) skews matching.
    anchor = call.started_at or call.ended_at
    if anchor and anchor.tzinfo is None:
        anchor = anchor.replace(tzinfo=timezone.utc)

    best: dict[str, Any] | None = None
    best_score: float | None = None

    for rec in recordings:
        r_from = normalize_phone(rec.get("from_number"))
        r_to = normalize_phone(rec.get("to_number"))
        if not rec.get("recording_url"):
            continue

        # Prefer customer-leg match. Inbound SIP often stores a short DID on
        # to_e164 (e.g. 37779) while Vobiz recordings keep the full PSTN DID.
        from_hit = phones_match(from_phone, r_from) or phones_match(from_phone, r_to)
        to_hit = phones_match(to_phone, r_from) or phones_match(to_phone, r_to)
        both_hit = (
            (phones_match(from_phone, r_from) and phones_match(to_phone, r_to))
            or (phones_match(from_phone, r_to) and phones_match(to_phone, r_from))
        )
        if not (from_hit or to_hit or both_hit):
            continue

        rec_time = _parse_vobiz_time(rec.get("add_time"))
        score = 10.0 if both_hit else (6.0 if from_hit else 3.0)
        if anchor and rec_time:
            delta = abs((rec_time - anchor).total_seconds())
            # Recordings usually land within a few minutes of the call.
            if delta > 20 * 60:
                continue
            score -= delta / 60.0  # prefer closer in time
        elif not anchor:
            # Without a time anchor, only accept exact both-leg matches.
            if not both_hit:
                continue
            score -= 1.0

        # Prefer duration proximity when both sides report length.
        rec_ms = rec.get("recording_duration_ms")
        if call.duration_sec and rec_ms is not None:
            try:
                rec_sec = float(rec_ms) / 1000.0
                score -= abs(rec_sec - float(call.duration_sec)) / 30.0
            except (TypeError, ValueError):
                pass

        if best_score is None or score > best_score:
            best = rec
            best_score = score

    return best


async def resolve_call_recording(
    settings: Settings,
    call: VoiceCall,
    *,
    recordings_cache: list[dict[str, Any]] | None = None,
) -> dict[str, Any] | None:
    meta = dict(call.metadata_json or {})
    existing_url = (
        meta.get("recording_url")
        or meta.get("recording")
        or meta.get("vobiz_recording_url")
    )
    existing_id = meta.get("recording_id") or meta.get("vobiz_recording_id")
    if existing_url:
        return {
            "recording_url": str(existing_url),
            "recording_id": str(existing_id) if existing_id else None,
            "recording_format": meta.get("recording_format"),
            "recording_duration_ms": meta.get("recording_duration_ms"),
            "source": "metadata",
        }

    recordings = recordings_cache
    if recordings is None:
        recordings = await list_recent_recordings(settings, limit=50)
    match = match_recording_for_call(call, recordings)
    if not match or not match.get("recording_url"):
        return None
    return {
        "recording_url": str(match["recording_url"]),
        "recording_id": str(match.get("recording_id") or "") or None,
        "recording_format": match.get("recording_format"),
        "recording_duration_ms": match.get("recording_duration_ms"),
        "vobiz_call_uuid": match.get("call_uuid"),
        "source": "vobiz",
    }


async def attach_recording_to_call(
    session: AsyncSession,
    settings: Settings,
    call: VoiceCall,
    *,
    recordings_cache: list[dict[str, Any]] | None = None,
) -> dict[str, Any] | None:
    info = await resolve_call_recording(
        settings, call, recordings_cache=recordings_cache
    )
    if not info:
        return None
    meta = dict(call.metadata_json or {})
    meta["recording_url"] = info["recording_url"]
    if info.get("recording_id"):
        meta["recording_id"] = info["recording_id"]
    if info.get("recording_format"):
        meta["recording_format"] = info["recording_format"]
    if info.get("recording_duration_ms"):
        meta["recording_duration_ms"] = info["recording_duration_ms"]
    if info.get("vobiz_call_uuid"):
        meta["vobiz_call_uuid"] = info["vobiz_call_uuid"]
    call.metadata_json = meta
    await session.flush()
    return info


async def fetch_recording_bytes(
    settings: Settings,
    recording_url: str,
) -> tuple[bytes, str] | None:
    headers = _auth_headers(settings)
    if not headers:
        return None
    try:
        async with httpx.AsyncClient(timeout=60.0, follow_redirects=True) as client:
            resp = await client.get(recording_url, headers=headers)
        if resp.status_code >= 400:
            logger.warning(
                "Vobiz recording download failed status=%s url=%s",
                resp.status_code,
                recording_url[:120],
            )
            return None
        content_type = (resp.headers.get("content-type") or "audio/wav").split(";")[
            0
        ].strip()
        if content_type in {"binary/octet-stream", "application/octet-stream"}:
            # Vobiz returns opaque binary; browser <audio> needs an audio/* type.
            content_type = "audio/wav"
        return resp.content, content_type
    except Exception:
        logger.exception("Vobiz recording download error")
        return None


async def enable_trunk_recording(settings: Settings, trunk_id: str) -> bool:
    headers = _auth_headers(settings)
    if not headers or not trunk_id:
        return False
    auth_id = headers["X-Auth-ID"]
    url = f"{VOBIZ_API}/Account/{auth_id}/trunks/{trunk_id}"
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.put(
                url,
                headers=headers,
                json={"recording": True},
            )
        return resp.status_code < 400
    except Exception:
        logger.exception("Failed enabling trunk recording")
        return False
