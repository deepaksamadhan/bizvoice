"""OpenAI-compatible chat completions for Sarvam / Mistral / DeepSeek (Economy A/B)."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

import httpx
from sarvamai import AsyncSarvamAI

from app.config import Settings
from app.voice.cascade.openai_pipeline import (
    CASCADE_RUNTIME,
    ToolExecutor,
    _to_chat_tools,
    clamp_spoken,
)

logger = logging.getLogger(__name__)

_http: httpx.AsyncClient | None = None


def _client() -> httpx.AsyncClient:
    global _http
    if _http is None or _http.is_closed:
        _http = httpx.AsyncClient(
            timeout=httpx.Timeout(45.0, connect=20.0),
            limits=httpx.Limits(max_keepalive_connections=8, max_connections=16),
        )
    return _http


def _reset_client() -> None:
    """Drop the shared client so the next call opens a fresh TLS connection."""
    global _http
    _http = None


async def chat_reply_openai_compat(
    *,
    api_key: str,
    base_url: str,
    model: str,
    instructions: str,
    history: list[dict[str, str]],
    user_text: str,
    tool_schemas: list[dict[str, Any]] | None = None,
    execute_tool: ToolExecutor | None = None,
    max_tool_rounds: int = 1,
    provider_label: str = "compat",
) -> str:
    """POST {base}/v1/chat/completions (or {base}/chat/completions)."""
    key = (api_key or "").strip()
    if not key:
        raise ValueError(f"{provider_label} API key required")
    root = (base_url or "").strip().rstrip("/")
    if not root:
        raise ValueError(f"{provider_label} base URL required")
    if root.endswith("/v1") or root.endswith("/v2"):
        url = f"{root}/chat/completions"
    else:
        url = f"{root}/v1/chat/completions"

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
    headers = {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }

    for round_i in range(max(1, max_tool_rounds + 1)):
        body: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": 0.55,
            "max_tokens": 160 if use_tools else 100,
        }
        if use_tools:
            body["tools"] = tools
            body["tool_choice"] = "auto"

        last_exc: Exception | None = None
        payload: dict[str, Any] = {}
        for attempt in range(3):
            try:
                resp = await _client().post(url, headers=headers, json=body)
                if resp.status_code >= 400:
                    logger.error(
                        "Cascade %s LLM failed status=%s body=%s",
                        provider_label,
                        resp.status_code,
                        resp.text[:400],
                    )
                    resp.raise_for_status()
                payload = resp.json() if resp.content else {}
                last_exc = None
                break
            except (httpx.ConnectTimeout, httpx.ConnectError, httpx.ReadTimeout) as exc:
                last_exc = exc
                _reset_client()
                logger.warning(
                    "Cascade %s LLM connect retry attempt=%s err=%s",
                    provider_label,
                    attempt + 1,
                    type(exc).__name__,
                )
                await asyncio.sleep(0.25 * (attempt + 1))
        if last_exc is not None:
            raise last_exc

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
                    "Cascade %s tool call round=%s name=%s",
                    provider_label,
                    round_i,
                    name or "?",
                )
                try:
                    result = await execute_tool(name, args)
                except Exception as exc:
                    logger.exception("Cascade %s tool failed name=%s", provider_label, name)
                    result = {"ok": False, "error": str(exc)}
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": str(tc.get("id") or name),
                        "content": json.dumps(result, default=str)[:2500],
                    }
                )
            messages.append(
                {
                    "role": "user",
                    "content": (
                        "Now speak ONE natural phone line to the caller "
                        "(about 12–22 words). Continue registration or answer. "
                        "No tools talk, no markdown."
                    ),
                }
            )
            continue

        text = clamp_spoken(
            str(msg.get("content") or ""), max_words=28, first_sentence=False
        )
        logger.info(
            "Cascade %s LLM model=%s chars=%s tools=%s",
            provider_label,
            model,
            len(text),
            use_tools,
        )
        return text

    logger.warning("Cascade %s LLM tool rounds exhausted", provider_label)
    return "Ji, ek second — phir se boliye?"


async def chat_reply_mistral(
    settings: Settings,
    *,
    instructions: str,
    history: list[dict[str, str]],
    user_text: str,
    tool_schemas: list[dict[str, Any]] | None = None,
    execute_tool: ToolExecutor | None = None,
) -> str:
    return await chat_reply_openai_compat(
        api_key=getattr(settings, "mistral_api_key", "") or "",
        base_url=getattr(settings, "mistral_base_url", None) or "https://api.mistral.ai",
        model=(getattr(settings, "mistral_model", None) or "mistral-small-4").strip(),
        instructions=instructions,
        history=history,
        user_text=user_text,
        tool_schemas=tool_schemas,
        execute_tool=execute_tool,
        provider_label="mistral",
    )


async def chat_reply_sarvam(
    settings: Settings,
    *,
    instructions: str,
    history: list[dict[str, str]],
    user_text: str,
    tool_schemas: list[dict[str, Any]] | None = None,
    execute_tool: ToolExecutor | None = None,
    max_tool_rounds: int = 1,
) -> str:
    """Sarvam Token Factory via official AsyncSarvamAI (retries on connect blips)."""
    key = (
        (getattr(settings, "sarvam_api_key", None) or "").strip()
        or (getattr(settings, "sarvam_ai_api_key", None) or "").strip()
    )
    if not key:
        raise ValueError("SARVAM_API_KEY required")
    model = (
        getattr(settings, "sarvam_llm_model", None) or "sarvam-105b-conversations"
    ).strip()

    tools = _to_chat_tools(tool_schemas or [])
    use_tools = bool(tools and execute_tool)
    agent = (instructions or "").strip()

    def _pack_receptionist(text: str, budget: int = 9000) -> str:
        """Keep CRM flow + §5–7 RAG/anti-invent rules (old [:6000] dropped them)."""
        raw = (text or "").strip()
        if len(raw) <= budget:
            return raw
        cut = -1
        for marker in (
            "## 5. UNDERSTAND CUSTOMER REQUIREMENT",
            "## 6. IID WEBSITE KNOWLEDGE",
            "## 7. STRICT KNOWLEDGE BASE",
        ):
            i = raw.find(marker)
            if i >= 0:
                cut = i if cut < 0 else min(cut, i)
        if cut < 0:
            return raw[:budget]
        head = raw[:cut]
        # Keep requirement + RAG rules; drop long closing sections if needed.
        end7 = raw.find("## 8.")
        tail = raw[cut:end7] if end7 > cut else raw[cut : cut + 4200]
        goal = raw.find("## YOUR ULTIMATE GOAL")
        if goal > 0:
            tail = (tail + "\n\n" + raw[goal : goal + 420]).strip()
        s4 = head.find("## 4.")
        if s4 > 0 and len(head) > 2600:
            head = head[:850].rstrip() + "\n\n" + head[s4:]
        if len(head) + len(tail) <= budget:
            return (head + "\n\n" + tail).strip()
        remain = max(1200, budget - len(tail) - 8)
        return (head[:remain].rstrip() + "\n\n" + tail).strip()

    # Always keep receptionist RAG/CRM rules; never invent IID facts.
    if agent:
        packed = _pack_receptionist(agent) if not use_tools else agent
        system = f"{packed}\n\n{CASCADE_RUNTIME}".strip()
    else:
        system = CASCADE_RUNTIME
    messages: list[dict[str, Any]] = [{"role": "system", "content": system}]
    for item in history[-6:]:
        role = item.get("role")
        content = (item.get("content") or "").strip()
        if role in {"user", "assistant"} and content:
            messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": user_text})

    client = AsyncSarvamAI(api_subscription_key=key)

    for round_i in range(max(1, max_tool_rounds + 1)):
        kwargs: dict[str, Any] = {
            "messages": messages,
            "model": model,
            "temperature": 0.45,
            # Was 28/48 — crushed registration replies to ~14 chars on phone.
            "max_tokens": 160 if use_tools else 100,
        }
        if use_tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"

        response = None
        last_exc: Exception | None = None
        # Soft-timeout: do NOT retry — a second 7s wait is dead air on the call.
        try:
            response = await asyncio.wait_for(
                client.chat.completions_v2(**kwargs),
                timeout=4.5,
            )
        except asyncio.TimeoutError as exc:
            last_exc = exc
            logger.warning(
                "Cascade sarvam LLM soft-timeout model=%s",
                model,
            )
        except (httpx.ConnectTimeout, httpx.ConnectError, httpx.ReadTimeout) as exc:
            # One quick connect retry only.
            last_exc = exc
            logger.warning(
                "Cascade sarvam LLM connect retry err=%s",
                type(exc).__name__,
            )
            try:
                await asyncio.sleep(0.12)
                response = await asyncio.wait_for(
                    client.chat.completions_v2(**kwargs),
                    timeout=4.0,
                )
                last_exc = None
            except Exception as retry_exc:
                last_exc = retry_exc
        except Exception as exc:
            name = type(exc).__name__
            if "Timeout" in name or "Connect" in name:
                last_exc = exc
                logger.warning("Cascade sarvam LLM transport err=%s", name)
            else:
                raise
        if last_exc is not None:
            raise last_exc
        if response is None:
            return ""

        choices = getattr(response, "choices", None) or []
        if not choices:
            return ""
        choice0 = choices[0]
        msg = getattr(choice0, "message", None)
        if msg is None:
            return ""

        tool_calls = getattr(msg, "tool_calls", None) if use_tools else None
        if tool_calls and execute_tool:
            serialized_calls: list[dict[str, Any]] = []
            for tc in tool_calls:
                fn = getattr(tc, "function", None)
                serialized_calls.append(
                    {
                        "id": getattr(tc, "id", None),
                        "type": "function",
                        "function": {
                            "name": getattr(fn, "name", None) if fn else None,
                            "arguments": getattr(fn, "arguments", "{}") if fn else "{}",
                        },
                    }
                )
            messages.append(
                {
                    "role": "assistant",
                    "content": getattr(msg, "content", None),
                    "tool_calls": serialized_calls,
                }
            )
            for tc in serialized_calls:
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
                    "Cascade sarvam tool call round=%s name=%s",
                    round_i,
                    name or "?",
                )
                try:
                    result = await execute_tool(name, args)
                except Exception as exc:
                    logger.exception("Cascade sarvam tool failed name=%s", name)
                    result = {"ok": False, "error": str(exc)}
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": str(tc.get("id") or name),
                        "content": json.dumps(result, default=str)[:2500],
                    }
                )
            messages.append(
                {
                    "role": "user",
                    "content": (
                        "Now speak ONE natural phone line to the caller "
                        "(about 12–22 words). Continue registration or answer. "
                        "No tools talk, no markdown."
                    ),
                }
            )
            continue

        text = clamp_spoken(
            str(getattr(msg, "content", None) or ""),
            max_words=28,
            first_sentence=False,
        )
        logger.info(
            "Cascade sarvam LLM model=%s chars=%s tools=%s",
            model,
            len(text),
            use_tools,
        )
        return text

    logger.warning("Cascade sarvam LLM tool rounds exhausted")
    return "Ji, ek second — phir se boliye?"


async def chat_reply_deepseek(
    settings: Settings,
    *,
    instructions: str,
    history: list[dict[str, str]],
    user_text: str,
    tool_schemas: list[dict[str, Any]] | None = None,
    execute_tool: ToolExecutor | None = None,
) -> str:
    return await chat_reply_openai_compat(
        api_key=getattr(settings, "deepseek_api_key", "") or "",
        base_url=getattr(settings, "deepseek_base_url", None) or "https://api.deepseek.com",
        model=(getattr(settings, "deepseek_model", None) or "deepseek-flash").strip(),
        instructions=instructions,
        history=history,
        user_text=user_text,
        tool_schemas=tool_schemas,
        execute_tool=execute_tool,
        provider_label="deepseek",
    )
