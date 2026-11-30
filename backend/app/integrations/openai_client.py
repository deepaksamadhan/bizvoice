"""OpenAI HTTP helpers for Realtime (inbound) and Live SIP (outbound)."""

from __future__ import annotations

import logging
from typing import Any

import httpx

from app.config import Settings

logger = logging.getLogger(__name__)

OPENAI_API_BASE = "https://api.openai.com/v1"


class RealtimeCallNotFoundError(RuntimeError):
    """Accept failed because call_id is missing/expired (common for webhook test events)."""


class OpenAIHttpError(RuntimeError):
    """Non-2xx OpenAI HTTP response with body snippet for operators."""

    def __init__(self, message: str, *, status_code: int, body: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.body = body


def _project_headers(settings: Settings) -> dict[str, str]:
    """Scope requests to the SIP/webhook project (avoids WS 404 after accept)."""
    headers: dict[str, str] = {}
    project = (settings.openai_project_id or "").strip()
    if project:
        headers["OpenAI-Project"] = project
    return headers


def _auth_headers(
    settings: Settings,
    *,
    json_body: bool = True,
    beta: bool = False,
) -> dict[str, str]:
    if not settings.openai_api_key:
        raise RuntimeError("OPENAI_API_KEY is not set in backend/.env")
    headers = {
        "Authorization": f"Bearer {settings.openai_api_key}",
        **_project_headers(settings),
    }
    if json_body:
        headers["Content-Type"] = "application/json"
        # SIP accept/hangup/refer docs do not use OpenAI-Beta; Beta can soft-break sessions.
        if beta:
            headers["OpenAI-Beta"] = "realtime=v1"
    return headers


def _live_headers(settings: Settings) -> dict[str, str]:
    if not settings.openai_api_key:
        raise RuntimeError("OPENAI_API_KEY is not set in backend/.env")
    return {
        "Authorization": f"Bearer {settings.openai_api_key}",
        "Content-Type": "application/json",
        **_project_headers(settings),
    }


def realtime_ws_headers(settings: Settings) -> dict[str, str]:
    """Headers for wss://…/v1/realtime?call_id=… (docs: Authorization + project only)."""
    if not settings.openai_api_key:
        raise RuntimeError("OPENAI_API_KEY is not set in backend/.env")
    return {
        "Authorization": f"Bearer {settings.openai_api_key}",
        **_project_headers(settings),
    }


def extract_sip_project_id(event: dict[str, Any] | None) -> str | None:
    """Project id from SIP To/Request-URI when URI user is proj_…"""
    if not event or not isinstance(event, dict):
        return None
    data = event.get("data")
    if not isinstance(data, dict):
        return None
    headers = data.get("sip_headers")
    if not isinstance(headers, list):
        return None
    for item in headers:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").lower()
        if name not in {"to", "request-uri", "x-openai-project"}:
            continue
        value = str(item.get("value") or "")
        # sip:proj_xxx@sip.api.openai.com or <sip:proj_xxx@...>
        for token in value.replace("<", " ").replace(">", " ").replace('"', " ").split():
            local = token.split("@", 1)[0]
            local = local.split(":", 1)[-1] if ":" in local else local
            if local.startswith("proj_"):
                return local
    return None


def _raise_http(response: httpx.Response, *, op: str) -> None:
    body = (response.text or "")[:800]
    raise OpenAIHttpError(
        f"{op} failed status={response.status_code}: {body[:300]}",
        status_code=response.status_code,
        body=body,
    )


def normalize_sip_provider_url(raw: str) -> str:
    """Normalize Vobiz SIP domain into sips:host:5061 form required by Live SIP."""
    value = (raw or "").strip()
    if not value:
        return ""
    # Strip accidental schemes / path / params
    lowered = value.lower()
    if lowered.startswith("sips:"):
        hostport = value[5:]
    elif lowered.startswith("sip:"):
        hostport = value[4:]
    else:
        hostport = value
    hostport = hostport.split(";")[0].split("/")[0].strip()
    if not hostport:
        return ""
    if ":" not in hostport:
        hostport = f"{hostport}:5061"
    return f"sips:{hostport}"


_PLACEHOLDER_SIP_PASSWORDS = {
    "yoursecurepass1!",
    "password",
    "changeme",
    "secret",
    "sip_password",
    "your_password",
}


def require_outbound_sip_config(settings: Settings) -> tuple[str, str, str]:
    provider_url = normalize_sip_provider_url(settings.vobiz_sip_provider_url)
    username = (settings.vobiz_sip_username or "").strip()
    password = (settings.vobiz_sip_password or "").strip()
    missing = [
        name
        for name, ok in (
            ("VOBIZ_SIP_PROVIDER_URL", bool(provider_url)),
            ("VOBIZ_SIP_USERNAME", bool(username)),
            ("VOBIZ_SIP_PASSWORD", bool(password)),
        )
        if not ok
    ]
    if missing:
        raise ValueError(
            "Outbound Live SIP requires "
            + ", ".join(missing)
            + ". Create a Vobiz Outbound Trunk + credential, then set "
            "VOBIZ_SIP_PROVIDER_URL=sips:<trunk-id>.sip.vobiz.ai:5061 plus username/password."
        )
    if password.lower() in _PLACEHOLDER_SIP_PASSWORDS:
        # Warn only — some setups literally use the docs sample as the trunk
        # password. Hard-blocking caused false 400s on Place call.
        logger.warning(
            "VOBIZ_SIP_PASSWORD looks like a docs sample value. If the handset "
            "never rings, replace it with the real Outbound Trunk credential "
            "from the Vobiz console (trunk=%s user=%s).",
            provider_url,
            username,
        )
    return provider_url, username, password


async def accept_realtime_call(
    settings: Settings,
    call_id: str,
    *,
    instructions: str | None = None,
    tools: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """
    Accept an inbound Realtime SIP call.
    POST /v1/realtime/calls/{call_id}/accept
    """
    # Prefer official SDK so OpenAI-Project is applied the same way as Live SIP.
    try:
        from openai import AsyncOpenAI

        client = AsyncOpenAI(
            api_key=settings.openai_api_key,
            project=(settings.openai_project_id or None) or None,
        )
        kwargs: dict[str, Any] = {
            "type": "realtime",
            "model": settings.openai_realtime_model or "gpt-realtime-2.1",
            "instructions": instructions or settings.ai_instructions,
            # SIP: never set audio.format — codec is negotiated. Force spoken output.
            "output_modalities": ["audio"],
            "audio": {"output": {"voice": settings.openai_voice or "alloy"}},
        }
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"
        await client.realtime.calls.accept(call_id, **kwargs)
        logger.info(
            "accept_realtime_call ok (sdk) call_id=%s model=%s project=%s",
            call_id,
            kwargs["model"],
            (settings.openai_project_id or "")[:24],
        )
        return {"ok": True, "call_id": call_id}
    except Exception as sdk_exc:
        # Fall through to raw HTTP for clearer status handling / older SDKs.
        msg = str(sdk_exc).lower()
        if "404" in msg or "not found" in msg or "503" in msg:
            raise RealtimeCallNotFoundError(
                f"call_id={call_id} not available ({sdk_exc})"
            ) from sdk_exc
        logger.warning(
            "accept_realtime_call sdk failed call_id=%s err=%s — trying httpx",
            call_id,
            sdk_exc,
        )

    url = f"{OPENAI_API_BASE}/realtime/calls/{call_id}/accept"
    payload: dict[str, Any] = {
        "type": "realtime",
        "model": settings.openai_realtime_model or "gpt-realtime-2.1",
        "instructions": instructions or settings.ai_instructions,
        "output_modalities": ["audio"],
        "audio": {"output": {"voice": settings.openai_voice}},
    }
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(
            url,
            headers=_auth_headers(settings, beta=False),
            json=payload,
        )
        if response.status_code in {404, 503}:
            raise RealtimeCallNotFoundError(
                f"call_id={call_id} not available (status={response.status_code})"
            )
        if response.status_code >= 400:
            logger.error(
                "accept_realtime_call failed call_id=%s status=%s body=%s",
                call_id,
                response.status_code,
                response.text[:500],
            )
            _raise_http(response, op="accept_realtime_call")
        logger.info(
            "accept_realtime_call ok call_id=%s model=%s project=%s body_len=%s",
            call_id,
            settings.openai_realtime_model,
            (settings.openai_project_id or "")[:24],
            len(response.content or b""),
        )
        if response.content:
            return response.json()
        return {"ok": True, "call_id": call_id}


async def accept_live_inbound_session(
    settings: Settings,
    session_id: str,
    *,
    instructions: str | None = None,
    greeting: str | None = None,
    tools: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """
    Accept an inbound Live SIP call.
    POST /v1/live/sessions/{session_id}/accept
    """
    spoken = (greeting or settings.ai_greeting or "Hello.").strip()
    frontend = _live_frontend_instructions(spoken_greeting=spoken, inbound=True)
    backend = _live_backend_instructions(instructions, settings)
    live_tools = _live_function_tools(tools)
    logger.info(
        "accept_live_inbound tools=%s",
        [t.get("name") for t in live_tools],
    )
    payload: dict[str, Any] = {
        "session": {
            "type": "live",
            "model": settings.openai_live_model or "gpt-live-1",
            "instructions": frontend,
            "audio": {"output": {"voice": settings.openai_voice or "alloy"}},
            "delegation": {
                "type": "responses",
                "responses": {
                    "model": settings.openai_responses_model or "gpt-4.1-mini",
                    "instructions": backend,
                    "tools": live_tools,
                    "tool_choice": "auto",
                    "parallel_tool_calls": True,
                },
            },
        }
    }
    url = f"{OPENAI_API_BASE}/live/sessions/{session_id}/accept"
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(url, headers=_live_headers(settings), json=payload)
        if response.status_code in {404, 503}:
            raise RealtimeCallNotFoundError(
                f"session_id={session_id} not available (status={response.status_code})"
            )
        if response.status_code >= 400:
            logger.error(
                "accept_live_inbound failed session_id=%s status=%s body=%s",
                session_id,
                response.status_code,
                response.text[:500],
            )
            _raise_http(response, op="accept_live_inbound")
        logger.info("accept_live_inbound ok session_id=%s", session_id)
        if response.content:
            return response.json()
        return {"ok": True, "session_id": session_id}


async def hangup_realtime_call(settings: Settings, call_id: str) -> None:
    if call_id.startswith("live_"):
        await hangup_live_session(settings, call_id)
        return
    url = f"{OPENAI_API_BASE}/realtime/calls/{call_id}/hangup"
    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.post(url, headers=_auth_headers(settings))
        if response.status_code >= 400:
            logger.warning(
                "hangup_realtime_call failed call_id=%s status=%s body=%s",
                call_id,
                response.status_code,
                response.text[:300],
            )


async def hangup_live_session(settings: Settings, session_id: str) -> None:
    url = f"{OPENAI_API_BASE}/live/sessions/{session_id}/hangup"
    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.post(url, headers=_live_headers(settings))
        if response.status_code >= 400:
            logger.warning(
                "hangup_live_session failed session_id=%s status=%s body=%s",
                session_id,
                response.status_code,
                response.text[:300],
            )


async def refer_realtime_call(
    settings: Settings,
    call_id: str,
    *,
    target_uri: str,
) -> dict[str, Any]:
    """
    SIP REFER / warm transfer to a human.
    Realtime: POST /v1/realtime/calls/{call_id}/refer
    Live:     POST /v1/live/sessions/{session_id}/refer
    """
    if call_id.startswith("live_"):
        return await refer_live_session(settings, call_id, target_uri=target_uri)
    url = f"{OPENAI_API_BASE}/realtime/calls/{call_id}/refer"
    payload = {"target_uri": target_uri}
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(url, headers=_auth_headers(settings), json=payload)
        if response.status_code >= 400:
            logger.error(
                "refer_realtime_call failed call_id=%s status=%s body=%s",
                call_id,
                response.status_code,
                response.text[:500],
            )
            _raise_http(response, op="refer_realtime_call")
        return response.json() if response.content else {"ok": True, "target_uri": target_uri}


async def refer_live_session(
    settings: Settings,
    session_id: str,
    *,
    target_uri: str,
) -> dict[str, Any]:
    url = f"{OPENAI_API_BASE}/live/sessions/{session_id}/refer"
    payload = {"target_uri": target_uri}
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(url, headers=_live_headers(settings), json=payload)
        if response.status_code >= 400:
            logger.error(
                "refer_live_session failed session_id=%s status=%s body=%s",
                session_id,
                response.status_code,
                response.text[:500],
            )
            _raise_http(response, op="refer_live_session")
        return response.json() if response.content else {"ok": True, "target_uri": target_uri}


def _live_function_tools(schemas: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    tools: list[dict[str, Any]] = []
    for schema in schemas or []:
        if not isinstance(schema, dict):
            continue
        name = schema.get("name")
        if not name:
            continue
        tools.append(
            {
                "type": "function",
                "name": str(name),
                "description": schema.get("description") or "",
                "parameters": schema.get("parameters") or {"type": "object", "properties": {}},
            }
        )
    return tools


def _live_frontend_instructions(*, spoken_greeting: str, inbound: bool) -> str:
    """Voice-facing Live prompt — must force delegation for RAG/FAQ."""
    role = (
        "You are Priya answering an inbound phone call."
        if inbound
        else "You are Priya placing an outbound phone call."
    )
    return (
        f"{role} "
        f"When the call is connected, greet by saying exactly: {spoken_greeting} "
        "Keep spoken replies to 1–2 short sentences. "
        "CRITICAL: For ANY question about schemes, products, prices, eligibility, "
        "documents, policies, processes, FAQs, or company facts — you MUST delegate "
        "to the backend immediately. Do NOT invent or guess those answers yourself. "
        "Only handle greetings, language choice (Hindi/English), and collecting simple "
        "personal details (name, mobile, city) without delegation."
    )


def _live_backend_instructions(base: str | None, settings: Settings) -> str:
    """Responses-delegation prompt — must call search_knowledge for facts."""
    core = (base or settings.ai_instructions or "").strip()
    rag = (
        "\n\nRAG RULE (mandatory): For questions about schemes, products, prices, "
        "eligibility, documents, policies, processes, FAQs, or company facts, "
        "call search_knowledge with the caller's question BEFORE answering. "
        "Answer only from tool hits. If hits are empty, say you will connect them "
        "to a human — do not invent facts. Prefer search_knowledge over guessing."
    )
    if "RAG RULE" in core:
        return core
    return f"{core}{rag}"


async def create_outbound_realtime_call(
    settings: Settings,
    *,
    to_e164: str,
    from_e164: str,
    instructions: str | None = None,
    greeting: str | None = None,
    tools: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """
    Start an outbound phone call via OpenAI Live SIP (not Realtime SDP).

    POST /v1/live/sessions with transport.type=sip through the Vobiz outbound trunk.
    Returns session id under both ``id`` and ``session.id`` for sideband attach.
    """
    provider_url, username, password = require_outbound_sip_config(settings)
    to_norm = to_e164 if to_e164.startswith("+") else f"+{to_e164.lstrip('+')}"
    from_norm = from_e164 if from_e164.startswith("+") else f"+{from_e164.lstrip('+')}"
    logger.info(
        "Live SIP dial to=%s from=%s trunk=%s user=%s",
        to_norm,
        from_norm,
        provider_url,
        username,
    )
    spoken = (greeting or settings.ai_greeting or "Hello.").strip()
    frontend = _live_frontend_instructions(spoken_greeting=spoken, inbound=False)
    backend = _live_backend_instructions(instructions, settings)
    live_tools = _live_function_tools(tools)
    logger.info(
        "create_outbound_live_sip tools=%s",
        [t.get("name") for t in live_tools],
    )

    payload: dict[str, Any] = {
        "session": {
            "model": settings.openai_live_model or "gpt-live-1",
            "instructions": frontend,
            "audio": {"output": {"voice": settings.openai_voice or "alloy"}},
            "delegation": {
                "type": "responses",
                "responses": {
                    "model": settings.openai_responses_model or "gpt-4.1-mini",
                    "instructions": backend,
                    "tools": live_tools,
                    "tool_choice": "auto",
                    "parallel_tool_calls": True,
                },
            },
        },
        "transport": {
            "type": "sip",
            "destination": to_norm,
            "trunk": {
                "provider_url": provider_url,
                "auth": {
                    "type": "digest",
                    "username": username,
                    "password": password,
                },
                "caller_number": from_norm,
            },
        },
    }

    url = f"{OPENAI_API_BASE}/live/sessions"
    async with httpx.AsyncClient(timeout=45.0) as client:
        response = await client.post(url, headers=_live_headers(settings), json=payload)
        if response.status_code >= 400:
            logger.error(
                "create_outbound_live_sip failed to=%s status=%s body=%s",
                to_norm,
                response.status_code,
                response.text[:500],
            )
            _raise_http(response, op="create_outbound_live_sip")
        data = response.json() if response.content else {}

    session = data.get("session") if isinstance(data.get("session"), dict) else {}
    session_id = str(session.get("id") or data.get("id") or "").strip()
    if not session_id:
        raise OpenAIHttpError(
            "Live SIP create returned no session.id",
            status_code=200,
            body=str(data)[:500],
        )
    # Normalize for callers that expect Realtime-style id / call_id keys
    return {
        **data,
        "id": session_id,
        "call_id": session_id,
        "session_id": session_id,
    }
