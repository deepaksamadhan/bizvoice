"""Stage B: tenant voice engine defaults, normalize, production switch rules."""

from __future__ import annotations

from app.config import Settings
from app.voice.engines import (
    ENGINE_ECONOMY,
    ENGINE_ECONOMY_A,
    ENGINE_ECONOMY_B,
    ENGINE_PREMIUM,
    apply_voice_engine,
    default_voice_engine_for_new_tenant,
    economy_a_is_ready,
    economy_b_is_ready,
    engine_readiness,
    is_vobiz_stream_engine,
    is_voxtral_stack_engine,
    normalize_voice_engine,
    voice_engines_catalog,
)


def test_normalize_aliases():
    assert normalize_voice_engine("premium") == ENGINE_PREMIUM
    assert normalize_voice_engine("realtime") == ENGINE_PREMIUM
    assert normalize_voice_engine("economy") == ENGINE_ECONOMY
    assert normalize_voice_engine("live") == ENGINE_ECONOMY
    assert normalize_voice_engine("economy_a") == ENGINE_ECONOMY_A
    assert normalize_voice_engine("mistral_small_4") == ENGINE_ECONOMY_A
    assert normalize_voice_engine("economy_b") == ENGINE_ECONOMY_B
    assert normalize_voice_engine("deepseek_flash") == ENGINE_ECONOMY_B
    # Legacy Phase-2 id maps to Economy B
    assert normalize_voice_engine("economy_vobiz_ws") == ENGINE_ECONOMY_B
    assert normalize_voice_engine(None) == ENGINE_PREMIUM


def test_economy_a_b_not_collapsed_to_openai_economy():
    assert normalize_voice_engine("economy_a") != ENGINE_ECONOMY
    assert normalize_voice_engine("economy_b") != ENGINE_ECONOMY
    assert is_vobiz_stream_engine(ENGINE_ECONOMY_A)
    assert is_vobiz_stream_engine(ENGINE_ECONOMY_B)
    assert is_voxtral_stack_engine(ENGINE_ECONOMY_A)
    assert is_voxtral_stack_engine(ENGINE_ECONOMY_B)
    assert not is_voxtral_stack_engine(ENGINE_ECONOMY)
    assert not is_vobiz_stream_engine(ENGINE_PREMIUM)


def test_new_tenant_defaults_to_economy_a_when_ready():
    settings = Settings(
        openai_api_key="sk-test",
        openai_project_id="proj_test",
        voice_economy_a_ready=True,
        sarvam_api_key="sk-sarvam",
        vobiz_auth_id="MA_TEST",
        vobiz_auth_token="tok",
        vobiz_phone_number="+918000000000",
        public_base_url="https://ex.ngrok-free.app",
    )
    assert default_voice_engine_for_new_tenant(settings) == ENGINE_ECONOMY_A


def test_new_tenant_defaults_to_premium_when_economy_a_not_ready():
    settings = Settings(
        openai_api_key="sk-test",
        openai_project_id="proj_test",
        voice_economy_a_ready=False,
        voice_economy_b_ready=False,
        voice_economy_vobiz_ws_ready=False,
        sarvam_api_key="",
        sarvam_ai_api_key="",
    )
    assert default_voice_engine_for_new_tenant(settings) == ENGINE_PREMIUM


def test_apply_economy_forces_cascade_inbound():
    settings = Settings(
        openai_api_key="sk-test",
        openai_project_id="proj_test",
        voice_cost_profile="quality",
        openai_inbound_api="realtime",
    )
    applied = apply_voice_engine(settings, ENGINE_ECONOMY)
    assert applied.openai_inbound_api == "cascade"


def test_apply_economy_a_and_b_force_cascade_inbound():
    settings = Settings(
        openai_api_key="sk-test",
        openai_project_id="proj_test",
        openai_inbound_api="realtime",
    )
    assert apply_voice_engine(settings, ENGINE_ECONOMY_A).openai_inbound_api == "cascade"
    assert apply_voice_engine(settings, ENGINE_ECONOMY_B).openai_inbound_api == "cascade"


def test_economy_a_not_implemented_until_ready_flag():
    settings = Settings(voice_economy_a_ready=False)
    info = engine_readiness(settings, ENGINE_ECONOMY_A)
    assert info["status"] == "not_implemented"
    assert "saaras" in info["provider"]
    assert "Sarvam" in info["architecture"]
    assert not economy_a_is_ready(settings)


def test_economy_b_not_implemented_until_ready_flag():
    settings = Settings(voice_economy_b_ready=False)
    info = engine_readiness(settings, ENGINE_ECONOMY_B)
    assert info["status"] == "not_implemented"
    assert "deepseek" in info["provider"]
    assert "DeepSeek Flash" in info["architecture"]
    assert not economy_b_is_ready(settings)


def test_economy_a_ready_when_configured():
    settings = Settings(
        voice_economy_a_ready=True,
        sarvam_api_key="sk_test_sarvam",
        vobiz_auth_id="id",
        vobiz_auth_token="tok",
        vobiz_phone_number="+918000000000",
        public_base_url="https://ex.ngrok-free.app",
    )
    assert economy_a_is_ready(settings)
    assert engine_readiness(settings, ENGINE_ECONOMY_A)["status"] == "available"


def test_economy_b_ready_when_configured():
    settings = Settings(
        voice_economy_b_ready=True,
        sarvam_api_key="sk_test_sarvam",
        deepseek_api_key="sk-deep",
        vobiz_auth_id="id",
        vobiz_auth_token="tok",
        vobiz_phone_number="+918000000000",
        public_base_url="https://ex.ngrok-free.app",
    )
    assert economy_b_is_ready(settings)
    assert engine_readiness(settings, ENGINE_ECONOMY_B)["status"] == "available"


def test_catalog_omits_removed_openai_and_economy_b():
    settings = Settings(
        openai_api_key="sk-test",
        openai_project_id="proj_test",
        openai_cascade_asr_model="gpt-4o-mini-transcribe",
        openai_responses_model="gpt-4.1-mini",
        openai_cascade_tts_model="gpt-4o-mini-tts",
        public_base_url="https://ex.ngrok-free.app",
    )
    catalog = voice_engines_catalog(settings, ENGINE_ECONOMY)
    ids = {e["engine"] for e in catalog["engines"]}
    assert ENGINE_ECONOMY not in ids
    assert ENGINE_ECONOMY_B not in ids
    assert ids == {ENGINE_ECONOMY_A, ENGINE_PREMIUM}
    assert catalog["production_engine"] == ENGINE_ECONOMY


def test_apply_premium_forces_realtime_even_if_global_economy():
    settings = Settings(
        openai_api_key="sk-test",
        openai_project_id="proj_test",
        voice_cost_profile="economy",
        openai_inbound_api="live",
    )
    applied = apply_voice_engine(settings, ENGINE_PREMIUM)
    assert applied.openai_inbound_api == "realtime"


def test_catalog_marks_production_selectable_only():
    settings = Settings(
        openai_api_key="sk-test",
        openai_project_id="proj_test",
        # Isolate from developer .env READY/credentials.
        voice_economy_a_ready=False,
        voice_economy_b_ready=False,
        voice_economy_vobiz_ws_ready=False,
        sarvam_api_key="",
        sarvam_ai_api_key="",
        voxtral_asr_base_url="",
        mistral_api_key="",
        deepseek_api_key="",
    )
    catalog = voice_engines_catalog(settings, ENGINE_PREMIUM)
    assert catalog["production_engine"] == ENGINE_PREMIUM
    by_engine = {e["engine"]: e for e in catalog["engines"]}
    assert set(by_engine) == {ENGINE_ECONOMY_A, ENGINE_PREMIUM}
    assert by_engine[ENGINE_PREMIUM]["selection"] == "active_for_production"
    assert by_engine[ENGINE_ECONOMY_A]["selection"] == "not_implemented"
    assert len(catalog["engines"]) == 2
    assert catalog["selectable_engines"] == [ENGINE_ECONOMY_A, ENGINE_PREMIUM]
