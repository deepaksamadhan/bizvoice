"""
OpenAI Realtime webhook.

POST /webhooks/openai/realtime
Event: realtime.call.incoming
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from fastapi import APIRouter, Header, HTTPException, Request
from openai import OpenAI

from app.config import get_settings
from app.voice.accept import handle_incoming_call, handle_incoming_live_call

logger = logging.getLogger(__name__)
router = APIRouter(tags=["webhooks"])


def _spawn(coro) -> None:
    """
    Run call handlers as fire-and-forget tasks.

    Do NOT use FastAPI BackgroundTasks — long Realtime WS sessions block
    uvicorn --reload shutdown ("Waiting for background tasks…") and kill inbound.
    """

    task = asyncio.create_task(coro)

    def _done(t: asyncio.Task) -> None:
        try:
            exc = t.exception()
        except asyncio.CancelledError:
            return
        if exc is not None:
            logger.exception("Inbound call task failed: %s", exc)

    task.add_done_callback(_done)


def _extract_call_id(event: dict[str, Any]) -> str | None:
    data = event.get("data") or {}
    if isinstance(data, dict):
        call_id = data.get("call_id") or data.get("id")
        if call_id:
            return str(call_id)
        # nested shapes vary by SDK/event version
        call = data.get("call")
        if isinstance(call, dict) and call.get("id"):
            return str(call["id"])
    return None


def _extract_live_session_id(event: dict[str, Any]) -> str | None:
    data = event.get("data") or {}
    if not isinstance(data, dict):
        return None
    session_id = data.get("session_id") or data.get("id")
    if session_id:
        return str(session_id)
    session = data.get("session")
    if isinstance(session, dict) and session.get("id"):
        return str(session["id"])
    return None


def _is_synthetic_call_id(call_id: str) -> bool:
    """
    OpenAI console 'Send test event' often includes fake ids like rtc_u0_abc123.
    Accepting those returns 404/503 — never treat them as live SIP calls.
    """
    value = call_id.strip().lower()
    if not value:
        return True
    markers = ("abc123", "test", "example", "fake", "sample", "placeholder")
    return any(marker in value for marker in markers)


def _verify_and_parse(
    body: bytes,
    headers: dict[str, str],
) -> dict[str, Any]:
    settings = get_settings()

    if settings.skip_signature_validation:
        import json

        logger.warning("SKIP_SIGNATURE_VALIDATION=true — webhook signature not verified")
        return json.loads(body.decode("utf-8"))

    if not settings.openai_webhook_secret:
        raise HTTPException(
            status_code=503,
            detail="OPENAI_WEBHOOK_SECRET is not configured in backend/.env",
        )
    if not settings.openai_api_key:
        raise HTTPException(
            status_code=503,
            detail="OPENAI_API_KEY is not configured in backend/.env",
        )

    client = OpenAI(api_key=settings.openai_api_key, webhook_secret=settings.openai_webhook_secret)
    try:
        event = client.webhooks.unwrap(body, headers)
    except Exception as exc:
        logger.warning("Webhook signature verification failed: %s", exc)
        raise HTTPException(status_code=400, detail="Invalid webhook signature") from exc

    # SDK may return an object — normalize to dict
    if hasattr(event, "model_dump"):
        return event.model_dump()
    if hasattr(event, "to_dict"):
        return event.to_dict()
    if isinstance(event, dict):
        return event
    return {"type": getattr(event, "type", None), "data": getattr(event, "data", None)}


@router.post("/webhooks/openai/realtime")
async def openai_realtime_webhook(
    request: Request,
    webhook_id: str | None = Header(default=None, alias="webhook-id"),
    webhook_timestamp: str | None = Header(default=None, alias="webhook-timestamp"),
    webhook_signature: str | None = Header(default=None, alias="webhook-signature"),
):
    """
    OpenAI sends realtime.call.incoming here after Vobiz SIP routes the call.

    - Return 200 quickly.
    - Accept + session run via asyncio.create_task (not FastAPI BackgroundTasks).
    - Synthetic OpenAI console test events should still return 200.
    """
    body = await request.body()
    header_map = {k.lower(): v for k, v in request.headers.items()}

    # Ensure unwrap sees expected keys even if Header() params unused
    if webhook_id:
        header_map["webhook-id"] = webhook_id
    if webhook_timestamp:
        header_map["webhook-timestamp"] = webhook_timestamp
    if webhook_signature:
        header_map["webhook-signature"] = webhook_signature

    try:
        event = _verify_and_parse(body, header_map)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed to parse OpenAI webhook")
        raise HTTPException(status_code=400, detail="Invalid webhook payload") from exc

    event_type = event.get("type") or event.get("event")
    call_id = _extract_call_id(event)

    logger.info(
        "OpenAI webhook type=%s call_id=%s webhook_id=%s",
        event_type,
        call_id,
        webhook_id,
    )

    if event_type in {"live.transport.incoming", "live.call.incoming"}:
        session_id = _extract_live_session_id(event)
        if not session_id:
            logger.info("%s without session_id — ack 200", event_type)
            return {"ok": True, "accepted": False, "reason": "missing_session_id"}
        if _is_synthetic_call_id(session_id):
            return {
                "ok": True,
                "accepted": False,
                "reason": "synthetic_test_session_id",
                "session_id": session_id,
            }
        from app.voice.accept import resolve_inbound_voice_engine
        from app.voice.engines import (
            ENGINE_ECONOMY,
            ENGINE_PREMIUM,
            is_vobiz_stream_engine,
        )

        try:
            _tid, engine = await resolve_inbound_voice_engine(event)
        except Exception:
            logger.exception("Live engine resolve failed — default Economy path")
            engine = ENGINE_ECONOMY
        if engine == ENGINE_PREMIUM:
            logger.info(
                "Ignoring %s session_id=%s — tenant production engine=%s "
                "(expects realtime.call.incoming)",
                event_type,
                session_id,
                engine,
            )
            return {
                "ok": True,
                "accepted": False,
                "reason": "tenant_engine_premium_realtime",
                "session_id": session_id,
            }
        # Stream engines use Vobiz Answer URL cascade, not Live SIP.
        if is_vobiz_stream_engine(engine):
            logger.info(
                "Ignoring %s session_id=%s — tenant engine=%s "
                "(expects Vobiz Answer → /webhooks/vobiz/answer Stream cascade).",
                event_type,
                session_id,
                engine,
            )
            return {
                "ok": True,
                "accepted": False,
                "reason": "tenant_engine_economy_cascade",
                "session_id": session_id,
            }
        _spawn(handle_incoming_live_call(session_id, event))
        return {"ok": True, "accepted": True, "session_id": session_id, "api": "live"}

    if event_type == "realtime.call.incoming":
        if not call_id:
            # OpenAI console "Send test event" often has empty data — acknowledge 200
            logger.info("realtime.call.incoming without call_id (likely test event) — ack 200")
            return {"ok": True, "accepted": False, "reason": "missing_call_id_test_event"}

        if _is_synthetic_call_id(call_id):
            logger.info(
                "realtime.call.incoming synthetic call_id=%s — ack 200, skip accept",
                call_id,
            )
            return {
                "ok": True,
                "accepted": False,
                "reason": "synthetic_test_call_id",
                "call_id": call_id,
            }

        from app.voice.accept import resolve_inbound_voice_engine
        from app.voice.engines import is_vobiz_stream_engine

        try:
            _tid, engine = await resolve_inbound_voice_engine(event)
        except Exception:
            logger.exception(
                "Realtime engine resolve failed call_id=%s — default Premium", call_id
            )
            engine = "premium_realtime"
        if is_vobiz_stream_engine(engine):
            logger.info(
                "Ignoring realtime.call.incoming call_id=%s — tenant engine=%s "
                "(expects Vobiz Answer → /webhooks/vobiz/answer Stream cascade).",
                call_id,
                engine,
            )
            return {
                "ok": True,
                "accepted": False,
                "reason": "tenant_engine_economy_cascade",
                "call_id": call_id,
            }

        _spawn(handle_incoming_call(call_id, event))
        return {"ok": True, "accepted": True, "call_id": call_id, "api": "realtime"}

    # Ignore other event types politely
    return {"ok": True, "accepted": False, "type": event_type}
