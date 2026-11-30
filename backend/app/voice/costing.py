"""Per-call AI + Vobiz cost estimation (OpenAI / Sarvam + telephony)."""

from __future__ import annotations

from typing import Any

from app.config import Settings

# Soft tokens per LLM turn when cascade_usage has no token counters.
_SOFT_LLM_IN_TOKENS = 900
_SOFT_LLM_OUT_TOKENS = 150
# Average caller utterance length when asr_audio_sec is absent.
_SOFT_ASR_SEC_PER_TURN = 4.0
# Caller talk share of connected time (duration-only ASR ballpark).
_SOFT_CALLER_TALK_FRACTION = 0.45
# Agent speech chars/min of talk time when tts_chars absent.
_SOFT_TTS_CHARS_PER_TALK_MIN = 140.0


def _f(value: Any) -> float:
    try:
        if value is None or value == "":
            return 0.0
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _i(value: Any) -> int:
    try:
        if value is None or value == "":
            return 0
        return int(value)
    except (TypeError, ValueError):
        return 0


def parse_usage_delta(usage: dict[str, Any] | None) -> dict[str, int]:
    """Normalize one Realtime response.usage blob into additive counters."""
    usage = usage or {}
    inp = usage.get("input_token_details") or {}
    out = usage.get("output_token_details") or {}
    cached = _i(inp.get("cached_tokens"))
    # Prefer modality splits; fall back to totals when details are absent.
    in_audio = _i(inp.get("audio_tokens"))
    in_text = _i(inp.get("text_tokens"))
    in_image = _i(inp.get("image_tokens"))
    if in_audio + in_text + in_image == 0:
        # Some payloads only expose aggregate input_tokens.
        remaining = max(0, _i(usage.get("input_tokens")) - cached)
        in_audio = remaining
    out_audio = _i(out.get("audio_tokens"))
    out_text = _i(out.get("text_tokens"))
    if out_audio + out_text == 0:
        out_audio = _i(usage.get("output_tokens"))
    return {
        "input_audio_tokens": in_audio,
        "input_text_tokens": in_text,
        "input_image_tokens": in_image,
        "input_cached_tokens": cached,
        "output_audio_tokens": out_audio,
        "output_text_tokens": out_text,
        "responses": 1,
    }


def accumulate_usage(
    existing: dict[str, Any] | None, delta: dict[str, int]
) -> dict[str, int]:
    base = {
        "input_audio_tokens": 0,
        "input_text_tokens": 0,
        "input_image_tokens": 0,
        "input_cached_tokens": 0,
        "output_audio_tokens": 0,
        "output_text_tokens": 0,
        "responses": 0,
    }
    for key in base:
        base[key] = _i((existing or {}).get(key)) + _i(delta.get(key))
    return base


def estimate_openai_realtime_usd(
    settings: Settings,
    usage: dict[str, Any] | None,
    *,
    model: str | None = None,
) -> dict[str, Any]:
    """Price Realtime token usage using model-aware $/1M rates."""
    from app.voice.cost_profile import rates_for_realtime_model

    u = accumulate_usage(None, {
        k: _i((usage or {}).get(k))
        for k in (
            "input_audio_tokens",
            "input_text_tokens",
            "input_image_tokens",
            "input_cached_tokens",
            "output_audio_tokens",
            "output_text_tokens",
            "responses",
        )
    })
    # Cached tokens are billed at the cached rate; remaining audio/text at full.
    # Details already split modality totals; treat cached as audio-preferring discount.
    cached = u["input_cached_tokens"]
    audio_in = max(0, u["input_audio_tokens"])
    text_in = max(0, u["input_text_tokens"])
    image_in = max(0, u["input_image_tokens"])
    cached_audio = min(cached, audio_in)
    cached_text = min(max(0, cached - cached_audio), text_in)
    billable_audio_in = max(0, audio_in - cached_audio)
    billable_text_in = max(0, text_in - cached_text)

    model_name = (
        model
        or (usage or {}).get("model")
        or settings.openai_realtime_model
        or "gpt-realtime-2.1"
    )
    rates = rates_for_realtime_model(str(model_name))
    # Prefer explicit settings when they already match the model family.
    audio_in_rate = settings.openai_realtime_audio_input_per_mtok or rates["audio_in"]
    audio_out_rate = settings.openai_realtime_audio_output_per_mtok or rates["audio_out"]
    text_in_rate = settings.openai_realtime_text_input_per_mtok or rates["text_in"]
    text_out_rate = settings.openai_realtime_text_output_per_mtok or rates["text_out"]
    image_in_rate = settings.openai_realtime_image_input_per_mtok or rates["image_in"]
    cached_audio_rate = (
        settings.openai_realtime_cached_audio_input_per_mtok or rates["cached_audio_in"]
    )
    cached_text_rate = (
        settings.openai_realtime_cached_text_input_per_mtok or rates["cached_text_in"]
    )
    # If settings still look like full 2.1 but model is mini, use mini table.
    if "mini" in str(model_name).lower() and audio_in_rate >= 30:
        audio_in_rate = rates["audio_in"]
        audio_out_rate = rates["audio_out"]
        text_in_rate = rates["text_in"]
        text_out_rate = rates["text_out"]
        image_in_rate = rates["image_in"]
        cached_audio_rate = rates["cached_audio_in"]
        cached_text_rate = rates["cached_text_in"]

    def usd(tokens: int, per_mtok: float) -> float:
        return (tokens / 1_000_000.0) * per_mtok

    parts = {
        "audio_input": usd(billable_audio_in, audio_in_rate),
        "audio_input_cached": usd(cached_audio, cached_audio_rate),
        "text_input": usd(billable_text_in, text_in_rate),
        "text_input_cached": usd(cached_text, cached_text_rate),
        "image_input": usd(image_in, image_in_rate),
        "audio_output": usd(u["output_audio_tokens"], audio_out_rate),
        "text_output": usd(u["output_text_tokens"], text_out_rate),
    }
    total = round(sum(parts.values()), 6)
    return {
        "provider": "openai",
        "model_family": "realtime",
        "model": model_name,
        "currency": "USD",
        "amount": total,
        "parts": {k: round(v, 6) for k, v in parts.items()},
        "usage": u,
        "estimated": True,
    }


def estimate_openai_live_usd(
    settings: Settings, *, duration_sec: int | None, answered: bool = True
) -> dict[str, Any]:
    """Live SIP bills per minute (active while answered)."""
    secs = max(0, int(duration_sec or 0))
    minutes = secs / 60.0
    rate = (
        settings.openai_live_active_per_minute
        if answered
        else settings.openai_live_standby_per_minute
    )
    amount = round(minutes * rate, 6)
    return {
        "provider": "openai",
        "model_family": "live",
        "currency": "USD",
        "amount": amount,
        "parts": {
            "active_minutes": round(minutes, 4) if answered else 0.0,
            "standby_minutes": 0.0 if answered else round(minutes, 4),
            "rate_per_minute": rate,
        },
        "usage": {"duration_sec": secs},
        "estimated": True,
    }


def estimate_economy_inr(
    settings: Settings, *, duration_sec: int | None
) -> dict[str, Any]:
    """
    Raya-style Economy quote: flat INR per connected minute.

    This is the customer-facing Economy estimate (not OpenAI USD list rates).
    """
    secs = max(0, int(duration_sec or 0))
    minutes = secs / 60.0
    rate = float(getattr(settings, "voice_economy_inr_per_minute", 1.0) or 1.0)
    currency = str(
        getattr(settings, "voice_economy_currency", None) or "INR"
    ).upper()
    amount = round(minutes * rate, 4)
    margin = float(getattr(settings, "voice_economy_margin_pct", 0.0) or 0.0)
    parts: dict[str, Any] = {
        "connected_minutes": round(minutes, 4),
        "rate_per_minute": rate,
    }
    if margin > 0:
        parts["target_margin_pct"] = margin
    return {
        "provider": "bizvoice_economy",
        "model_family": "economy_flat",
        "currency": currency,
        "amount": amount,
        "parts": parts,
        "usage": {"duration_sec": secs},
        "estimated": True,
        "note": (
            f"Flat {currency} {rate:g}/min (Raya-style Economy)"
            + (f"; target margin {margin:g}%" if margin > 0 else "")
        ),
    }


def estimate_openai_cascade_usd(
    settings: Settings,
    *,
    duration_sec: int | None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Soft OpenAI provider estimate for ASR→LLM→TTS cascade (not Live SIP).

    Prefers ``metadata.cascade_usage`` turn/char counters when present; else
    duration ballpark (~$0.003/min ASR, ~$0.015/min TTS, LLM allowance).
    """
    meta = metadata or {}
    secs = max(0, int(duration_sec or 0))
    minutes = secs / 60.0
    usage = meta.get("cascade_usage") if isinstance(meta.get("cascade_usage"), dict) else {}
    asr_turns = int(usage.get("asr_turns") or 0)
    llm_turns = int(usage.get("llm_turns") or 0)
    tts_chars = int(usage.get("tts_chars") or 0)
    tool_calls = int(usage.get("tool_calls") or 0)

    if asr_turns or llm_turns or tts_chars:
        # Rough per-turn / per-char soft rates (USD).
        asr = asr_turns * 0.002
        llm = llm_turns * 0.004 + tool_calls * 0.001
        tts = (tts_chars / 1000.0) * 0.015
    else:
        asr_rate = 0.003
        tts_rate = 0.015
        llm_rate = 0.008
        talk = _SOFT_CALLER_TALK_FRACTION
        asr = minutes * talk * asr_rate
        tts = minutes * talk * tts_rate
        llm = minutes * llm_rate
    amount = round(asr + tts + llm, 6)
    asr_m = str(
        meta.get("cascade_asr_model")
        or getattr(settings, "openai_cascade_asr_model", None)
        or "gpt-4o-mini-transcribe"
    )
    llm_m = str(
        meta.get("cascade_llm_model")
        or settings.openai_responses_model
        or "gpt-4.1-mini"
    )
    tts_m = str(
        meta.get("cascade_tts_model")
        or getattr(settings, "openai_cascade_tts_model", None)
        or "gpt-4o-mini-tts"
    )
    return {
        "provider": "openai",
        "model_family": "cascade",
        "model": f"{asr_m} → {llm_m} → {tts_m}",
        "currency": "USD",
        "amount": amount if (secs > 0 or asr_turns or llm_turns or tts_chars) else 0.0,
        "parts": {
            "asr_usd": round(asr, 6),
            "llm_usd": round(llm, 6),
            "tts_usd": round(tts, 6),
            "connected_minutes": round(minutes, 4),
            "asr_turns": asr_turns,
            "llm_turns": llm_turns,
            "tts_chars": tts_chars,
            "tool_calls": tool_calls,
        },
        "usage": {"duration_sec": secs, **dict(usage)},
        "estimated": True,
        "note": (
            "Est. OpenAI cascade (ASR+LLM+TTS), not Live SIP. "
            "Customer Economy quote is the flat INR/min."
        ),
    }


def _cascade_usage_bits(
    metadata: dict[str, Any] | None,
) -> tuple[dict[str, Any], int, int, int, int, float]:
    meta = metadata or {}
    usage = meta.get("cascade_usage") if isinstance(meta.get("cascade_usage"), dict) else {}
    asr_turns = int(usage.get("asr_turns") or 0)
    llm_turns = int(usage.get("llm_turns") or 0)
    tts_chars = int(usage.get("tts_chars") or 0)
    tool_calls = int(usage.get("tool_calls") or 0)
    asr_audio_sec = _f(usage.get("asr_audio_sec"))
    return usage, asr_turns, llm_turns, tts_chars, tool_calls, asr_audio_sec


def estimate_sarvam_cascade_inr(
    settings: Settings,
    *,
    duration_sec: int | None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Soft Sarvam PAYG estimate for Economy A/B (Saaras + LLM + Bulbul).

    ASR ₹/min of caller audio, TTS ₹/1k chars (Bulbul v4 Flash), LLM soft
    ₹/1M tokens (or per-turn soft tokens when counters are missing).
    """
    meta = metadata or {}
    secs = max(0, int(duration_sec or 0))
    minutes = secs / 60.0
    usage, asr_turns, llm_turns, tts_chars, tool_calls, asr_audio_sec = (
        _cascade_usage_bits(meta)
    )
    engine = str(meta.get("voice_engine") or "").strip().lower()
    is_b = engine in {
        "economy_b",
        "economy_deepseek",
        "voxtral_deepseek",
        "economy_vobiz_ws",
        "vobiz_ws",
    }

    asr_rate = float(getattr(settings, "sarvam_asr_inr_per_minute", 0.49) or 0.49)
    tts_rate = float(getattr(settings, "sarvam_tts_inr_per_1k_chars", 2.0) or 2.0)
    if is_b:
        llm_in_rate = float(
            getattr(settings, "deepseek_llm_input_inr_per_mtok", 14.0) or 14.0
        )
        llm_out_rate = float(
            getattr(settings, "deepseek_llm_output_inr_per_mtok", 55.0) or 55.0
        )
    else:
        llm_in_rate = float(
            getattr(settings, "sarvam_llm_input_inr_per_mtok", 10.0) or 10.0
        )
        llm_out_rate = float(
            getattr(settings, "sarvam_llm_output_inr_per_mtok", 25.0) or 25.0
        )

    has_usage = bool(asr_turns or llm_turns or tts_chars or asr_audio_sec > 0)
    if asr_audio_sec > 0:
        asr_min = asr_audio_sec / 60.0
    elif asr_turns:
        asr_min = (asr_turns * _SOFT_ASR_SEC_PER_TURN) / 60.0
    else:
        asr_min = minutes * _SOFT_CALLER_TALK_FRACTION
    asr = asr_min * asr_rate

    if tts_chars:
        tts = (tts_chars / 1000.0) * tts_rate
    else:
        talk_min = minutes * _SOFT_CALLER_TALK_FRACTION
        tts = (talk_min * _SOFT_TTS_CHARS_PER_TALK_MIN / 1000.0) * tts_rate

    in_tok = _i(usage.get("llm_input_tokens"))
    out_tok = _i(usage.get("llm_output_tokens"))
    if in_tok or out_tok:
        llm = (in_tok / 1_000_000.0) * llm_in_rate + (
            out_tok / 1_000_000.0
        ) * llm_out_rate
    else:
        turns = llm_turns if llm_turns else max(1, int(round(minutes * 2))) if minutes else 0
        llm = (
            (turns * _SOFT_LLM_IN_TOKENS / 1_000_000.0) * llm_in_rate
            + (turns * _SOFT_LLM_OUT_TOKENS / 1_000_000.0) * llm_out_rate
            + tool_calls * 0.02
        )

    amount = round(asr + tts + llm, 4)
    asr_m = str(
        meta.get("cascade_asr_model")
        or getattr(settings, "sarvam_asr_model", None)
        or "saaras:v4"
    )
    if is_b:
        llm_m = str(
            meta.get("cascade_llm_model")
            or getattr(settings, "deepseek_model", None)
            or "deepseek-flash"
        )
        provider = "sarvam+deepseek"
        stack = "Economy B (Saaras + DeepSeek + Bulbul)"
    else:
        llm_m = str(
            meta.get("cascade_llm_model")
            or getattr(settings, "sarvam_llm_model", None)
            or "sarvam-105b-conversations"
        )
        provider = "sarvam"
        stack = "Economy A (Saaras + sarvam-105b-conversations + Bulbul)"
    tts_m = str(
        meta.get("cascade_tts_model")
        or getattr(settings, "sarvam_tts_model", None)
        or "bulbul:v4-flash"
    )
    return {
        "provider": provider,
        "model_family": "cascade",
        "model": f"{asr_m} → {llm_m} → {tts_m}",
        "currency": "INR",
        "amount": amount if (secs > 0 or has_usage) else 0.0,
        "parts": {
            "asr_inr": round(asr, 4),
            "llm_inr": round(llm, 4),
            "tts_inr": round(tts, 4),
            "asr_minutes": round(asr_min, 4),
            "connected_minutes": round(minutes, 4),
            "asr_turns": asr_turns,
            "llm_turns": llm_turns,
            "tts_chars": tts_chars,
            "tool_calls": tool_calls,
            "asr_rate_inr_per_min": asr_rate,
            "tts_rate_inr_per_1k": tts_rate,
        },
        "usage": {"duration_sec": secs, **dict(usage)},
        "estimated": True,
        "note": (
            f"Est. {stack} at Sarvam PAYG "
            f"(ASR ₹{asr_rate:g}/min, TTS ₹{tts_rate:g}/1k chars). "
            "Customer quote is the flat INR/min."
        ),
    }


def estimate_vobiz_soft_inr(
    settings: Settings, *, duration_sec: int | None
) -> dict[str, Any] | None:
    """Soft telephony estimate when Vobiz hangup Cost is not yet available."""
    rate = float(getattr(settings, "voice_vobiz_inr_per_minute", 0.0) or 0.0)
    if rate <= 0:
        return None
    secs = max(0, int(duration_sec or 0))
    if secs <= 0:
        return None
    minutes = secs / 60.0
    currency = str(
        getattr(settings, "voice_vobiz_currency", None) or "INR"
    ).upper()
    amount = round(minutes * rate, 4)
    return {
        "provider": "vobiz",
        "currency": currency,
        "amount": amount,
        "estimated": True,
        "parts": {
            "connected_minutes": round(minutes, 4),
            "rate_per_minute": rate,
        },
        "usage": {"duration_sec": secs},
        "note": f"Est. Vobiz telephony @ {currency} {rate:g}/min (hangup Cost pending)",
    }


def extract_vobiz_cost(
    meta: dict[str, Any] | None,
    *,
    settings: Settings | None = None,
    duration_sec: int | None = None,
) -> dict[str, Any] | None:
    hangup = (meta or {}).get("vobiz_hangup") or {}
    raw = hangup.get("cost")
    if raw is None and (meta or {}).get("vobiz_cost") is not None:
        raw = (meta or {}).get("vobiz_cost")
    if raw is None:
        if settings is not None:
            return estimate_vobiz_soft_inr(settings, duration_sec=duration_sec)
        return None
    amount = _f(raw)
    currency = str(
        hangup.get("currency")
        or (meta or {}).get("vobiz_currency")
        or "USD"
    ).upper()
    return {
        "provider": "vobiz",
        "currency": currency,
        "amount": round(amount, 6),
        "estimated": False,
        "raw": raw,
    }


def build_call_cost(
    settings: Settings,
    *,
    metadata: dict[str, Any] | None,
    duration_sec: int | None = None,
    inbound_api: str | None = None,
) -> dict[str, Any]:
    """
    Combine AI provider estimate + Vobiz hangup/soft cost.

    When currencies differ (e.g. Vobiz INR + OpenAI USD), total is returned as a
    multi-currency map rather than a single summed number.
    """
    meta = dict(metadata or {})
    usage = meta.get("openai_usage") if isinstance(meta.get("openai_usage"), dict) else {}
    api = (inbound_api or meta.get("openai_api") or meta.get("api") or "realtime").lower()
    model = (
        meta.get("openai_realtime_model")
        or meta.get("openai_model")
        or settings.openai_realtime_model
    )
    voice_engine = str(meta.get("voice_engine") or "").strip().lower()
    is_sarvam_stack = voice_engine in {
        "economy_a",
        "economy_b",
        "economy_mistral",
        "voxtral_mistral",
        "economy_deepseek",
        "voxtral_deepseek",
        "economy_vobiz_ws",
        "vobiz_ws",
    }
    is_economy = voice_engine in {
        "economy",
        "live",
        "cheap",
        "cascade",
        "economy_a",
        "economy_b",
        "economy_vobiz_ws",
        "vobiz_ws",
    } or is_sarvam_stack
    is_cascade = (
        api.startswith("cascade")
        or bool(meta.get("cascade_phase"))
        or meta.get("answer_source") == "vobiz_stream"
    )

    openai_cost: dict[str, Any] | None = None
    economy_quote: dict[str, Any] | None = None
    if is_cascade:
        if is_sarvam_stack:
            openai_cost = estimate_sarvam_cascade_inr(
                settings, duration_sec=duration_sec, metadata=meta
            )
        else:
            openai_cost = estimate_openai_cascade_usd(
                settings, duration_sec=duration_sec, metadata=meta
            )
        economy_quote = estimate_economy_inr(settings, duration_sec=duration_sec)
    elif is_economy and is_sarvam_stack:
        openai_cost = estimate_sarvam_cascade_inr(
            settings, duration_sec=duration_sec, metadata=meta
        )
        economy_quote = estimate_economy_inr(settings, duration_sec=duration_sec)
    elif is_economy:
        # Legacy Economy via OpenAI Live SIP (e.g. outbound Test Voice).
        live_model = (
            meta.get("openai_live_model")
            or settings.openai_live_model
            or "gpt-live-1"
        )
        openai_cost = estimate_openai_live_usd(
            settings, duration_sec=duration_sec, answered=True
        )
        openai_cost = {
            **openai_cost,
            "model": str(live_model),
            "note": (
                f"OpenAI Live active rate "
                f"${settings.openai_live_active_per_minute:g}/min × duration"
            ),
        }
        economy_quote = estimate_economy_inr(settings, duration_sec=duration_sec)
    elif usage and any(_i(usage.get(k)) for k in (
        "input_audio_tokens",
        "input_text_tokens",
        "output_audio_tokens",
        "output_text_tokens",
        "input_cached_tokens",
    )):
        openai_cost = estimate_openai_realtime_usd(settings, usage, model=str(model or ""))
    elif api.startswith("live") or meta.get("model_family") == "live":
        openai_cost = estimate_openai_live_usd(
            settings, duration_sec=duration_sec, answered=True
        )
        openai_cost = {
            **openai_cost,
            "model": str(
                meta.get("openai_live_model")
                or settings.openai_live_model
                or "gpt-live-1"
            ),
        }
    elif duration_sec and duration_sec > 0 and not usage:
        # Realtime call with no persisted tokens — rough audio-minute proxy
        # using Live active rate as a soft fallback marker.
        openai_cost = {
            "provider": "openai",
            "model_family": "realtime",
            "currency": "USD",
            "amount": None,
            "parts": {},
            "usage": usage or {},
            "estimated": True,
            "note": "Token usage not captured for this call",
        }

    vobiz_cost = extract_vobiz_cost(
        meta, settings=settings, duration_sec=duration_sec
    )

    by_currency: dict[str, float] = {}
    # Provider costs only in total (AI + Vobiz). Economy INR quote is separate.
    for part in (openai_cost, vobiz_cost):
        if not part or part.get("amount") is None:
            continue
        cur = str(part.get("currency") or "USD").upper()
        by_currency[cur] = round(by_currency.get(cur, 0.0) + float(part["amount"]), 6)

    total: dict[str, Any]
    if len(by_currency) == 1:
        cur, amt = next(iter(by_currency.items()))
        total = {"currency": cur, "amount": amt, "by_currency": by_currency}
    elif by_currency:
        total = {"currency": "MIXED", "amount": None, "by_currency": by_currency}
    else:
        total = {"currency": "USD", "amount": None, "by_currency": {}}

    return {
        "openai": openai_cost,
        "vobiz": vobiz_cost,
        "economy_quote": economy_quote,
        "total": total,
        "available": bool(openai_cost and openai_cost.get("amount") is not None)
        or bool(vobiz_cost)
        or bool(economy_quote and economy_quote.get("amount") is not None),
        "pricing_model": (
            "economy_cascade_plus_flat"
            if is_cascade
            else ("economy_live_plus_flat" if is_economy else "standard")
        ),
    }
