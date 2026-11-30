"""Accept inbound Realtime / Live SIP calls and start the control session."""

from __future__ import annotations

import asyncio
import logging

from app.agents.studio import resolve_voice_agent
from app.config import Settings, get_settings
from app.crm.caller_profile import (
    enrich_instructions_with_caller,
    lookup_caller_profile,
)
from app.db.session import AsyncSessionLocal
from app.integrations.openai_client import (
    RealtimeCallNotFoundError,
    accept_live_inbound_session,
    accept_realtime_call,
    extract_sip_project_id,
)
from app.tools.catalog import REALTIME_TOOLS
from app.tools.registry import filter_active_tool_schemas
from app.voice.live_session import run_live_session
from app.voice.persist import (
    complete_call,
    create_inbound_call,
    extract_call_parties,
    resolve_voice_tenant,
)
from app.voice.session import connect_realtime_ws, run_realtime_session

logger = logging.getLogger(__name__)


async def _with_caller_context(
    tenant_id: str,
    phone: str | None,
    instructions: str | None,
) -> str | None:
    """Pre-search CRM by mobile and inject returning-caller context into prompts."""
    try:
        async with AsyncSessionLocal() as session:
            profile = await lookup_caller_profile(
                session, tenant_id=tenant_id, phone_e164=phone
            )
        logger.info(
            "Caller lookup tenant=%s phone=%s registered=%s",
            tenant_id,
            phone,
            profile.get("registered"),
        )
        return enrich_instructions_with_caller(instructions, profile)
    except Exception:
        logger.exception("Caller lookup failed tenant=%s phone=%s", tenant_id, phone)
        return instructions


async def _resolve_agent_prompts(
    tenant_id: str,
    *,
    fallback_instructions: str | None,
    fallback_greeting: str | None,
) -> tuple[str | None, str | None, str | None, list[str] | None]:
    """Prefer published voice agent version; else tenant/settings fallbacks.

    Returns instructions, greeting, voice, enabled_tool_names.
    """
    async with AsyncSessionLocal() as session:
        agent, version, tool_names = await resolve_voice_agent(session, tenant_id)
        if agent is None:
            return fallback_instructions, fallback_greeting, None, None
        if version is not None:
            return (
                version.system_prompt or agent.system_prompt or fallback_instructions,
                version.greeting or agent.greeting or fallback_greeting,
                version.voice or agent.voice,
                tool_names,
            )
        return (
            agent.system_prompt or fallback_instructions,
            agent.greeting or fallback_greeting,
            agent.voice,
            tool_names,
        )


def _settings_for_call(
    settings: Settings,
    event: dict | None,
    *,
    voice_engine: str | None = None,
) -> Settings:
    """Apply tenant voice engine (+ cost profile), then align OpenAI project."""
    from app.voice.cost_profile import get_voice_cost_profile
    from app.voice.engines import ENGINE_PREMIUM, apply_voice_engine, normalize_voice_engine

    engine = normalize_voice_engine(voice_engine or ENGINE_PREMIUM)
    settings = apply_voice_engine(settings, engine)
    profile = get_voice_cost_profile(settings)
    logger.info(
        "Voice engine=%s profile=%s model=%s inbound_api=%s",
        engine,
        profile.key,
        settings.openai_realtime_model,
        settings.openai_inbound_api,
    )
    updates: dict = {}
    sip_project = extract_sip_project_id(event)
    if sip_project and sip_project != (settings.openai_project_id or "").strip():
        logger.warning(
            "SIP project %s differs from OPENAI_PROJECT_ID=%s — using SIP project",
            sip_project,
            settings.openai_project_id,
        )
        updates["openai_project_id"] = sip_project
    return settings.model_copy(update=updates) if updates else settings


async def resolve_inbound_voice_engine(event: dict | None) -> tuple[str, str | None]:
    """Resolve (tenant_id, voice_engine) from webhook SIP parties for routing."""
    from app.voice.engines import ENGINE_PREMIUM, normalize_voice_engine

    settings = get_settings()
    _from_e164, to_e164 = extract_call_parties(event)
    if not to_e164:
        to_e164 = (
            "".join(ch for ch in (settings.vobiz_phone_number or "") if ch.isdigit())
            or None
        )
    tenant_id, tenant = await resolve_voice_tenant(settings, to_e164=to_e164)
    engine = normalize_voice_engine(
        getattr(tenant, "voice_engine", None) if tenant else ENGINE_PREMIUM
    )
    return tenant_id, engine


async def _prepare_inbound(
    call_key: str,
    event: dict | None,
) -> tuple[
    Settings,
    str,
    str | None,
    str | None,
    str | None,
    str | None,
    list[str] | None,
    str,
]:
    from_e164, to_e164 = extract_call_parties(event)
    base = get_settings()
    if not to_e164:
        to_e164 = (
            "".join(ch for ch in (base.vobiz_phone_number or "") if ch.isdigit())
            or None
        )

    tenant_id, tenant = await resolve_voice_tenant(base, to_e164=to_e164)
    if tenant is not None and not tenant.voice_enabled:
        logger.warning(
            "Skip call_key=%s — voice disabled for tenant=%s", call_key, tenant_id
        )
        raise RuntimeError("voice_disabled")

    from app.voice.engines import ENGINE_PREMIUM, normalize_voice_engine

    voice_engine = normalize_voice_engine(
        getattr(tenant, "voice_engine", None) if tenant else ENGINE_PREMIUM
    )
    settings: Settings = _settings_for_call(base, event, voice_engine=voice_engine)

    base_instructions = (
        (tenant.system_prompt if tenant and tenant.system_prompt else None)
        or settings.ai_instructions
    )
    base_greeting = (
        (tenant.greeting if tenant and tenant.greeting else None)
        or settings.ai_greeting
        or "Thank you for calling. How can I help you today?"
    )
    instructions, greeting, agent_voice, enabled_tools = await _resolve_agent_prompts(
        tenant_id,
        fallback_instructions=base_instructions,
        fallback_greeting=base_greeting,
    )
    if agent_voice:
        settings = settings.model_copy(update={"openai_voice": agent_voice})
    return (
        settings,
        tenant_id,
        from_e164,
        to_e164,
        instructions,
        greeting,
        enabled_tools,
        voice_engine,
    )


async def handle_incoming_call(call_id: str, event: dict | None = None) -> None:
    """
    Background flow for realtime.call.incoming:
    1) accept ASAP (carrier cancels if we delay)
    2) resolve tenant / prompts
    3) persist call row + open control WebSocket and greet
    """
    media = None
    if isinstance(event, dict):
        data = event.get("data")
        if isinstance(data, dict):
            media = data.get("sip_media_security")
    logger.info(
        "Incoming Realtime call_id=%s sip_media_security=%s",
        call_id,
        media or "unknown",
    )
    if media and str(media).lower() == "rtp":
        logger.error(
            "Call %s negotiated plain RTP (not SRTP). Enable Secure/SRTP on the "
            "Vobiz inbound trunk — otherwise the call answers with silence.",
            call_id,
        )

    # Peek tenant engine before accept so Premium uses Realtime settings.
    from app.voice.engines import ENGINE_PREMIUM

    try:
        _tenant_id, peek_engine = await resolve_inbound_voice_engine(event)
    except Exception:
        logger.exception("Engine peek failed call_id=%s — default Premium", call_id)
        peek_engine = ENGINE_PREMIUM

    fast_settings = _settings_for_call(
        get_settings(), event, voice_engine=peek_engine
    )
    ws = None
    ws_task = asyncio.create_task(
        connect_realtime_ws(fast_settings, call_id, attempts=8)
    )
    try:
        await accept_realtime_call(
            fast_settings,
            call_id,
            instructions=fast_settings.ai_instructions,
            tools=None,
        )
        logger.info("Accepted Realtime call_id=%s (fast path)", call_id)
    except RealtimeCallNotFoundError as exc:
        ws_task.cancel()
        logger.warning(
            "Skip accept for unavailable call_id=%s (%s). "
            "OpenAI 'Send test event' is not a live SIP call — dial your Vobiz DID instead.",
            call_id,
            exc,
        )
        return
    except Exception:
        ws_task.cancel()
        logger.exception("Failed to accept Realtime call_id=%s", call_id)
        return

    try:
        (
            settings,
            tenant_id,
            from_e164,
            to_e164,
            instructions,
            greeting,
            enabled_tools,
            voice_engine,
        ) = await _prepare_inbound(call_id, event)
    except RuntimeError as exc:
        if str(exc) == "voice_disabled":
            ws_task.cancel()
            from app.integrations.openai_client import hangup_realtime_call

            try:
                await hangup_realtime_call(fast_settings, call_id)
            except Exception:
                logger.exception("Hangup after voice_disabled failed call_id=%s", call_id)
            return
        ws_task.cancel()
        raise

    meta_common = {
        "event_type": (event or {}).get("type") if event else None,
        "openai_api": "realtime",
        "openai_realtime_model": settings.openai_realtime_model,
        "voice_cost_profile": getattr(settings, "voice_cost_profile", None),
        "voice_engine": voice_engine,
        "sip_media_security": media,
    }

    try:
        ws = await ws_task
    except Exception:
        logger.warning("Pre-accept WS failed call_id=%s — retrying after accept", call_id)
        try:
            ws = await connect_realtime_ws(settings, call_id, attempts=8)
        except Exception:
            logger.exception("Realtime WS failed call_id=%s", call_id)
            call_row_id = await create_inbound_call(
                tenant_id=tenant_id,
                provider_call_id=call_id,
                from_e164=from_e164,
                to_e164=to_e164,
                metadata=meta_common,
            )
            await complete_call(call_id=call_row_id, status="failed")
            return

    call_row_id = await create_inbound_call(
        tenant_id=tenant_id,
        provider_call_id=call_id,
        from_e164=from_e164,
        to_e164=to_e164,
        metadata=meta_common,
    )

    instructions = await _with_caller_context(tenant_id, from_e164, instructions)

    try:
        await run_realtime_session(
            settings,
            call_id,
            event=event,
            call_row_id=call_row_id,
            tenant_id=tenant_id,
            instructions=instructions,
            greeting=greeting,
            enabled_tools=enabled_tools,
            ws=ws,
        )
        await complete_call(call_id=call_row_id, status="completed")
    except Exception as exc:
        # Caller hangup / SIP teardown often closes WS without a close frame.
        name = type(exc).__name__
        if "ConnectionClosed" in name or "EOFError" in name:
            logger.info(
                "Realtime WS closed by peer call_id=%s (%s) — treating as completed",
                call_id,
                name,
            )
            await complete_call(call_id=call_row_id, status="completed")
            return
        logger.exception("Realtime session ended with error call_id=%s", call_id)
        await complete_call(call_id=call_row_id, status="failed")


async def handle_incoming_live_call(session_id: str, event: dict | None = None) -> None:
    """
    Background flow for live.transport.incoming (preferred SIP path).
    Accept via Live, then attach sideband (same path as outbound Place call).
    """
    logger.info("Incoming Live session_id=%s", session_id)
    try:
        (
            settings,
            tenant_id,
            from_e164,
            to_e164,
            instructions,
            greeting,
            enabled_tools,
            voice_engine,
        ) = await _prepare_inbound(session_id, event)
    except RuntimeError as exc:
        if str(exc) == "voice_disabled":
            return
        raise

    tool_schemas = await filter_active_tool_schemas(enabled_tools) or REALTIME_TOOLS

    try:
        await accept_live_inbound_session(
            settings,
            session_id,
            instructions=instructions,
            greeting=greeting,
            tools=tool_schemas,
        )
        logger.info(
            "Accepted Live session_id=%s tenant=%s engine=%s",
            session_id,
            tenant_id,
            voice_engine,
        )
    except RealtimeCallNotFoundError as exc:
        logger.warning("Skip Live accept session_id=%s (%s)", session_id, exc)
        return
    except Exception:
        logger.exception("Failed to accept Live session_id=%s", session_id)
        return

    call_row_id = await create_inbound_call(
        tenant_id=tenant_id,
        provider_call_id=session_id,
        from_e164=from_e164,
        to_e164=to_e164,
        metadata={
            "event_type": (event or {}).get("type") if event else "live.transport.incoming",
            "openai_api": "live",
            "openai_live_model": settings.openai_live_model,
            "voice_cost_profile": getattr(settings, "voice_cost_profile", None),
            "voice_engine": voice_engine,
        },
    )

    instructions = await _with_caller_context(tenant_id, from_e164, instructions)

    try:
        outcome = await run_live_session(
            settings,
            session_id,
            call_row_id=call_row_id,
            tenant_id=tenant_id,
            instructions=instructions,
            greeting=greeting,
            enabled_tools=enabled_tools,
            direction="inbound",
        )
        await complete_call(call_id=call_row_id, status=outcome)
    except Exception:
        logger.exception("Live session ended with error session_id=%s", session_id)
        await complete_call(call_id=call_row_id, status="failed")
