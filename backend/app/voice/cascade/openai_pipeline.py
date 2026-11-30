"""OpenAI ASR → LLM (+ tools) → TTS helpers for Economy cascade (Phase 2)."""

from __future__ import annotations

import json
import logging
import re
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

import httpx

from app.config import Settings
from app.integrations.openai_client import OPENAI_API_BASE, _auth_headers
from app.voice.cascade.audio import pcm16_to_wav

logger = logging.getLogger(__name__)

# Compact runtime addendum — does NOT replace AI_INSTRUCTIONS / agent prompt.
CASCADE_RUNTIME = (
    "PHONE RUNTIME (IID bilingual assistant):\n"
    "- One short warm spoken turn. Mirror Hindi / Hinglish / English. Never robotic.\n"
    "- If caller states purpose first, acknowledge then still collect NAME → MOBILE → "
    "EMAIL → confirm → lookup_caller → create_lead (claim save only after tool ok).\n"
    "- Never re-ask name/mobile/email once collected. Never reset on mid-call Namaste.\n"
    "- After save: open-ended purpose only ('kis tarah ki assistance…'). "
    "Examples only if unsure — never list all 12; NEVER suggest Membership or PMEGP "
    "unless the caller asked. Then update_lead with their actual requirement.\n"
    "- IID facts ONLY via search_knowledge hits. If hits empty / tool fails: say "
    "confirmed details nahi hain and offer team follow-up. NEVER invent prices, "
    "fees, schemes, eligibility, addresses, or phone numbers from memory or "
    "section names. After every answer: Aur aap kya jaanna chahenge?\n"
    "- Do not describe IID as a government department."
)

PHONE_STYLE = CASCADE_RUNTIME  # back-compat for tests

ToolExecutor = Callable[[str, dict[str, Any]], Awaitable[dict[str, Any]]]

_http: httpx.AsyncClient | None = None


def _client() -> httpx.AsyncClient:
    global _http
    if _http is None or _http.is_closed:
        _http = httpx.AsyncClient(
            timeout=httpx.Timeout(45.0, connect=10.0),
            limits=httpx.Limits(max_keepalive_connections=8, max_connections=16),
        )
    return _http


def clamp_spoken(
    text: str, *, max_words: int = 12, first_sentence: bool = True
) -> str:
    """Hard-cap TTS length so PSTN turns stay snappy.

    ``first_sentence=True`` (default) keeps LLM replies short.
    Greetings must pass ``first_sentence=False`` or the language-choice
    question after the first period is dropped on the phone.
    """
    raw = (text or "").strip()
    if not raw:
        return ""
    if first_sentence:
        for sep in (".", "!", "?", "।"):
            if sep in raw:
                head, _, _rest = raw.partition(sep)
                raw = (head + sep).strip()
                break
    words = re.findall(r"\S+", raw)
    if len(words) > max_words:
        raw = " ".join(words[:max_words]).rstrip(",;:") + (
            "." if not raw.endswith((".", "!", "?", "।")) else ""
        )
    return raw


def _to_chat_tools(schemas: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Realtime flat schemas → Chat Completions tools[]."""
    out: list[dict[str, Any]] = []
    for raw in schemas:
        if not isinstance(raw, dict):
            continue
        if raw.get("type") == "function" and isinstance(raw.get("function"), dict):
            out.append(raw)
            continue
        name = raw.get("name")
        if not name:
            continue
        out.append(
            {
                "type": "function",
                "function": {
                    "name": name,
                    "description": raw.get("description") or "",
                    "parameters": raw.get("parameters")
                    or {"type": "object", "properties": {}},
                },
            }
        )
    return out


async def transcribe_pcm(
    settings: Settings,
    pcm: bytes,
    *,
    sample_rate: int,
) -> str:
    """POST /v1/audio/transcriptions with a WAV-wrapped utterance."""
    model = (
        getattr(settings, "openai_cascade_asr_model", None) or "gpt-4o-mini-transcribe"
    ).strip()
    wav = pcm16_to_wav(pcm, sample_rate=sample_rate)
    headers = _auth_headers(settings, json_body=False)
    headers.pop("Content-Type", None)
    files = {"file": ("utterance.wav", wav, "audio/wav")}
    data: dict[str, str] = {
        "model": model,
        "response_format": "json",
        "prompt": (
            "Phone call in India. Caller may speak Hindi, Hinglish, or English. "
            "Short answers like Hindi, English, Haan, Yes, Ji are valid. "
            "Transcribe exactly what was said."
        ),
    }
    url = f"{OPENAI_API_BASE}/audio/transcriptions"
    resp = await _client().post(url, headers=headers, files=files, data=data)
    if resp.status_code >= 400:
        logger.error(
            "Cascade ASR failed status=%s body=%s",
            resp.status_code,
            resp.text[:400],
        )
        resp.raise_for_status()
    payload = resp.json() if resp.content else {}
    text = str(payload.get("text") or "").strip()
    logger.info("Cascade ASR model=%s chars=%s text=%s", model, len(text), text[:80])
    return text


async def chat_reply(
    settings: Settings,
    *,
    instructions: str,
    history: list[dict[str, str]],
    user_text: str,
    tool_schemas: list[dict[str, Any]] | None = None,
    execute_tool: ToolExecutor | None = None,
    max_tool_rounds: int = 2,
) -> str:
    """
    POST /v1/chat/completions for a short phone turn.

    Agent instructions (AI_INSTRUCTIONS / studio) are primary; CASCADE_RUNTIME
    only constrains spoken length + tool use on the phone path.
    """
    model = (settings.openai_responses_model or "gpt-4.1-mini").strip()
    agent = (instructions or "").strip()
    system = f"{agent}\n\n{CASCADE_RUNTIME}".strip() if agent else CASCADE_RUNTIME
    messages: list[dict[str, Any]] = [{"role": "system", "content": system}]
    for item in history[-8:]:
        role = item.get("role")
        content = (item.get("content") or "").strip()
        if role in {"user", "assistant"} and content:
            messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": user_text})

    tools = _to_chat_tools(tool_schemas or [])
    use_tools = bool(tools and execute_tool)
    url = f"{OPENAI_API_BASE}/chat/completions"

    for round_i in range(max(1, max_tool_rounds + 1)):
        body: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": 0.25,
            "max_tokens": 90 if use_tools else 45,
        }
        if use_tools:
            body["tools"] = tools
            body["tool_choice"] = "auto"

        resp = await _client().post(url, headers=_auth_headers(settings), json=body)
        if resp.status_code >= 400:
            logger.error(
                "Cascade LLM failed status=%s body=%s",
                resp.status_code,
                resp.text[:400],
            )
            resp.raise_for_status()
        payload = resp.json() if resp.content else {}
        choices = payload.get("choices") if isinstance(payload, dict) else None
        if not isinstance(choices, list) or not choices:
            return ""
        msg = choices[0].get("message") if isinstance(choices[0], dict) else {}
        if not isinstance(msg, dict):
            return ""

        tool_calls = msg.get("tool_calls") if use_tools else None
        if isinstance(tool_calls, list) and tool_calls and execute_tool:
            messages.append(
                {
                    "role": "assistant",
                    "content": msg.get("content"),
                    "tool_calls": tool_calls,
                }
            )
            for tc in tool_calls:
                if not isinstance(tc, dict):
                    continue
                fn = tc.get("function") if isinstance(tc.get("function"), dict) else {}
                name = str((fn or {}).get("name") or "").strip()
                raw_args = (fn or {}).get("arguments") or "{}"
                try:
                    args = json.loads(raw_args) if isinstance(raw_args, str) else {}
                except json.JSONDecodeError:
                    args = {}
                if not isinstance(args, dict):
                    args = {}
                logger.info(
                    "Cascade tool call round=%s name=%s", round_i, name or "?"
                )
                try:
                    result = await execute_tool(name, args)
                except Exception as exc:
                    logger.exception("Cascade tool failed name=%s", name)
                    result = {"ok": False, "error": str(exc)}
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": str(tc.get("id") or name),
                        "content": json.dumps(result, default=str)[:2500],
                    }
                )
            # Nudge next completion to speak briefly after tools.
            messages.append(
                {
                    "role": "user",
                    "content": (
                        "Now say ONE short spoken sentence to the caller "
                        "(max 15 words) following the agent rules."
                    ),
                }
            )
            continue

        text = clamp_spoken(str(msg.get("content") or ""))
        logger.info("Cascade LLM model=%s chars=%s tools=%s", model, len(text), use_tools)
        return text

    logger.warning("Cascade LLM tool rounds exhausted")
    return "Ek second — phir se boliye?"


def _tts_body(settings: Settings, text: str) -> dict[str, Any]:
    model = (
        getattr(settings, "openai_cascade_tts_model", None) or "gpt-4o-mini-tts"
    ).strip()
    voice = (settings.openai_voice or "marin").strip() or "marin"
    body: dict[str, Any] = {
        "model": model,
        "input": text[:4096],
        "voice": voice,
        "response_format": "pcm",
    }
    if "mini-tts" in model or model.startswith("gpt-"):
        body["instructions"] = (
            "Indian woman receptionist on a phone call. "
            "Speak quickly, warmly, clearly. No long pauses."
        )
    return body


async def synthesize_speech(
    settings: Settings,
    text: str,
) -> tuple[bytes, int]:
    """POST /v1/audio/speech → full raw PCM16 (24 kHz)."""
    spoken = clamp_spoken(text or "")
    if not spoken:
        return b"", 24000
    sample_rate = int(
        getattr(settings, "voice_cascade_tts_sample_rate", None) or 24000
    )
    body = _tts_body(settings, spoken)
    url = f"{OPENAI_API_BASE}/audio/speech"
    resp = await _client().post(url, headers=_auth_headers(settings), json=body)
    if resp.status_code >= 400:
        logger.error(
            "Cascade TTS failed status=%s body=%s",
            resp.status_code,
            resp.text[:400],
        )
        resp.raise_for_status()
    pcm = resp.content or b""
    logger.info(
        "Cascade TTS model=%s voice=%s bytes=%s rate=%s",
        body.get("model"),
        body.get("voice"),
        len(pcm),
        sample_rate,
    )
    return pcm, sample_rate


async def synthesize_speech_stream(
    settings: Settings,
    text: str,
) -> AsyncIterator[bytes]:
    """Stream PCM16 from /v1/audio/speech for early playAudio."""
    spoken = clamp_spoken(text or "")
    if not spoken:
        return
    body = _tts_body(settings, spoken)
    url = f"{OPENAI_API_BASE}/audio/speech"
    headers = _auth_headers(settings)
    logger.info(
        "Cascade TTS stream start model=%s chars=%s", body.get("model"), len(spoken)
    )
    async with _client().stream("POST", url, headers=headers, json=body) as resp:
        if resp.status_code >= 400:
            err = (await resp.aread())[:400]
            logger.error(
                "Cascade TTS stream failed status=%s body=%s",
                resp.status_code,
                err,
            )
            resp.raise_for_status()
        total = 0
        async for chunk in resp.aiter_bytes():
            if chunk:
                total += len(chunk)
                yield chunk
        logger.info("Cascade TTS stream done bytes=%s", total)
