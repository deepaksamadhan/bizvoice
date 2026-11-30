"""Prepare BizChat text replies for inbound WhatsApp messages."""

from __future__ import annotations

import json
import logging
from typing import Any
from uuid import UUID

from openai import AsyncOpenAI
from sqlalchemy.ext.asyncio import AsyncSession

from app.bizchat.flow import run_flow_reply
from app.config import Settings
from app.tools.catalog import schema_for_names
from app.tools.registry import execute_registered_tool

logger = logging.getLogger(__name__)

# Voice-only tools are stubbed on WhatsApp rather than failing the turn.
_WA_SAFE_TOOLS = frozenset(
    {"search_knowledge", "lookup_caller", "create_lead", "transfer_to_human"}
)


def _to_chat_tools(schemas: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for s in schemas:
        name = s.get("name")
        if not name:
            continue
        out.append(
            {
                "type": "function",
                "function": {
                    "name": name,
                    "description": s.get("description") or "",
                    "parameters": s.get("parameters")
                    or {"type": "object", "properties": {}},
                },
            }
        )
    return out


def _business_context(profile: dict[str, Any] | None) -> str:
    if not profile:
        return ""
    bits: list[str] = []
    for key, label in (
        ("display_name", "Business"),
        ("legal_name", "Legal name"),
        ("website", "Website"),
        ("support_email", "Support email"),
        ("support_phone", "Support phone"),
        ("address", "Address"),
        ("timezone", "Timezone"),
    ):
        val = (profile.get(key) or "").strip() if isinstance(profile.get(key), str) else profile.get(key)
        if val:
            bits.append(f"{label}: {val}")
    hours = profile.get("hours_json")
    if hours:
        try:
            bits.append(f"Hours: {json.dumps(hours, default=str)[:400]}")
        except Exception:
            pass
    if not bits:
        return ""
    return "Business profile:\n" + "\n".join(bits)


def _locale_instruction(locale: str | None) -> str:
    loc = (locale or "").strip()
    if not loc:
        return ""
    return (
        f"Respond in the language/locale preferred by the business: {loc}. "
        "Keep WhatsApp replies short (1-3 sentences)."
    )


async def prepare_bizchat_reply(
    settings: Settings,
    *,
    from_phone: str,
    message_text: str,
    contact_name: str | None = None,
    system_prompt: str | None = None,
    greeting: str | None = None,
    history: list[dict[str, str]] | None = None,
    execution_mode: str | None = "ai",
    config_json: dict[str, Any] | None = None,
    tool_names: list[str] | None = None,
    tenant_id: str | None = None,
    agent_id: UUID | None = None,
    conversation_id: UUID | None = None,
    business_profile: dict[str, Any] | None = None,
    locale: str | None = None,
    db: AsyncSession | None = None,
) -> str:
    """
    Build an outbound reply draft for BizChat.

    Supports flow / hybrid keyword menus, then AI with optional tool loop
    (search_knowledge etc.) when OPENAI_API_KEY is set.
    """
    text = (message_text or "").strip()
    prior_user = any(
        (t.get("role") == "user" and (t.get("content") or "").strip())
        for t in (history or [])
    )
    greet = (greeting or "").strip()

    # First touch or empty inbound → greeting when configured
    if greet and (not text or not prior_user):
        if not text:
            return greet
        # First user message: lead with greeting then continue unless pure greeting intent
        lower = text.lower()
        if lower in {"hi", "hello", "hey", "hola", "namaste", "start"}:
            return greet

    mode = (execution_mode or "ai").strip().lower()
    if mode in {"flow", "hybrid"} and text:
        cfg = dict(config_json) if isinstance(config_json, dict) else {}
        if mode == "flow":
            cfg.setdefault("fallback_to_ai", False)
        flow_reply, matched = run_flow_reply(
            cfg, message_text=text, contact_name=contact_name
        )
        if matched and flow_reply:
            return flow_reply
        # hybrid unmatched (or flow with fallback_to_ai) → AI below

    prompt = (
        system_prompt
        or settings.ai_instructions
        or "You are BizChat, a helpful WhatsApp assistant for our company. Keep replies short."
    )
    biz = _business_context(business_profile)
    cfg_locale = (
        (config_json or {}).get("locale") if isinstance(config_json, dict) else None
    )
    loc = _locale_instruction(locale or (str(cfg_locale) if cfg_locale else None))
    extras = "\n\n".join(x for x in (biz, loc) if x)
    if extras:
        prompt = f"{prompt}\n\n{extras}"

    if not text:
        return greet or "Thanks for reaching out. How can we help you today?"

    if not settings.openai_api_key:
        name = contact_name or "there"
        if greet and not prior_user:
            return greet
        return (
            f"Hi {name}, thanks for your message. "
            f"We received: \"{text[:200]}\". "
            "A team member will follow up shortly."
        )

    user_label = contact_name or from_phone
    messages: list[dict[str, Any]] = [{"role": "system", "content": prompt}]
    if history:
        for turn in history[-8:]:
            role = turn.get("role")
            content = (turn.get("content") or "").strip()
            if role in {"user", "assistant"} and content:
                messages.append({"role": role, "content": content})
    messages.append(
        {
            "role": "user",
            "content": (
                f"Customer ({user_label}) on WhatsApp says:\n{text}\n\n"
                "Reply helpfully in 1-3 short sentences."
            ),
        }
    )

    enabled = [n for n in (tool_names or []) if n in _WA_SAFE_TOOLS]
    chat_tools = _to_chat_tools(schema_for_names(enabled)) if enabled else []

    try:
        client = AsyncOpenAI(api_key=settings.openai_api_key)
        for _round in range(3):
            kwargs: dict[str, Any] = {
                "model": "gpt-4o-mini",
                "temperature": 0.4,
                "max_tokens": 280,
                "messages": messages,
            }
            if chat_tools:
                kwargs["tools"] = chat_tools
                kwargs["tool_choice"] = "auto"

            completion = await client.chat.completions.create(**kwargs)
            choice = completion.choices[0].message
            tool_calls = getattr(choice, "tool_calls", None) or []

            if tool_calls and tenant_id:
                messages.append(
                    {
                        "role": "assistant",
                        "content": choice.content or "",
                        "tool_calls": [
                            {
                                "id": tc.id,
                                "type": "function",
                                "function": {
                                    "name": tc.function.name,
                                    "arguments": tc.function.arguments or "{}",
                                },
                            }
                            for tc in tool_calls
                        ],
                    }
                )
                for tc in tool_calls:
                    name = tc.function.name
                    try:
                        args = json.loads(tc.function.arguments or "{}")
                    except json.JSONDecodeError:
                        args = {}
                    if name == "transfer_to_human":
                        result: dict[str, Any] = {
                            "ok": True,
                            "queued": True,
                            "message": "A human teammate will follow up on WhatsApp shortly.",
                        }
                    else:
                        result = await execute_registered_tool(
                            settings=settings,
                            tenant_id=tenant_id,
                            tool_name=name,
                            arguments=args if isinstance(args, dict) else {},
                            enabled_tools=set(enabled),
                            agent_id=agent_id,
                            conversation_id=conversation_id,
                            call_context={"channel": "whatsapp", "from_phone": from_phone},
                        )
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tc.id,
                            "content": json.dumps(result, default=str)[:4000],
                        }
                    )
                continue

            reply = (choice.content or "").strip()
            if reply:
                if greet and not prior_user and greet.lower() not in reply.lower():
                    return f"{greet}\n\n{reply}"
                return reply
            break
    except Exception:
        logger.exception("BizChat OpenAI reply failed from=%s", from_phone)

    return "Thanks for your message. We're looking into it and will get back to you shortly."
