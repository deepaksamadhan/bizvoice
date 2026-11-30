"""Vobiz Answer URL + Stream WebSocket for D3 Economy cascade.

Point a Vobiz Application Answer URL at POST /webhooks/vobiz/answer.
Premium OpenAI SIP trunks are unchanged — only applications that use this
Answer URL enter the cascade media plane (Phase 2: VAD→ASR→LLM→TTS).
"""

from __future__ import annotations

import logging
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import Response

from app.config import get_settings
from app.voice.cascade.session import CascadeSession
from app.voice.cascade.xml import build_stream_answer_xml
from app.voice.engines import (
    ENGINE_ECONOMY,
    ENGINE_ECONOMY_A,
    ENGINE_ECONOMY_B,
    is_vobiz_stream_engine,
    normalize_voice_engine,
)
from app.voice.persist import create_inbound_call, resolve_voice_tenant

logger = logging.getLogger(__name__)
router = APIRouter(tags=["webhooks"])


def _form_get(form: Any, *keys: str) -> str | None:
    for key in keys:
        val = None
        try:
            val = form.get(key)
        except Exception:
            val = None
        if val is None and hasattr(form, "items"):
            # Case-insensitive fallback (some gateways alter key casing)
            want = key.lower()
            for k, v in form.items():
                if str(k).lower() == want:
                    val = v
                    break
        if val is None:
            continue
        if isinstance(val, (list, tuple)):
            val = val[0] if val else None
        if val is None:
            continue
        s = str(val).strip()
        if s:
            return s
    return None


async def _read_vobiz_params(request: Request) -> dict[str, Any]:
    """Vobiz Answer/status callbacks are usually form-urlencoded; accept JSON too.

    Parses the raw body with ``parse_qs`` so we do not depend on
    ``python-multipart`` (Starlette ``request.form()`` requires it).
    """
    from urllib.parse import parse_qs

    if request.method == "GET":
        return dict(request.query_params)
    ctype = (request.headers.get("content-type") or "").lower()
    if "application/json" in ctype:
        try:
            body = await request.json()
            return body if isinstance(body, dict) else {}
        except Exception:
            return {}
    try:
        raw = (await request.body()).decode("utf-8", errors="replace")
    except Exception:
        return dict(request.query_params)
    if not raw.strip():
        return dict(request.query_params)
    parsed = parse_qs(raw, keep_blank_values=False)
    return {k: (v[0] if len(v) == 1 else v) for k, v in parsed.items()}


def _public_base_url(request: Request) -> str:
    """Resolve the public origin used in Stream WSS + status callbacks.

    Prefer the live request host (ngrok ``X-Forwarded-Host``) when present so a
    stale ``PUBLIC_BASE_URL`` cannot point Stream at a dead tunnel. Fall back to
    configured ``PUBLIC_BASE_URL``, then ``request.base_url``.
    """
    settings = get_settings()
    configured = (getattr(settings, "public_base_url", None) or "").strip().rstrip("/")

    forwarded_proto = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip()
    forwarded_host = (request.headers.get("x-forwarded-host") or "").split(",")[0].strip()
    if not forwarded_host:
        # ngrok / some proxies only set Host to the public hostname
        host = (request.headers.get("host") or "").split(",")[0].strip()
        if host and "ngrok" in host.lower():
            forwarded_host = host
    if forwarded_host:
        scheme = forwarded_proto or request.url.scheme or "https"
        live = f"{scheme}://{forwarded_host}".rstrip("/")
        if configured and configured.rstrip("/") != live:
            logger.warning(
                "Cascade PUBLIC_BASE_URL=%s differs from request host=%s; using request host for Stream",
                configured,
                live,
            )
        return live

    if configured:
        return configured

    return str(request.base_url).rstrip("/")


def _normalize_e164(raw: str | None) -> str | None:
    if not raw:
        return None
    digits = "".join(ch for ch in str(raw) if ch.isdigit())
    return digits or None


@router.api_route("/webhooks/vobiz/answer", methods=["GET", "POST"])
async def vobiz_answer(request: Request) -> Response:
    """
    Vobiz Application Answer URL.

    Returns XML with <Stream bidirectional keepCallAlive> pointing at
    wss://…/ws/voice/cascade and persists an economy/cascade voice_call row.

    Outbound Economy tests pass ``?vcid=<voice_call_id>`` so we attach the
    CallUUID to the pre-created outbound row instead of inserting inbound.
    """
    settings = get_settings()
    form = await _read_vobiz_params(request)

    call_uuid = _form_get(form, "CallUUID", "CallUuid", "call_uuid", "callUUID") or ""
    from_raw = _form_get(form, "From", "from", "from_number")
    to_raw = _form_get(form, "To", "to", "to_number")
    from_e164 = _normalize_e164(from_raw)
    to_e164 = _normalize_e164(to_raw)
    vcid_raw = (request.query_params.get("vcid") or "").strip()

    public_base = _public_base_url(request)
    if not public_base:
        logger.error("Cascade answer missing PUBLIC_BASE_URL and request base")
        return Response(
            content='<?xml version="1.0" encoding="UTF-8"?><Response><Hangup/></Response>',
            media_type="application/xml",
            status_code=200,
        )

    tenant_id, tenant = await resolve_voice_tenant(settings, to_e164=to_e164)
    provider_id = call_uuid or f"cascade-{from_e164 or 'unknown'}-{to_e164 or 'unknown'}"
    tenant_engine = normalize_voice_engine(
        getattr(tenant, "voice_engine", None) if tenant is not None else ENGINE_ECONOMY
    )
    # Answer URL is Stream-only. If Premium is production, still serve Stream but
    # stamp economy OpenAI cascade (ops misconfig). Prefer tenant stream engines.
    if not is_vobiz_stream_engine(tenant_engine):
        tenant_engine = ENGINE_ECONOMY

    voice_call_id: UUID | None = None
    if vcid_raw:
        try:
            voice_call_id = UUID(vcid_raw)
        except ValueError:
            logger.warning("Cascade answer invalid vcid=%s", vcid_raw)
            voice_call_id = None
        if voice_call_id is not None:
            try:
                from sqlalchemy.orm.attributes import flag_modified

                from app.db.models.voice_call import VoiceCall
                from app.db.session import AsyncSessionLocal

                async with AsyncSessionLocal() as session:
                    row = await session.get(VoiceCall, voice_call_id)
                    if row is None:
                        voice_call_id = None
                    else:
                        tenant_id = row.tenant_id
                        if call_uuid:
                            row.provider_call_id = call_uuid
                        row.status = "active"
                        m = dict(row.metadata_json or {})
                        m["openai_api"] = "cascade"
                        m["voice_engine"] = normalize_voice_engine(
                            m.get("voice_engine") or tenant_engine
                        )
                        m["cascade_phase"] = 2
                        m["answer_source"] = "vobiz_stream"
                        m["vobiz_call_uuid"] = call_uuid or m.get("vobiz_call_uuid")
                        row.metadata_json = m
                        flag_modified(row, "metadata_json")
                        await session.commit()
                        logger.info(
                            "Cascade answer attached outbound vcid=%s uuid=%s engine=%s",
                            voice_call_id,
                            call_uuid,
                            m["voice_engine"],
                        )
            except Exception:
                logger.exception("Cascade answer failed to attach vcid=%s", vcid_raw)
                voice_call_id = None

    if voice_call_id is None:
        try:
            cascade_meta: dict[str, Any] = {
                "openai_api": "cascade",
                "voice_engine": tenant_engine,
                "cascade_phase": 2,
                "vobiz_call_uuid": call_uuid or None,
                "answer_source": "vobiz_stream",
            }
            if tenant_engine == ENGINE_ECONOMY_A:
                cascade_meta.update(
                    {
                        "cascade_asr_model": getattr(
                            settings, "voxtral_asr_model", None
                        ),
                        "cascade_tts_model": getattr(
                            settings, "voxtral_tts_model", None
                        ),
                        "cascade_llm_model": getattr(
                            settings, "mistral_model", None
                        ),
                    }
                )
            elif tenant_engine == ENGINE_ECONOMY_B:
                cascade_meta.update(
                    {
                        "cascade_asr_model": getattr(
                            settings, "voxtral_asr_model", None
                        ),
                        "cascade_tts_model": getattr(
                            settings, "voxtral_tts_model", None
                        ),
                        "cascade_llm_model": getattr(
                            settings, "deepseek_model", None
                        ),
                    }
                )
            else:
                cascade_meta.update(
                    {
                        "cascade_asr_model": getattr(
                            settings, "openai_cascade_asr_model", None
                        ),
                        "cascade_tts_model": getattr(
                            settings, "openai_cascade_tts_model", None
                        ),
                        "cascade_llm_model": settings.openai_responses_model,
                    }
                )
            voice_call_id = await create_inbound_call(
                tenant_id=tenant_id,
                provider_call_id=provider_id,
                from_e164=from_e164,
                to_e164=to_e164,
                metadata=cascade_meta,
            )
        except Exception:
            logger.exception(
                "Cascade answer failed to persist call uuid=%s from=%s to=%s",
                call_uuid,
                from_e164,
                to_e164,
            )

    content_type = (
        getattr(settings, "voice_cascade_content_type", None) or "audio/x-l16;rate=8000"
    ).strip()
    xml = build_stream_answer_xml(
        public_base_url=public_base,
        call_uuid=call_uuid or provider_id,
        voice_call_id=str(voice_call_id) if voice_call_id else None,
        from_e164=from_e164,
        to_e164=to_e164,
        content_type=content_type,
    )
    logger.info(
        "Cascade answer uuid=%s from=%s to=%s tenant=%s vcid=%s base=%s",
        call_uuid,
        from_e164,
        to_e164,
        tenant_id,
        voice_call_id,
        public_base,
    )
    return Response(content=xml, media_type="application/xml")


@router.api_route("/webhooks/vobiz/stream-status", methods=["GET", "POST"])
async def vobiz_stream_status(request: Request) -> dict[str, str]:
    """Vobiz Stream statusCallbackUrl — notify live session on PlayedStream."""
    form = await _read_vobiz_params(request)
    event = _form_get(form, "Event", "event") or ""
    call_uuid = _form_get(form, "CallUUID", "call_uuid")
    stream_id = _form_get(form, "StreamID", "stream_id", "StreamId")
    logger.info(
        "Cascade stream-status event=%s CallUUID=%s StreamID=%s Error=%s",
        event,
        call_uuid,
        stream_id,
        _form_get(form, "Error", "error") or "",
    )
    if event.lower() in {"playedstream", "played_stream"}:
        CascadeSession.notify_played(call_uuid=call_uuid, stream_id=stream_id)
    return {"ok": "true"}


@router.websocket("/ws/voice/cascade")
async def cascade_voice_ws(websocket: WebSocket) -> None:
    """Bidirectional media WebSocket — Vobiz connects here after Answer XML."""
    await websocket.accept()
    qp = websocket.query_params
    call_uuid = (qp.get("call_uuid") or "").strip() or None
    vcid_raw = (qp.get("vcid") or "").strip()
    voice_call_id: UUID | None = None
    if vcid_raw:
        try:
            voice_call_id = UUID(vcid_raw)
        except ValueError:
            logger.warning("Cascade WS invalid vcid=%s", vcid_raw)

    logger.info(
        "Cascade WS accepted call_uuid=%s vcid=%s from=%s to=%s",
        call_uuid,
        voice_call_id,
        qp.get("from"),
        qp.get("to"),
    )
    session = CascadeSession(
        websocket,
        call_uuid=call_uuid,
        voice_call_id=voice_call_id,
        settings=get_settings(),
    )
    try:
        await session.run()
    except WebSocketDisconnect:
        await session.close()
