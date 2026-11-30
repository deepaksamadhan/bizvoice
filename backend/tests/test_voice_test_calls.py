"""Stage C: test-call metadata isolation + report builder."""

from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

from app.config import Settings
from app.voice.engines import ENGINE_ECONOMY, ENGINE_PREMIUM
from app.voice.test_calls import (
    build_test_call_metadata,
    build_test_call_report,
    is_test_call_metadata,
)


def test_test_metadata_marks_billing_exclusion():
    meta = build_test_call_metadata(
        engine=ENGINE_ECONOMY,
        production_engine=ENGINE_PREMIUM,
        actor="user-1",
    )
    assert meta["is_test"] is True
    assert meta["exclude_from_production_billing"] is True
    assert meta["voice_engine"] == ENGINE_ECONOMY
    assert meta["production_engine_at_test"] == ENGINE_PREMIUM
    assert meta["outbound_transport"] == "vobiz_stream"
    assert meta["openai_api"] == "cascade"
    assert is_test_call_metadata(meta)
    assert not is_test_call_metadata({"voice_engine": ENGINE_PREMIUM})


def test_premium_test_metadata_uses_live_sip():
    meta = build_test_call_metadata(
        engine=ENGINE_PREMIUM,
        production_engine=ENGINE_PREMIUM,
        actor="user-1",
        outbound_transport="live_sip",
    )
    assert meta["outbound_transport"] == "live_sip"
    assert meta["openai_api"] == "live"


def test_report_includes_openai_live_and_customer_quote():
    settings = Settings(
        openai_api_key="sk-test",
        openai_project_id="proj_test",
        openai_live_model="gpt-live-1",
        openai_live_active_per_minute=0.05,
        voice_economy_inr_per_minute=1.0,
        voice_economy_currency="INR",
    )
    call = SimpleNamespace(
        id=uuid4(),
        direction="outbound",
        from_e164="918064264485",
        to_e164="916307363671",
        status="completed",
        duration_sec=120,
        started_at=datetime.now(timezone.utc),
        ended_at=datetime.now(timezone.utc),
        metadata_json={
            "is_test": True,
            "voice_engine": ENGINE_ECONOMY,
            "openai_api": "live",
            "openai_live_model": "gpt-live-1",
        },
    )
    report = build_test_call_report(settings, call)  # type: ignore[arg-type]
    assert report["is_test"] is True
    assert report["engine"] == ENGINE_ECONOMY
    assert report["model"] == "gpt-live-1"
    # OpenAI Live: 2 min × $0.05 = $0.10
    assert report["ai_cost"]["currency"] == "USD"
    assert report["ai_cost"]["amount"] == 0.1
    assert report["ai_cost"]["model"] == "gpt-live-1"
    # Customer quote: 2 min × ₹1 = ₹2
    assert report["economy_quote"]["currency"] == "INR"
    assert report["economy_quote"]["amount"] == 2.0
    assert report["estimated_cost_per_connected_minute"]["amount"] == 1.0
    assert report["total_estimated_cost"]["currency"] == "USD"
    assert report["total_estimated_cost"]["amount"] == 0.1
    assert "Live SIP" in report["limitation"] or "Live" in report["limitation"]


def test_cascade_test_report_uses_stream_transport():
    settings = Settings(
        openai_api_key="sk-test",
        openai_project_id="proj_test",
        voice_economy_inr_per_minute=1.0,
        public_base_url="https://ex.ngrok-free.app",
    )
    call = SimpleNamespace(
        id=uuid4(),
        direction="outbound",
        from_e164="918064264485",
        to_e164="916307363671",
        status="completed",
        duration_sec=60,
        started_at=datetime.now(timezone.utc),
        ended_at=datetime.now(timezone.utc),
        metadata_json={
            "is_test": True,
            "voice_engine": ENGINE_ECONOMY,
            "openai_api": "cascade",
            "outbound_transport": "vobiz_stream",
            "cascade_usage": {
                "asr_turns": 2,
                "llm_turns": 2,
                "tts_chars": 40,
                "tool_calls": 1,
            },
        },
    )
    report = build_test_call_report(settings, call)  # type: ignore[arg-type]
    assert report["outbound_transport"] == "vobiz_stream"
    assert report["asr_usage"]["turns"] == 2
    assert report["tts_usage"]["chars"] == 40
    assert "Stream" in report["limitation"]


def test_economy_cost_estimate_helper():
    from app.voice.costing import estimate_economy_inr

    settings = Settings(voice_economy_inr_per_minute=1.0)
    est = estimate_economy_inr(settings, duration_sec=90)
    assert est["currency"] == "INR"
    assert est["amount"] == 1.5
    assert est["parts"]["rate_per_minute"] == 1.0
