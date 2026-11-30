"""Isolated voice-engine test calls (Stage C).

Outbound tests use the existing OpenAI Live SIP + Vobiz outbound trunk path.
Both Economy and Premium share that outbound transport today — Realtime inbound
quality is only fully exercised by dialing the DID when Premium is production.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from app.config import Settings
from app.db.models import VoiceCall
from app.voice.costing import build_call_cost
from app.voice.engines import (
    ENGINE_ECONOMY,
    ENGINE_ECONOMY_A,
    ENGINE_ECONOMY_B,
    ENGINE_LABELS,
    ENGINE_PREMIUM,
    apply_voice_engine,
    engine_readiness,
    is_vobiz_stream_engine,
    is_voxtral_stack_engine,
    normalize_voice_engine,
)

OUTBOUND_TRANSPORT_NOTE = (
    "Stream Economy test dials use Vobiz Call API → Answer URL → Stream cascade. "
    "Premium Test Voice uses OpenAI Live SIP. Production engine is unchanged."
)

ECONOMY_STREAM_NOTE = (
    "Economy outbound uses Vobiz Stream (ASR→LLM→TTS). Ensure PUBLIC_BASE_URL "
    "is reachable and the Vobiz Application Answer URL points at "
    "/webhooks/vobiz/answer (or use the per-call answer_url from the Call API)."
)

ECONOMY_A_NOTE = (
    "Economy A uses Vobiz Stream with Voxtral ASR + Mistral Small 4 + Voxtral TTS "
    "(no silent fallback to other engines)."
)

ECONOMY_B_NOTE = (
    "Economy B uses Vobiz Stream with Voxtral ASR + DeepSeek Flash + Voxtral TTS "
    "(no silent fallback to other engines)."
)

PREMIUM_LIVE_NOTE = (
    "Premium outbound uses OpenAI Live SIP via the configured Vobiz trunk. "
    "Realtime inbound quality is verified by dialing your DID when Premium "
    "is Active for Production."
)


def is_test_call_metadata(meta: dict[str, Any] | None) -> bool:
    if not isinstance(meta, dict):
        return False
    return bool(meta.get("is_test")) or meta.get("call_kind") == "test"


def production_voice_calls_filter():
    """SQLAlchemy filter: exclude test calls from production analytics/billing views."""
    from sqlalchemy import or_

    from app.db.models import VoiceCall

    return or_(
        VoiceCall.metadata_json.is_(None),
        ~VoiceCall.metadata_json.contains({"is_test": True}),
    )


def build_test_call_report(
    settings: Settings,
    call: VoiceCall,
) -> dict[str, Any]:
    meta = call.metadata_json if isinstance(call.metadata_json, dict) else {}
    engine = normalize_voice_engine(meta.get("voice_engine"))
    readiness = engine_readiness(settings, engine)
    cost = build_call_cost(
        settings,
        metadata=meta,
        duration_sec=call.duration_sec,
        inbound_api=str(meta.get("openai_api") or "live"),
    )
    duration = call.duration_sec
    total_amount = None
    total_currency = None
    if isinstance(cost.get("total"), dict):
        total_amount = cost["total"].get("amount")
        total_currency = cost["total"].get("currency")
    per_min = None
    if (
        isinstance(total_amount, (int, float))
        and duration
        and duration > 0
        and total_amount is not None
    ):
        per_min = round(float(total_amount) / (duration / 60.0), 6)

    openai_part = cost.get("openai") if isinstance(cost.get("openai"), dict) else {}
    vobiz_part = cost.get("vobiz") if isinstance(cost.get("vobiz"), dict) else {}
    economy_quote = (
        cost.get("economy_quote") if isinstance(cost.get("economy_quote"), dict) else {}
    )
    usage = meta.get("openai_usage") if isinstance(meta.get("openai_usage"), dict) else {}
    cascade_usage = (
        meta.get("cascade_usage") if isinstance(meta.get("cascade_usage"), dict) else {}
    )
    by_currency = (
        (cost.get("total") or {}).get("by_currency")
        if isinstance(cost.get("total"), dict)
        else None
    )
    transport = str(
        meta.get("outbound_transport")
        or ("vobiz_stream" if meta.get("openai_api") == "cascade" else "live_sip")
    )

    # Customer quote per-minute (Economy flat), separate from provider total.
    quote_per_min = None
    if economy_quote and isinstance(economy_quote.get("parts"), dict):
        quote_per_min = economy_quote["parts"].get("rate_per_minute")

    hangup = meta.get("vobiz_hangup") if isinstance(meta.get("vobiz_hangup"), dict) else {}
    hangup_cause = hangup.get("cause")
    connected = bool(duration and duration > 0)
    success = call.status in {"completed", "transferred"} and connected
    err = meta.get("error") or meta.get("last_error") or hangup_cause
    if not success and hangup_cause and not err:
        err = hangup_cause
    return {
        "call_id": str(call.id),
        "is_test": True,
        "exclude_from_production_billing": True,
        "engine": engine,
        "engine_label": ENGINE_LABELS.get(engine, engine),
        "provider": readiness.get("provider"),
        "model": (
            # Prefer engine catalog label for A/B so UI never shows OpenAI stack
            # while the card says Voxtral + Mistral/DeepSeek.
            (
                readiness.get("model")
                if is_voxtral_stack_engine(engine)
                else None
            )
            or (openai_part or {}).get("model")
            or readiness.get("model")
            or meta.get("openai_live_model")
            or meta.get("openai_realtime_model")
        ),
        "architecture": readiness.get("architecture"),
        "outbound_transport": transport,
        "limitation": (
            ECONOMY_A_NOTE
            if engine == ENGINE_ECONOMY_A
            else (
                ECONOMY_B_NOTE
                if engine == ENGINE_ECONOMY_B
                else (
                    ECONOMY_STREAM_NOTE
                    if transport == "vobiz_stream"
                    else PREMIUM_LIVE_NOTE
                )
            )
        ),
        "status": call.status,
        "success": success,
        "error": err,
        "hangup_cause": hangup_cause,
        "hangup_source": hangup.get("source"),
        "direction": call.direction,
        "from_e164": call.from_e164,
        "to_e164": call.to_e164,
        "duration_sec": duration,
        "started_at": call.started_at.isoformat() if call.started_at else None,
        "ended_at": call.ended_at.isoformat() if call.ended_at else None,
        "asr_usage": (
            {"turns": cascade_usage.get("asr_turns")}
            if cascade_usage
            else None
        ),
        "llm_usage": {
            "turns": cascade_usage.get("llm_turns"),
            "tool_calls": cascade_usage.get("tool_calls"),
            "text_input_tokens": usage.get("text_input_tokens"),
            "text_output_tokens": usage.get("text_output_tokens"),
            "audio_input_tokens": usage.get("audio_input_tokens"),
            "audio_output_tokens": usage.get("audio_output_tokens"),
        },
        "tts_usage": (
            {"chars": cascade_usage.get("tts_chars")} if cascade_usage else None
        ),
        "ai_cost": openai_part or None,
        "economy_quote": economy_quote or None,
        "telephony_cost": vobiz_part or None,
        "total_estimated_cost": {
            "currency": total_currency,
            "amount": total_amount,
            "by_currency": by_currency or {},
            "available": bool(cost.get("available")),
            "note": (
                "Provider total + Vobiz. Economy customer quote is listed separately."
                if is_vobiz_stream_engine(engine)
                else None
            ),
        },
        "estimated_cost_per_connected_minute": {
            "currency": (
                (economy_quote or {}).get("currency")
                if is_vobiz_stream_engine(engine)
                else total_currency
            ),
            "amount": (
                quote_per_min
                if is_vobiz_stream_engine(engine) and quote_per_min is not None
                else per_min
            ),
            "note": (
                "Customer Economy list rate (Raya-style)"
                if is_vobiz_stream_engine(engine)
                else (
                    None
                    if per_min is not None
                    else "Pricing not configured or duration unavailable"
                )
            ),
        },
        "production_engine_unchanged": True,
        "voice_engine_requested": meta.get("voice_engine_requested") or engine,
    }


def settings_for_test_engine(settings: Settings, engine: str) -> Settings:
    return apply_voice_engine(settings, normalize_voice_engine(engine))


def build_test_call_metadata(
    *,
    engine: str,
    production_engine: str,
    actor: str | None,
    live_model: str | None = None,
    outbound_transport: str | None = None,
) -> dict[str, Any]:
    eng = normalize_voice_engine(engine)
    transport = (outbound_transport or "").strip() or (
        "vobiz_stream" if is_vobiz_stream_engine(eng) else "live_sip"
    )
    is_cascade = transport == "vobiz_stream"
    meta: dict[str, Any] = {
        "is_test": True,
        "call_kind": "test",
        "exclude_from_production_billing": True,
        "voice_engine": eng,
        "voice_engine_requested": eng,
        "production_engine_at_test": normalize_voice_engine(production_engine),
        "outbound_transport": transport,
        "tested_by": actor,
        "openai_api": "cascade" if is_cascade else "live",
    }
    if is_cascade:
        meta["cascade_phase"] = 2
        meta["answer_source"] = "vobiz_stream"
        # Stamp stack models up front so mid-call reports match the engine card.
        from app.config import get_settings

        settings = get_settings()
        ready = engine_readiness(settings, eng)
        meta["cascade_stack"] = ready.get("model")
        if eng == ENGINE_ECONOMY_A:
            meta["cascade_asr_model"] = getattr(
                settings, "voxtral_asr_model", None
            )
            meta["cascade_llm_model"] = getattr(settings, "mistral_model", None)
            meta["cascade_tts_model"] = getattr(settings, "voxtral_tts_model", None)
        elif eng == ENGINE_ECONOMY_B:
            meta["cascade_asr_model"] = getattr(
                settings, "voxtral_asr_model", None
            )
            meta["cascade_llm_model"] = getattr(settings, "deepseek_model", None)
            meta["cascade_tts_model"] = getattr(settings, "voxtral_tts_model", None)
        else:
            meta["cascade_asr_model"] = getattr(
                settings, "openai_cascade_asr_model", None
            )
            meta["cascade_llm_model"] = settings.openai_responses_model
            meta["cascade_tts_model"] = getattr(
                settings, "openai_cascade_tts_model", None
            )
    else:
        meta["openai_live_model"] = (live_model or "").strip() or "gpt-live-1"
    return meta
