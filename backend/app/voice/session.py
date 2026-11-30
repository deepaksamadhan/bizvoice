"""OpenAI Realtime control WebSocket (greeting, tools, transcript persistence)."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any
from uuid import UUID

import websockets

from app.config import Settings
from app.integrations.openai_client import realtime_ws_headers
from app.integrations.ssl_util import openai_ssl_context
from app.tools.catalog import REALTIME_TOOLS
from app.tools.registry import execute_registered_tool, filter_active_tool_schemas
from app.voice.language import detect_language_preference, language_lock_instructions
from app.voice.persist import append_transcript, record_openai_usage

logger = logging.getLogger(__name__)


def _assistant_text_from_response(message: dict[str, Any]) -> str | None:
    response = message.get("response") or {}
    output = response.get("output") or []
    chunks: list[str] = []
    for item in output:
        if not isinstance(item, dict):
            continue
        for part in item.get("content") or []:
            if not isinstance(part, dict):
                continue
            text = part.get("transcript") or part.get("text")
            if text:
                chunks.append(str(text))
    return " ".join(chunks).strip() or None


def _extract_function_calls(message: dict[str, Any]) -> list[dict[str, Any]]:
    """Pull function_call items from response.done output."""
    response = message.get("response") or {}
    output = response.get("output") or []
    calls: list[dict[str, Any]] = []
    for item in output:
        if not isinstance(item, dict):
            continue
        if item.get("type") in {"function_call", "tool_call"}:
            calls.append(item)
            continue
        # Nested content variants
        for part in item.get("content") or []:
            if isinstance(part, dict) and part.get("type") in {
                "function_call",
                "tool_call",
            }:
                calls.append(part)
    return calls


async def _handle_tool_call(
    *,
    settings: Settings,
    ws: Any,
    item: dict[str, Any],
    call_id: str,
    call_row_id: UUID | None,
    tenant_id: str | None,
    enabled_tools: set[str] | None = None,
) -> None:
    name = item.get("name") or ""
    call_item_id = item.get("call_id") or item.get("id") or ""
    raw_args = item.get("arguments") or "{}"
    try:
        args = json.loads(raw_args) if isinstance(raw_args, str) else (raw_args or {})
    except json.JSONDecodeError:
        args = {}

    result: dict[str, Any]
    if not tenant_id:
        result = {"ok": False, "error": f"Unknown or unavailable tool: {name}"}
    else:
        result = await execute_registered_tool(
            settings=settings,
            tenant_id=tenant_id,
            tool_name=str(name),
            arguments=args if isinstance(args, dict) else {},
            enabled_tools=enabled_tools,
            voice_call_id=call_row_id,
            call_context={
                "provider_call_id": call_id,
                "call_row_id": call_row_id,
            },
        )

    if call_row_id and tenant_id:
        await append_transcript(
            call_id=call_row_id,
            tenant_id=tenant_id,
            role="tool",
            text=f"{name}: {json.dumps(result)[:800]}",
        )

    await ws.send(
        json.dumps(
            {
                "type": "conversation.item.create",
                "item": {
                    "type": "function_call_output",
                    "call_id": call_item_id,
                    "output": json.dumps(result),
                },
            }
        )
    )
    await ws.send(json.dumps({"type": "response.create"}))


async def connect_realtime_ws(settings: Settings, call_id: str, *, attempts: int = 6):
    """
    Open the Realtime sideband for a SIP call_id.
    OpenAI support: connect as soon as the webhook arrives (can be before /accept).
    """
    if not settings.openai_api_key:
        raise RuntimeError("OPENAI_API_KEY is not set")

    ws_url = f"wss://api.openai.com/v1/realtime?call_id={call_id}"
    # Try with and without OpenAI-Project — some accounts 404 when the header
    # resolves to a different project than the SIP INVITE.
    header_variants = [
        realtime_ws_headers(settings),
        {"Authorization": f"Bearer {settings.openai_api_key}"},
    ]
    logger.info(
        "Opening Realtime WS call_id=%s project=%s",
        call_id,
        (settings.openai_project_id or "")[:24] or "(default)",
    )

    last_err: Exception | None = None
    for attempt in range(1, attempts + 1):
        headers = header_variants[(attempt - 1) % len(header_variants)]
        try:
            return await websockets.connect(
                ws_url,
                additional_headers=headers,
                ssl=openai_ssl_context(),
                max_size=8 * 1024 * 1024,
                ping_interval=20,
                ping_timeout=20,
                compression=None,
                user_agent_header=None,
                open_timeout=15,
            )
        except Exception as exc:
            last_err = exc
            detail = ""
            response = getattr(exc, "response", None)
            if response is not None:
                body = getattr(response, "body", None)
                if isinstance(body, (bytes, bytearray)):
                    detail = body.decode("utf-8", errors="replace")[:400]
                elif body:
                    detail = str(body)[:400]
                else:
                    detail = f"status={getattr(response, 'status_code', '?')}"
            logger.warning(
                "Realtime WS connect attempt=%s call_id=%s headers=%s err=%s detail=%s",
                attempt,
                call_id,
                list(headers.keys()),
                exc,
                detail,
            )
            await asyncio.sleep(0.2 * attempt)

    raise RuntimeError(
        f"Realtime WS failed for call_id={call_id} after retries: {last_err}. "
        "Accept 200 + WS 404 usually means OpenAI credits/project mismatch. "
        "Also subscribe the webhook to live.transport.incoming (Live SIP works here)."
    ) from last_err


async def run_realtime_session(
    settings: Settings,
    call_id: str,
    event: dict[str, Any] | None = None,
    *,
    call_row_id: UUID | None = None,
    tenant_id: str | None = None,
    instructions: str | None = None,
    greeting: str | None = None,
    enabled_tools: list[str] | None = None,
    ws: Any | None = None,
) -> None:
    """
    Sideband WebSocket for a SIP Realtime call.
    Speaks the greeting, runs tools, persists transcript lines.
    Pass ``ws`` if already connected (preferred: connect before /accept).
    """
    session_instructions = instructions or settings.ai_instructions
    spoken_greeting = (
        greeting
        or settings.ai_greeting
        or "Thank you for calling. How can I help you today?"
    )
    session_tools = await filter_active_tool_schemas(enabled_tools)
    enabled_set = (
        {n for n in enabled_tools if n} if enabled_tools is not None else None
    )

    tool_hint = (
        " LANGUAGE: First turn only ask Hindi or English, then WAIT and briefly confirm."
        " The moment they pick a language, LOCK to it for the rest of the call —"
        " Hindi means reply only in simple Hindi/Hinglish; English means only English."
        " Never ignore their choice and continue in the other language."
        " Right after language is confirmed, call lookup_caller (use the call mobile)."
        " VALIDATE before create_lead: read back name, mobile digits, and email spelling;"
        " get a clear yes. Re-ask if unclear. Do not save unconfirmed values."
        " If registered, acknowledge prior contact, confirm known name/email/mobile,"
        " ask missing ones one at a time with a short natural pause, then ask current need."
        " If new, after validated name+mobile(+email), collect other lead fields, then create_lead."
        " Speak like a warm human receptionist — short turns, wait for answers, do not rush."
        " Use search_knowledge for FAQ/process questions."
        " If the user asks for a person or you are unsure, call transfer_to_human."
        " Never invent application IDs, prices, or legal promises."
    )
    if "lookup_caller" not in (session_instructions or ""):
        session_instructions = f"{session_instructions}{tool_hint}"
    elif "LANGUAGE:" not in (session_instructions or ""):
        session_instructions = (
            f"{session_instructions} LANGUAGE: After they choose Hindi or English, "
            "lock to that language for every following reply."
        )

    locked_language: str | None = None

    if ws is None:
        ws = await connect_realtime_ws(settings, call_id)

    try:
        # Register tools + bilingual transcription. Do not touch audio.format
        # (SIP negotiates codec/SRTP).
        from app.voice.cost_profile import realtime_truncation_payload

        session_body: dict = {
            "type": "realtime",
            "instructions": session_instructions,
            "tools": session_tools or REALTIME_TOOLS,
            "tool_choice": "auto",
            "output_modalities": ["audio"],
            "audio": {
                "input": {
                    "transcription": {
                        "model": "gpt-4o-transcribe",
                        "language": "hi",
                        "prompt": (
                            "Indian phone call. Caller may answer Hindi or "
                            "English. Expect words like Hindi, English, "
                            "Namaste, ji, haan, theek hai."
                        ),
                    }
                },
                "output": {"voice": settings.openai_voice or "alloy"},
            },
        }
        truncation = realtime_truncation_payload(settings)
        if truncation:
            session_body["truncation"] = truncation
        await ws.send(
            json.dumps({"type": "session.update", "session": session_body})
        )

        await ws.send(
            json.dumps(
                {
                    "type": "response.create",
                    "response": {
                        "instructions": (
                            f"Say to the caller out loud exactly: {spoken_greeting} "
                            "Then wait silently for their language choice — do not ask more yet."
                        ),
                        "output_modalities": ["audio"],
                    },
                }
            )
        )
        logger.info("Greeting queued call_id=%s voice=%s", call_id, settings.openai_voice)
        if call_row_id and tenant_id:
            await append_transcript(
                call_id=call_row_id,
                tenant_id=tenant_id,
                role="assistant",
                text=spoken_greeting,
            )

        async for raw in ws:
            try:
                message = json.loads(raw)
            except json.JSONDecodeError:
                continue

            event_type = message.get("type")
            if event_type in {
                "response.done",
                "response.output_audio.done",
                "response.output_audio_transcript.done",
                "conversation.item.input_audio_transcription.completed",
                "error",
                "response.function_call_arguments.done",
            }:
                logger.info("Realtime event call_id=%s type=%s", call_id, event_type)

            if event_type == "response.done":
                response = message.get("response") or {}
                usage = response.get("usage") or {}
                out_details = usage.get("output_token_details") or {}
                logger.info(
                    "Realtime response.done call_id=%s status=%s audio_tokens=%s "
                    "text_tokens=%s status_details=%s",
                    call_id,
                    response.get("status"),
                    out_details.get("audio_tokens"),
                    out_details.get("text_tokens"),
                    response.get("status_details") or response.get("status_details"),
                )
                if call_row_id and usage:
                    await record_openai_usage(
                        call_id=call_row_id, usage=usage, api="realtime"
                    )

            if event_type == "conversation.item.input_audio_transcription.completed":
                transcript = message.get("transcript") or message.get("text")
                if transcript and call_row_id and tenant_id:
                    await append_transcript(
                        call_id=call_row_id,
                        tenant_id=tenant_id,
                        role="user",
                        text=str(transcript),
                    )
                if transcript and locked_language is None:
                    detected = detect_language_preference(str(transcript))
                    if detected:
                        locked_language = detected
                        lock_text = language_lock_instructions(detected)
                        session_instructions = f"{session_instructions}\n\n{lock_text}"
                        await ws.send(
                            json.dumps(
                                {
                                    "type": "session.update",
                                    "session": {
                                        "type": "realtime",
                                        "instructions": session_instructions,
                                        "audio": {
                                            "input": {
                                                "transcription": {
                                                    "model": "gpt-4o-transcribe",
                                                    "language": detected,
                                                    "prompt": (
                                                        "Indian phone receptionist call. "
                                                        "Caller is speaking "
                                                        + (
                                                            "Hindi/Hinglish."
                                                            if detected == "hi"
                                                            else "English."
                                                        )
                                                    ),
                                                }
                                            }
                                        },
                                    },
                                }
                            )
                        )
                        logger.info(
                            "Language locked call_id=%s lang=%s transcript=%s",
                            call_id,
                            detected,
                            str(transcript)[:80],
                        )

            if event_type == "response.done":
                # Prefer function_call_arguments.done for tools — handling both
                # causes conversation_already_has_active_response and broken audio.
                if call_row_id and tenant_id:
                    assistant_text = _assistant_text_from_response(message)
                    if assistant_text and assistant_text != spoken_greeting:
                        await append_transcript(
                            call_id=call_row_id,
                            tenant_id=tenant_id,
                            role="assistant",
                            text=assistant_text,
                        )

            if event_type == "response.function_call_arguments.done":
                item = {
                    "name": message.get("name"),
                    "call_id": message.get("call_id"),
                    "arguments": message.get("arguments"),
                    "type": "function_call",
                }
                await _handle_tool_call(
                    settings=settings,
                    ws=ws,
                    item=item,
                    call_id=call_id,
                    call_row_id=call_row_id,
                    tenant_id=tenant_id,
                    enabled_tools=enabled_set,
                )

            if event_type == "error":
                err = (message.get("error") or {}) if isinstance(message, dict) else {}
                code = err.get("code") if isinstance(err, dict) else None
                if code == "conversation_already_has_active_response":
                    logger.warning(
                        "Realtime busy call_id=%s — skipping overlapping response.create",
                        call_id,
                    )
                else:
                    logger.error("Realtime error call_id=%s payload=%s", call_id, message)
            if (
                event_type == "response.done"
                and message.get("response", {}).get("status") == "failed"
            ):
                break

            await asyncio.sleep(0)
    finally:
        try:
            await ws.close()
        except Exception:
            pass
        logger.info("Realtime WS closed call_id=%s", call_id)
