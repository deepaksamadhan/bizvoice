"""Place outbound Realtime SIP calls (Phase 5)."""

from __future__ import annotations

import logging
import uuid
from typing import Any
from uuid import UUID

from sqlalchemy import select

from app.agents.studio import resolve_voice_agent
from app.config import Settings
from app.conversations.adapters import sync_voice_call
from app.crm.caller_profile import (
    enrich_instructions_with_caller,
    lookup_caller_profile,
)
from app.db.models import Tenant, VoiceCall, VoiceNumber
from app.db.session import AsyncSessionLocal
from app.integrations.openai_client import create_outbound_realtime_call
from app.tools.registry import filter_active_tool_schemas
from app.voice.live_session import run_live_session
from app.voice.persist import complete_call
from app.voice.session import run_realtime_session

logger = logging.getLogger(__name__)


def _digits(value: str | None) -> str:
    if not value:
        return ""
    return "".join(ch for ch in str(value) if ch.isdigit() or ch == "+")


async def place_outbound_call(
    settings: Settings,
    *,
    tenant_id: str,
    to_e164: str,
    purpose: str | None = None,
    metadata: dict[str, Any] | None = None,
    voice_engine_override: str | None = None,
) -> dict[str, Any]:
    to_norm = _digits(to_e164)
    if not to_norm:
        raise ValueError("to must be a phone number")
    if not to_norm.startswith("+"):
        to_norm = f"+{to_norm.lstrip('+')}"

    async with AsyncSessionLocal() as session:
        tenant = await session.get(Tenant, tenant_id)
        if tenant is None:
            raise ValueError("Tenant not found")
        if not tenant.voice_enabled:
            raise ValueError("Voice is disabled for this tenant")

        from_number = await session.scalar(
            select(VoiceNumber).where(
                VoiceNumber.tenant_id == tenant_id,
                VoiceNumber.is_active.is_(True),
            )
        )
        from_e164 = (
            (from_number.e164 if from_number else None)
            or settings.vobiz_phone_number
            or None
        )
        if not from_e164:
            raise ValueError(
                "No outbound caller ID configured (voice number / VOBIZ_PHONE_NUMBER)"
            )

        agent, version, tool_names = await resolve_voice_agent(session, tenant_id)
        if version is not None:
            instructions = (
                version.system_prompt
                or (agent.system_prompt if agent else None)
                or tenant.system_prompt
                or settings.ai_instructions
            )
            greeting = (
                version.greeting
                or (agent.greeting if agent else None)
                or tenant.greeting
                or settings.ai_greeting
            )
        elif agent is not None:
            instructions = (
                agent.system_prompt or tenant.system_prompt or settings.ai_instructions
            )
            greeting = agent.greeting or tenant.greeting or settings.ai_greeting
        else:
            instructions = tenant.system_prompt or settings.ai_instructions
            greeting = tenant.greeting or settings.ai_greeting
        enabled_tools = tool_names

        try:
            profile = await lookup_caller_profile(
                session, tenant_id=tenant_id, phone_e164=to_norm
            )
            instructions = enrich_instructions_with_caller(instructions, profile)
            logger.info(
                "Outbound caller lookup to=%s registered=%s",
                to_norm,
                profile.get("registered"),
            )
        except Exception:
            logger.exception("Outbound caller lookup failed to=%s", to_norm)

        from app.voice.engines import ENGINE_PREMIUM, normalize_voice_engine

        production_engine = normalize_voice_engine(
            getattr(tenant, "voice_engine", None) or ENGINE_PREMIUM
        )
        voice_engine = normalize_voice_engine(
            voice_engine_override or production_engine
        )
        meta = {
            **(metadata or {}),
            "purpose": purpose,
            "voice_engine": voice_engine,
        }
        if voice_engine_override:
            meta.setdefault("voice_engine_requested", voice_engine)
            meta.setdefault("production_engine_at_test", production_engine)
        call = VoiceCall(
            tenant_id=tenant_id,
            provider_call_id=f"pending-{uuid.uuid4()}",
            direction="outbound",
            from_e164=_digits(from_e164),
            to_e164=to_norm,
            status="queued",
            transfer_requested=False,
            metadata_json=meta,
        )
        session.add(call)
        await session.flush()
        agent_id = agent.id if agent is not None else None
        await sync_voice_call(session, call=call, assigned_agent_id=agent_id)
        await session.commit()
        await session.refresh(call)
        call_row_id = call.id
        from_digits = _digits(from_e164)

    tool_schemas = await filter_active_tool_schemas(enabled_tools)
    try:
        provider = await create_outbound_realtime_call(
            settings,
            to_e164=to_norm,
            from_e164=from_digits,
            instructions=instructions,
            greeting=greeting,
            tools=tool_schemas,
        )
    except Exception:
        async with AsyncSessionLocal() as session:
            row = await session.get(VoiceCall, call_row_id)
            if row:
                row.status = "failed"
                await session.commit()
        raise

    provider_call_id = str(
        provider.get("session_id")
        or provider.get("id")
        or provider.get("call_id")
        or provider.get("provider_ref")
        or f"outbound-{call_row_id}"
    )

    async with AsyncSessionLocal() as session:
        row = await session.get(VoiceCall, call_row_id)
        if row:
            row.provider_call_id = provider_call_id
            row.status = "ringing"
            await session.commit()

    return {
        "id": str(call_row_id),
        "status": "ringing",
        "provider_ref": provider_call_id,
        "to": to_norm,
        "from": from_digits,
        "call_row_id": call_row_id,
        "instructions": instructions,
        "greeting": greeting,
        "enabled_tools": enabled_tools,
    }


async def run_outbound_session(
    settings: Settings,
    *,
    provider_call_id: str,
    call_row_id: UUID,
    tenant_id: str,
    instructions: str | None,
    greeting: str | None,
    enabled_tools: list[str] | None = None,
) -> None:
    try:
        if str(provider_call_id).startswith("live_"):
            outcome = await run_live_session(
                settings,
                provider_call_id,
                call_row_id=call_row_id,
                tenant_id=tenant_id,
                instructions=instructions,
                greeting=greeting,
                enabled_tools=enabled_tools,
            )
            await complete_call(call_id=call_row_id, status=outcome or "completed")
        else:
            await run_realtime_session(
                settings,
                provider_call_id,
                call_row_id=call_row_id,
                tenant_id=tenant_id,
                instructions=instructions,
                greeting=greeting,
                enabled_tools=enabled_tools,
            )
            await complete_call(call_id=call_row_id, status="completed")
    except Exception:
        logger.exception("Outbound session failed call_id=%s", provider_call_id)
        await complete_call(call_id=call_row_id, status="failed")