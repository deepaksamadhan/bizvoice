"""OpenAI Live SIP sideband (outbound Place call)."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any
from uuid import UUID

import websockets

from app.config import Settings
from app.integrations.openai_client import (
    _live_backend_instructions,
    _project_headers,
)
from app.integrations.ssl_util import openai_ssl_context
from app.tools.registry import execute_registered_tool, filter_active_tool_schemas
from app.voice.persist import append_transcript

logger = logging.getLogger(__name__)


async def _handle_live_function_call(
    *,
    settings: Settings,
    ws: Any,
    item: dict[str, Any],
    session_id: str,
    call_row_id: UUID | None,
    tenant_id: str | None,
    enabled_tools: set[str] | None,
) -> None:
    name = str(item.get("name") or "")
    call_item_id = str(item.get("call_id") or item.get("id") or "")
    raw_args = item.get("arguments") or "{}"
    try:
        args = json.loads(raw_args) if isinstance(raw_args, str) else (raw_args or {})
    except json.JSONDecodeError:
        args = {}

    logger.info(
        "Live tool call session_id=%s name=%s args=%s",
        session_id,
        name,
        json.dumps(args, default=str)[:300],
    )

    if not tenant_id:
        result: dict[str, Any] = {"ok": False, "error": f"Unknown or unavailable tool: {name}"}
    else:
        result = await execute_registered_tool(
            settings=settings,
            tenant_id=tenant_id,
            tool_name=name,
            arguments=args if isinstance(args, dict) else {},
            enabled_tools=enabled_tools,
            voice_call_id=call_row_id,
            call_context={
                "provider_call_id": session_id,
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
                "type": "response.item.create",
                "item": {
                    "type": "function_call_output",
                    "call_id": call_item_id,
                    "output": json.dumps(result),
                },
            }
        )
    )
    await ws.send(json.dumps({"type": "response.create"}))


def _nested_response_event(message: dict[str, Any]) -> dict[str, Any] | None:
    if message.get("type") != "response.event":
        return None
    nested = message.get("event")
    return nested if isinstance(nested, dict) else None


async def run_live_session(
    settings: Settings,
    session_id: str,
    *,
    call_row_id: UUID | None = None,
    tenant_id: str | None = None,
    instructions: str | None = None,
    greeting: str | None = None,
    enabled_tools: list[str] | None = None,
    direction: str = "outbound",
) -> str:
    """
    Sideband WebSocket for a Live SIP session (outbound Place call or inbound).
    Attach only — do not send session.start. Greet after transport.answered.

    Returns final status: ``completed``, ``failed``, or ``missed``.
    """
    if not settings.openai_api_key:
        raise RuntimeError("OPENAI_API_KEY is not set")

    ws_url = f"wss://api.openai.com/v1/live/sessions/{session_id}/attach"
    headers = {
        "Authorization": f"Bearer {settings.openai_api_key}",
        **_project_headers(settings),
    }
    spoken_greeting = (
        greeting
        or settings.ai_greeting
        or "Thank you for calling. How can I help you today?"
    )
    is_inbound = direction == "inbound"
    enabled_set = (
        {n for n in enabled_tools if n} if enabled_tools is not None else None
    )
    tool_schemas = await filter_active_tool_schemas(enabled_tools)
    backend_instructions = _live_backend_instructions(instructions, settings)
    logger.info(
        "Opening Live sideband session_id=%s tools=%s",
        session_id,
        [t.get("name") for t in tool_schemas],
    )

    greeted = False
    answered = False
    failed = False
    handled_tool_calls: set[str] = set()

    async with websockets.connect(
        ws_url,
        additional_headers=headers,
        ssl=openai_ssl_context(),
        max_size=8 * 1024 * 1024,
        ping_interval=20,
        ping_timeout=20,
    ) as ws:
        # Reinforce RAG tools on the Responses backend after attach.
        if tool_schemas:
            await ws.send(
                json.dumps(
                    {
                        "type": "session.update",
                        "session": {
                            "delegation": {
                                "type": "responses",
                                "responses": {
                                    "instructions": backend_instructions,
                                    "tools": [
                                        {
                                            "type": "function",
                                            "name": t.get("name"),
                                            "description": t.get("description") or "",
                                            "parameters": t.get("parameters")
                                            or {
                                                "type": "object",
                                                "properties": {},
                                            },
                                        }
                                        for t in tool_schemas
                                        if t.get("name")
                                    ],
                                    "tool_choice": "auto",
                                    "parallel_tool_calls": True,
                                },
                            }
                        },
                    }
                )
            )

        async for raw in ws:
            try:
                message = json.loads(raw)
            except json.JSONDecodeError:
                continue

            event_type = message.get("type")
            if event_type in {
                "transport.ringing",
                "transport.answered",
                "transport.failed",
                "session.closed",
                "error",
                "response.event",
                "session.delegation.created",
                "session.updated",
            }:
                logger.info("Live event session_id=%s type=%s", session_id, event_type)

            if event_type == "session.delegation.created":
                logger.info(
                    "Live delegation created session_id=%s target=%s id=%s",
                    session_id,
                    message.get("target"),
                    message.get("delegation_id") or message.get("id"),
                )

            if event_type == "transport.failed":
                failed = True
                logger.error(
                    "Live transport.failed session_id=%s payload=%s",
                    session_id,
                    message,
                )
                break

            if event_type == "error":
                logger.error("Live error session_id=%s payload=%s", session_id, message)

            if event_type == "session.closed":
                reason = message.get("reason")
                logger.info(
                    "Live session.closed session_id=%s reason=%s answered=%s",
                    session_id,
                    reason,
                    answered,
                )
                break

            if event_type == "transport.answered" and not greeted:
                answered = True
                greeted = True
                if call_row_id:
                    from app.db.models import VoiceCall
                    from app.db.session import AsyncSessionLocal

                    async with AsyncSessionLocal() as session:
                        row = await session.get(VoiceCall, call_row_id)
                        if row is not None:
                            row.status = "active"
                            await session.commit()
                greet_hint = (
                    "The inbound caller is connected. Greet them now by saying "
                    if is_inbound
                    else "The callee just answered. Greet them now by saying "
                )
                await ws.send(
                    json.dumps(
                        {
                            "type": "session.commentary.append",
                            "delegation_id": None,
                            "content": (
                                f"{greet_hint}exactly: {spoken_greeting} "
                                "After language is set, for any scheme/FAQ/company "
                                "question you must delegate to the backend so it can "
                                "call search_knowledge."
                            ),
                        }
                    )
                )
                if call_row_id and tenant_id:
                    await append_transcript(
                        call_id=call_row_id,
                        tenant_id=tenant_id,
                        role="assistant",
                        text=spoken_greeting,
                    )

            if event_type in {
                "input_transcript.delta",
                "conversation.item.input_audio_transcription.completed",
            } and call_row_id and tenant_id:
                delta = (
                    message.get("delta")
                    or message.get("transcript")
                    or message.get("text")
                    or ""
                )
                is_final = bool(
                    message.get("is_final")
                    or event_type.endswith("completed")
                )
                if is_final and delta:
                    await append_transcript(
                        call_id=call_row_id,
                        tenant_id=tenant_id,
                        role="user",
                        text=str(delta),
                    )

            nested = _nested_response_event(message)
            if nested:
                nested_type = nested.get("type")
                if nested_type == "response.output_item.done":
                    item = (
                        nested.get("item")
                        if isinstance(nested.get("item"), dict)
                        else {}
                    )
                    if item.get("type") == "function_call":
                        call_key = str(item.get("call_id") or item.get("id") or "")
                        if call_key and call_key not in handled_tool_calls:
                            handled_tool_calls.add(call_key)
                            await _handle_live_function_call(
                                settings=settings,
                                ws=ws,
                                item=item,
                                session_id=session_id,
                                call_row_id=call_row_id,
                                tenant_id=tenant_id,
                                enabled_tools=enabled_set,
                            )
                elif nested_type == "response.function_call_arguments.done":
                    call_key = str(nested.get("call_id") or "")
                    if call_key and call_key not in handled_tool_calls:
                        handled_tool_calls.add(call_key)
                        item = {
                            "name": nested.get("name"),
                            "call_id": nested.get("call_id"),
                            "arguments": nested.get("arguments"),
                            "type": "function_call",
                        }
                        await _handle_live_function_call(
                            settings=settings,
                            ws=ws,
                            item=item,
                            session_id=session_id,
                            call_row_id=call_row_id,
                            tenant_id=tenant_id,
                            enabled_tools=enabled_set,
                        )

            await asyncio.sleep(0)

    logger.info("Live sideband closed session_id=%s", session_id)
    if failed:
        return "failed"
    if not answered:
        return "missed"
    return "completed"
