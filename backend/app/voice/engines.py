"""Tenant voice-engine identifiers and settings application.

- ``premium_realtime`` — Vobiz + OpenAI Realtime SIP (existing Premium).
- ``economy`` — Vobiz Stream + OpenAI ASR → LLM → TTS.
- ``economy_a`` — Vobiz Stream + Saaras ASR + Sarvam LLM + Bulbul TTS.
- ``economy_b`` — Vobiz Stream + Saaras ASR + DeepSeek Flash + Bulbul TTS.

Legacy alias ``economy_vobiz_ws`` normalizes to ``economy_b``.

Existing tenants keep ``premium_realtime``. New tenants may default to
``economy`` only when OpenAI is configured.
"""

from __future__ import annotations

from typing import Any, Literal

from app.config import Settings
from app.voice.cost_profile import apply_voice_cost_profile, get_voice_cost_profile

ENGINE_PREMIUM = "premium_realtime"
ENGINE_ECONOMY = "economy"
ENGINE_ECONOMY_A = "economy_a"
ENGINE_ECONOMY_B = "economy_b"
# Legacy id from Phase 2 — maps to Economy B (DeepSeek stack).
ENGINE_ECONOMY_VOBIZ_WS = "economy_vobiz_ws"

VoiceEngine = Literal[
    "premium_realtime",
    "economy",
    "economy_a",
    "economy_b",
]

ALL_VOICE_ENGINES: tuple[str, ...] = (
    ENGINE_ECONOMY,
    ENGINE_ECONOMY_A,
    ENGINE_ECONOMY_B,
    ENGINE_PREMIUM,
)

VOXTRAL_STACK_ENGINES: frozenset[str] = frozenset(
    {ENGINE_ECONOMY_A, ENGINE_ECONOMY_B}
)

ENGINE_LABELS: dict[str, str] = {
    ENGINE_PREMIUM: "Premium – OpenAI Realtime",
    ENGINE_ECONOMY: "Economy – OpenAI Cascade",
    ENGINE_ECONOMY_A: "Economy A – Sarvam Saaras + Bulbul",
    ENGINE_ECONOMY_B: "Economy B – Sarvam + DeepSeek",
}

ENGINE_ARCHITECTURE: dict[str, str] = {
    ENGINE_PREMIUM: "Vobiz SIP → OpenAI Realtime",
    ENGINE_ECONOMY: "Vobiz Stream → OpenAI ASR → LLM → TTS",
    ENGINE_ECONOMY_A: "Vobiz + Saaras ASR + Sarvam LLM + Bulbul TTS",
    ENGINE_ECONOMY_B: "Vobiz + Saaras ASR + DeepSeek Flash + Bulbul TTS",
}

ENGINE_TAGLINES: dict[str, str] = {
    ENGINE_PREMIUM: "Existing production path",
    ENGINE_ECONOMY: "Default for new tenants",
    ENGINE_ECONOMY_A: "Best starting point for India",
    ENGINE_ECONOMY_B: "Sarvam speech + DeepSeek LLM",
}

ENGINE_DESCRIPTIONS: dict[str, str] = {
    ENGINE_PREMIUM: "Designed for natural, real-time conversational experiences.",
    ENGINE_ECONOMY: (
        "Lower-cost cascade using OpenAI transcription, chat, and TTS on the "
        "existing Vobiz bidirectional Stream."
    ),
    ENGINE_ECONOMY_A: (
        "Vobiz WebSocket media with Sarvam Saaras speech recognition, Sarvam "
        "Token Factory LLM, and Bulbul TTS for Indian languages."
    ),
    ENGINE_ECONOMY_B: (
        "Vobiz WebSocket media with Sarvam Saaras speech recognition, DeepSeek "
        "Flash for the agent LLM, and Bulbul TTS playback."
    ),
}


def normalize_voice_engine(raw: str | None) -> str:
    key = (raw or ENGINE_PREMIUM).strip().lower().replace("-", "_")
    if key in {
        "economy_a",
        "economy_mistral",
        "voxtral_mistral",
        "mistral_small",
        "mistral_small_4",
    }:
        return ENGINE_ECONOMY_A
    if key in {
        "economy_b",
        "economy_deepseek",
        "voxtral_deepseek",
        "deepseek_flash",
        # Legacy Phase-2 id → Economy B
        "economy_vobiz_ws",
        "vobiz_ws",
        "vobiz_websocket",
        "economy_ws",
    }:
        return ENGINE_ECONOMY_B
    if key in {"premium", "realtime", "premium_realtime", "quality"}:
        return ENGINE_PREMIUM
    if key in {"economy", "live", "cheap", "cascade", "economy_openai"}:
        return ENGINE_ECONOMY
    return ENGINE_PREMIUM


def is_vobiz_stream_engine(engine: str | None) -> bool:
    """True when inbound/outbound media uses Vobiz Answer URL + Stream WS."""
    key = normalize_voice_engine(engine)
    return key in {ENGINE_ECONOMY, ENGINE_ECONOMY_A, ENGINE_ECONOMY_B}


def is_voxtral_stack_engine(engine: str | None) -> bool:
    return normalize_voice_engine(engine) in VOXTRAL_STACK_ENGINES


def economy_is_configured(settings: Settings) -> bool:
    """OpenAI cascade ASR/LLM/TTS uses the same OpenAI project as Premium."""
    return bool(
        (settings.openai_api_key or "").strip()
        and (settings.openai_project_id or "").strip()
    )


def _sarvam_key_ok(settings: Settings) -> bool:
    return bool(
        (getattr(settings, "sarvam_api_key", None) or "").strip()
        or (getattr(settings, "sarvam_ai_api_key", None) or "").strip()
    )


def _voxtral_asr_ok(settings: Settings) -> bool:
    """Legacy Voxtral check — prefer Sarvam key for Economy A/B."""
    return _sarvam_key_ok(settings) or bool(
        (getattr(settings, "voxtral_asr_base_url", None) or "").strip()
    )


def _voxtral_tts_ok(settings: Settings) -> bool:
    return _sarvam_key_ok(settings) or bool(
        (getattr(settings, "voxtral_tts_base_url", None) or "").strip()
        or (getattr(settings, "voxtral_tts_api_key", None) or "").strip()
        or (getattr(settings, "economy_ws_tts_base_url", None) or "").strip()
        or (getattr(settings, "economy_ws_tts_api_key", None) or "").strip()
    )


def _vobiz_stream_ok(settings: Settings) -> bool:
    return bool(
        (settings.vobiz_auth_id or "").strip()
        and (settings.vobiz_auth_token or "").strip()
        and (settings.vobiz_phone_number or "").strip()
        and (getattr(settings, "public_base_url", None) or "").strip()
    )


def economy_a_is_configured(settings: Settings) -> bool:
    # Sarvam key covers ASR + TTS + Token Factory LLM for Economy A.
    return _sarvam_key_ok(settings) and _vobiz_stream_ok(settings)


def economy_b_is_configured(settings: Settings) -> bool:
    llm_ok = bool((getattr(settings, "deepseek_api_key", None) or "").strip())
    return (
        _sarvam_key_ok(settings)
        and llm_ok
        and _vobiz_stream_ok(settings)
    )


def economy_a_pipeline_ready(settings: Settings) -> bool:
    return bool(getattr(settings, "voice_economy_a_ready", False))


def economy_b_pipeline_ready(settings: Settings) -> bool:
    # Legacy VOICE_ECONOMY_VOBIZ_WS_READY also enables B.
    return bool(
        getattr(settings, "voice_economy_b_ready", False)
        or getattr(settings, "voice_economy_vobiz_ws_ready", False)
    )


def economy_a_is_ready(settings: Settings) -> bool:
    return economy_a_pipeline_ready(settings) and economy_a_is_configured(settings)


def economy_b_is_ready(settings: Settings) -> bool:
    return economy_b_pipeline_ready(settings) and economy_b_is_configured(settings)


# Back-compat helpers used by earlier Phase-2 wiring.
def economy_vobiz_ws_is_configured(settings: Settings) -> bool:
    return economy_b_is_configured(settings)


def economy_vobiz_ws_pipeline_ready(settings: Settings) -> bool:
    return economy_b_pipeline_ready(settings)


def economy_vobiz_ws_is_ready(settings: Settings) -> bool:
    return economy_b_is_ready(settings)


def _economy_model_label(settings: Settings) -> str:
    asr = (
        getattr(settings, "openai_cascade_asr_model", None) or "gpt-4o-mini-transcribe"
    ).strip()
    llm = (settings.openai_responses_model or "gpt-4.1-mini").strip()
    tts = (
        getattr(settings, "openai_cascade_tts_model", None) or "gpt-4o-mini-tts"
    ).strip()
    return f"{asr} → {llm} → {tts}"


def _sarvam_tts_model(settings: Settings) -> str:
    return (
        getattr(settings, "sarvam_tts_model", None)
        or getattr(settings, "voxtral_tts_model", None)
        or "bulbul:v4-flash"
    ).strip()


def _economy_a_model_label(settings: Settings) -> str:
    asr = (getattr(settings, "sarvam_asr_model", None) or "saaras:v4").strip()
    llm = (
        getattr(settings, "sarvam_llm_model", None) or "sarvam-105b-conversations"
    ).strip()
    return f"{asr} → {llm} → {_sarvam_tts_model(settings)}"


def _economy_b_model_label(settings: Settings) -> str:
    asr = (getattr(settings, "sarvam_asr_model", None) or "saaras:v4").strip()
    llm = (getattr(settings, "deepseek_model", None) or "deepseek-flash").strip()
    return f"{asr} → {llm} → {_sarvam_tts_model(settings)}"


def premium_is_configured(settings: Settings) -> bool:
    return bool(
        (settings.openai_api_key or "").strip()
        and (settings.openai_project_id or "").strip()
    )


def default_voice_engine_for_new_tenant(settings: Settings) -> str:
    """New tenants get OpenAI Economy only when OpenAI is configured; else Premium."""
    if economy_is_configured(settings):
        return ENGINE_ECONOMY
    return ENGINE_PREMIUM


def apply_voice_engine(settings: Settings, engine: str | None) -> Settings:
    """
    Apply cost profile first, then force inbound API from tenant engine.

    Tenant engine always wins over global VOICE_COST_PROFILE for inbound_api.
    """
    settings = apply_voice_cost_profile(settings)
    key = normalize_voice_engine(engine)
    profile = get_voice_cost_profile(settings)
    if is_vobiz_stream_engine(key):
        return settings.model_copy(
            update={
                "openai_inbound_api": "cascade",
                "voice_cost_profile": getattr(settings, "voice_cost_profile", None)
                or profile.key,
            }
        )
    updates: dict[str, Any] = {"openai_inbound_api": "realtime"}
    if profile.inbound_api == "live":
        from app.voice.cost_profile import PROFILES, rates_for_realtime_model

        balanced = PROFILES["balanced"]
        rates = rates_for_realtime_model(balanced.realtime_model)
        updates.update(
            {
                "openai_realtime_model": balanced.realtime_model,
                "openai_realtime_audio_input_per_mtok": rates["audio_in"],
                "openai_realtime_audio_output_per_mtok": rates["audio_out"],
                "openai_realtime_text_input_per_mtok": rates["text_in"],
                "openai_realtime_text_output_per_mtok": rates["text_out"],
                "openai_realtime_image_input_per_mtok": rates["image_in"],
                "openai_realtime_cached_audio_input_per_mtok": rates["cached_audio_in"],
                "openai_realtime_cached_text_input_per_mtok": rates["cached_text_in"],
            }
        )
    return settings.model_copy(update=updates)


def _stream_answer_hint(settings: Settings) -> str | None:
    public = (getattr(settings, "public_base_url", None) or "").strip().rstrip("/")
    if public:
        return f"Point Vobiz Application Answer URL to {public}/webhooks/vobiz/answer."
    return (
        "Point Vobiz Application Answer URL to POST /webhooks/vobiz/answer "
        "(set PUBLIC_BASE_URL)."
    )


def _flat_rate_block(settings: Settings) -> dict[str, Any]:
    rate = float(getattr(settings, "voice_economy_inr_per_minute", 1.0) or 1.0)
    currency = str(getattr(settings, "voice_economy_currency", None) or "INR").upper()
    label = f"₹{rate:g}/min" if currency == "INR" else f"{rate:g} {currency}/min"
    return {
        "currency": currency,
        "amount": rate,
        "label": label,
        "model": "raya_flat",
    }


def _voxtral_stack_readiness(
    settings: Settings,
    *,
    key: str,
    configured: bool,
    pipeline: bool,
    provider: str,
    model: str,
    missing_hint: str,
    ready_notes: str,
) -> dict[str, Any]:
    if not pipeline:
        status = "not_implemented"
        notes = (
            f"Provider pipeline not enabled yet ({missing_hint}). "
            "Media plane reuses Vobiz Stream; no fallback to other engines."
        )
    elif not configured:
        status = "not_configured"
        notes = (
            "Configure SARVAM_API_KEY (and DEEPSEEK_API_KEY for Economy B), "
            "plus Vobiz + PUBLIC_BASE_URL."
        )
    else:
        status = "available"
        notes = ready_notes
    return {
        "engine": key,
        "label": ENGINE_LABELS[key],
        "tagline": ENGINE_TAGLINES[key],
        "architecture": ENGINE_ARCHITECTURE[key],
        "description": ENGINE_DESCRIPTIONS[key],
        "status": status,
        "provider": provider,
        "model": model,
        "inbound_api": "cascade",
        "estimated_cost_per_minute": _flat_rate_block(settings),
        "notes": notes,
        "webhook_hint": _stream_answer_hint(settings) if status == "available" else None,
    }


def engine_readiness(settings: Settings, engine: str) -> dict[str, Any]:
    key = normalize_voice_engine(engine)

    if key == ENGINE_ECONOMY:
        ok = economy_is_configured(settings)
        return {
            "engine": key,
            "label": ENGINE_LABELS[key],
            "tagline": ENGINE_TAGLINES[key],
            "architecture": ENGINE_ARCHITECTURE[key],
            "description": ENGINE_DESCRIPTIONS[key],
            "status": "available" if ok else "not_configured",
            "provider": "openai",
            "model": _economy_model_label(settings),
            "inbound_api": "cascade",
            "estimated_cost_per_minute": _flat_rate_block(settings),
            "notes": (
                "Inbound audio terminates on BizVoice via Vobiz Stream (OpenAI cascade)."
                if ok
                else "OpenAI API key / project required for OpenAI Economy cascade."
            ),
            "webhook_hint": _stream_answer_hint(settings) if ok else None,
        }

    if key == ENGINE_ECONOMY_A:
        return _voxtral_stack_readiness(
            settings,
            key=key,
            configured=economy_a_is_configured(settings),
            pipeline=economy_a_pipeline_ready(settings),
            provider="saaras+sarvam-llm+bulbul",
            model=_economy_a_model_label(settings),
            missing_hint="set VOICE_ECONOMY_A_READY after providers are wired",
            ready_notes=(
                "Vobiz + Saaras ASR + Sarvam LLM + Bulbul TTS. "
                "Does not fall back to Economy B, OpenAI cascade, or Premium."
            ),
        )

    if key == ENGINE_ECONOMY_B:
        return _voxtral_stack_readiness(
            settings,
            key=key,
            configured=economy_b_is_configured(settings),
            pipeline=economy_b_pipeline_ready(settings),
            provider="saaras+deepseek+bulbul",
            model=_economy_b_model_label(settings),
            missing_hint="set VOICE_ECONOMY_B_READY after providers are wired",
            ready_notes=(
                "Vobiz + Saaras ASR + DeepSeek Flash + Bulbul TTS. "
                "Does not fall back to Economy A, OpenAI cascade, or Premium."
            ),
        )

    ok = premium_is_configured(settings)
    profile = get_voice_cost_profile(settings)
    model = (
        settings.openai_realtime_model
        if profile.inbound_api != "live"
        else "gpt-realtime-2.1-mini"
    )
    return {
        "engine": key,
        "label": ENGINE_LABELS[key],
        "tagline": ENGINE_TAGLINES[key],
        "architecture": ENGINE_ARCHITECTURE[key],
        "description": ENGINE_DESCRIPTIONS[key],
        "status": "available" if ok else "not_configured",
        "provider": "openai",
        "model": (model or "").strip() or None,
        "inbound_api": "realtime",
        "estimated_cost_per_minute": None,
        "notes": (
            "Premium uses OpenAI Realtime token pricing (USD). "
            "Per-minute estimate appears after a call with usage."
            if ok
            else "OpenAI API key / project required for Realtime."
        ),
        "webhook_hint": (
            "Subscribe OpenAI webhook to realtime.call.incoming." if ok else None
        ),
    }


def voice_engines_catalog(settings: Settings, production: str | None) -> dict[str, Any]:
    prod = normalize_voice_engine(production)
    engines = []
    for key in ALL_VOICE_ENGINES:
        info = engine_readiness(settings, key)
        if key == prod:
            info["selection"] = "active_for_production"
        elif info["status"] == "available":
            info["selection"] = "available_for_testing"
        elif info["status"] == "not_implemented":
            info["selection"] = "not_implemented"
        else:
            info["selection"] = "not_configured"
        engines.append(info)
    return {
        "production_engine": prod,
        "engines": engines,
        "default_for_new_tenants": default_voice_engine_for_new_tenant(settings),
    }
