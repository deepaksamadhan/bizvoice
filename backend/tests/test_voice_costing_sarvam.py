"""Economy A/B cost uses Sarvam INR + Vobiz (hangup or soft)."""

from app.config import Settings
from app.voice.costing import build_call_cost, estimate_sarvam_cascade_inr


def test_economy_a_sarvam_inr_not_openai_usd():
    settings = Settings(
        sarvam_asr_inr_per_minute=0.49,
        sarvam_tts_inr_per_1k_chars=2.0,
        sarvam_llm_input_inr_per_mtok=10.0,
        sarvam_llm_output_inr_per_mtok=25.0,
        voice_vobiz_inr_per_minute=0.40,
        voice_economy_inr_per_minute=1.0,
    )
    cost = build_call_cost(
        settings,
        metadata={
            "voice_engine": "economy_a",
            "answer_source": "vobiz_stream",
            "cascade_phase": 2,
            "cascade_usage": {
                "asr_turns": 3,
                "asr_audio_sec": 12.0,
                "llm_turns": 3,
                "tts_chars": 400,
                "tool_calls": 0,
            },
        },
        duration_sec=230,
    )
    ai = cost["openai"]
    assert ai is not None
    assert ai["currency"] == "INR"
    assert ai["provider"] == "sarvam"
    assert "Saaras" in (ai.get("note") or "") or "Economy A" in (ai.get("note") or "")
    assert ai["amount"] is not None and ai["amount"] > 0
    assert "asr_usd" not in (ai.get("parts") or {})
    assert "asr_inr" in (ai.get("parts") or {})

    vobiz = cost["vobiz"]
    assert vobiz is not None
    assert vobiz["currency"] == "INR"
    assert vobiz["estimated"] is True
    assert abs(float(vobiz["amount"]) - round(230 / 60.0 * 0.40, 4)) < 1e-6

    assert cost["total"]["currency"] == "INR"
    assert cost["total"]["amount"] is not None


def test_vobiz_hangup_cost_preferred_over_soft():
    settings = Settings(voice_vobiz_inr_per_minute=0.40)
    cost = build_call_cost(
        settings,
        metadata={
            "voice_engine": "economy_a",
            "answer_source": "vobiz_stream",
            "vobiz_hangup": {"cost": 1.25, "currency": "INR"},
        },
        duration_sec=120,
    )
    assert cost["vobiz"]["estimated"] is False
    assert cost["vobiz"]["amount"] == 1.25


def test_estimate_sarvam_uses_audio_sec():
    settings = Settings()
    est = estimate_sarvam_cascade_inr(
        settings,
        duration_sec=60,
        metadata={
            "voice_engine": "economy_a",
            "cascade_usage": {
                "asr_audio_sec": 60.0,
                "tts_chars": 1000,
                "llm_turns": 1,
            },
        },
    )
    # 1 min ASR @ 0.49 + 1k chars TTS @ 2.0 + soft LLM
    assert est["parts"]["asr_inr"] == 0.49
    assert est["parts"]["tts_inr"] == 2.0
    assert est["amount"] > 2.4
