"""Selectable voice cost profiles (quality / balanced / economy)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.config import Settings

# Public list rates ($ / 1M tokens) for cost estimates.
_RATES_REALTIME_21 = {
    "audio_in": 32.0,
    "audio_out": 64.0,
    "text_in": 4.0,
    "text_out": 24.0,
    "image_in": 5.0,
    "cached_audio_in": 0.40,
    "cached_text_in": 0.40,
}
_RATES_REALTIME_21_MINI = {
    "audio_in": 10.0,
    "audio_out": 20.0,
    "text_in": 0.60,
    "text_out": 2.40,
    "image_in": 0.80,
    "cached_audio_in": 0.30,
    "cached_text_in": 0.06,
}


@dataclass(frozen=True)
class VoiceCostProfile:
    key: str
    label: str
    realtime_model: str
    inbound_api: str
    # OpenAI Realtime truncation (limits growing context cost).
    truncation: dict[str, Any] | None
    summary: str


PROFILES: dict[str, VoiceCostProfile] = {
    "quality": VoiceCostProfile(
        key="quality",
        label="Quality",
        realtime_model="gpt-realtime-2.1",
        inbound_api="realtime",
        truncation={
            "type": "retention_ratio",
            "retention_ratio": 0.9,
            "token_limits": {"post_instructions": 16000},
        },
        summary="Best speech-to-speech quality; highest OpenAI token cost.",
    ),
    "balanced": VoiceCostProfile(
        key="balanced",
        label="Balanced",
        realtime_model="gpt-realtime-2.1-mini",
        inbound_api="realtime",
        truncation={
            "type": "retention_ratio",
            "retention_ratio": 0.8,
            "token_limits": {"post_instructions": 8000},
        },
        summary="Mini Realtime + context cap — typically ~3–6× cheaper than quality.",
    ),
    "economy": VoiceCostProfile(
        key="economy",
        label="Economy",
        realtime_model="gpt-realtime-2.1-mini",
        inbound_api="live",
        truncation={
            "type": "retention_ratio",
            "retention_ratio": 0.7,
            "token_limits": {"post_instructions": 6000},
        },
        summary=(
            "Live SIP inbound (per-minute voice) + mini backend. "
            "Requires live.transport.incoming webhook. Closest to flat ₹/min economics."
        ),
    ),
}


def normalize_profile_key(raw: str | None) -> str:
    key = (raw or "balanced").strip().lower()
    if key in PROFILES:
        return key
    # Aliases
    if key in {"cheap", "low", "cost"}:
        return "economy"
    if key in {"best", "hq", "high"}:
        return "quality"
    return "balanced"


def get_voice_cost_profile(settings: Settings) -> VoiceCostProfile:
    return PROFILES[normalize_profile_key(getattr(settings, "voice_cost_profile", None))]


def rates_for_realtime_model(model: str | None) -> dict[str, float]:
    name = (model or "").lower()
    if "mini" in name:
        return dict(_RATES_REALTIME_21_MINI)
    return dict(_RATES_REALTIME_21)


def apply_voice_cost_profile(settings: Settings) -> Settings:
    """
    Apply VOICE_COST_PROFILE onto a settings copy.

    Explicit OPENAI_REALTIME_MODEL / OPENAI_INBOUND_API still win when the
    profile would only supply defaults — profile always sets model + inbound
    so one env knob switches cost mode.
    """
    profile = get_voice_cost_profile(settings)
    rates = rates_for_realtime_model(profile.realtime_model)
    return settings.model_copy(
        update={
            "openai_realtime_model": profile.realtime_model,
            "openai_inbound_api": profile.inbound_api,
            "openai_realtime_audio_input_per_mtok": rates["audio_in"],
            "openai_realtime_audio_output_per_mtok": rates["audio_out"],
            "openai_realtime_text_input_per_mtok": rates["text_in"],
            "openai_realtime_text_output_per_mtok": rates["text_out"],
            "openai_realtime_image_input_per_mtok": rates["image_in"],
            "openai_realtime_cached_audio_input_per_mtok": rates["cached_audio_in"],
            "openai_realtime_cached_text_input_per_mtok": rates["cached_text_in"],
        }
    )


def realtime_truncation_payload(settings: Settings) -> dict[str, Any] | None:
    profile = get_voice_cost_profile(settings)
    return profile.truncation
