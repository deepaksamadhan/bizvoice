from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

from app.agents.receptionist_prompt import (
    RECEPTIONIST_GREETING,
    RECEPTIONIST_INSTRUCTIONS,
)

# Always load backend/.env (works no matter which folder you start uvicorn from).
# Process env vars override .env; .env overrides the field defaults below.
_BACKEND_ROOT = Path(__file__).resolve().parent.parent
_ENV_FILE = _BACKEND_ROOT / ".env"


class Settings(BaseSettings):
    """
    Runtime config is loaded from backend/.env (and process environment).

    Field defaults are fallbacks only when the env key is missing or empty
    (``env_ignore_empty=True``). Prefer setting real values in ``.env``.

    Mapping (field → env key):
      app_name                    → APP_NAME
      app_env                     → APP_ENV
      app_version                 → APP_VERSION
      api_host                    → API_HOST
      api_port                    → API_PORT
      database_url                → DATABASE_URL
      openai_api_key              → OPENAI_API_KEY
      openai_project_id           → OPENAI_PROJECT_ID
      openai_webhook_secret       → OPENAI_WEBHOOK_SECRET
      openai_realtime_model       → OPENAI_REALTIME_MODEL
      openai_live_model           → OPENAI_LIVE_MODEL
      openai_responses_model      → OPENAI_RESPONSES_MODEL
      openai_inbound_api          → OPENAI_INBOUND_API
      voice_cost_profile          → VOICE_COST_PROFILE
      openai_embedding_model      → OPENAI_EMBEDDING_MODEL
      openai_voice                → OPENAI_VOICE
      skip_signature_validation   → SKIP_SIGNATURE_VALIDATION
      vobiz_auth_id               → VOBIZ_AUTH_ID
      vobiz_auth_token            → VOBIZ_AUTH_TOKEN
      vobiz_phone_number          → VOBIZ_PHONE_NUMBER
      vobiz_sip_provider_url      → VOBIZ_SIP_PROVIDER_URL
      vobiz_sip_username          → VOBIZ_SIP_USERNAME
      vobiz_sip_password          → VOBIZ_SIP_PASSWORD
      public_base_url             → PUBLIC_BASE_URL
      voice_cascade_echo          → VOICE_CASCADE_ECHO
      voice_cascade_content_type  → VOICE_CASCADE_CONTENT_TYPE
      openai_cascade_asr_model    → OPENAI_CASCADE_ASR_MODEL
      openai_cascade_tts_model    → OPENAI_CASCADE_TTS_MODEL
      voice_cascade_tts_sample_rate → VOICE_CASCADE_TTS_SAMPLE_RATE
      voice_cascade_vad_threshold → VOICE_CASCADE_VAD_THRESHOLD
      voice_cascade_vad_silence_ms → VOICE_CASCADE_VAD_SILENCE_MS
      voice_economy_a_ready       → VOICE_ECONOMY_A_READY
      voice_economy_b_ready       → VOICE_ECONOMY_B_READY
      voice_economy_vobiz_ws_ready → VOICE_ECONOMY_VOBIZ_WS_READY (legacy → B)
      sarvam_api_key              → SARVAM_API_KEY
      sarvam_ai_api_key           → SARVAM_AI_API_KEY (alias)
      sarvam_asr_model            → SARVAM_ASR_MODEL
      sarvam_asr_mode             → SARVAM_ASR_MODE
      sarvam_tts_model            → SARVAM_TTS_MODEL
      sarvam_tts_speaker          → SARVAM_TTS_SPEAKER
      sarvam_tts_language         → SARVAM_TTS_LANGUAGE
      sarvam_tts_sample_rate      → SARVAM_TTS_SAMPLE_RATE
      sarvam_llm_base_url         → SARVAM_LLM_BASE_URL
      sarvam_llm_model            → SARVAM_LLM_MODEL
      voxtral_asr_base_url        → VOXTRAL_ASR_BASE_URL (legacy)
      voxtral_asr_api_key         → VOXTRAL_ASR_API_KEY (legacy)
      voxtral_asr_model           → VOXTRAL_ASR_MODEL (legacy)
      voxtral_tts_base_url        → VOXTRAL_TTS_BASE_URL (legacy)
      voxtral_tts_api_key         → VOXTRAL_TTS_API_KEY (legacy)
      voxtral_tts_model           → VOXTRAL_TTS_MODEL (legacy)
      mistral_api_key             → MISTRAL_API_KEY (legacy Economy A)
      mistral_base_url            → MISTRAL_BASE_URL
      mistral_model               → MISTRAL_MODEL
      deepseek_api_key            → DEEPSEEK_API_KEY
      deepseek_base_url           → DEEPSEEK_BASE_URL
      deepseek_model              → DEEPSEEK_MODEL
      default_tenant_id           → DEFAULT_TENANT_ID
      ai_instructions             → AI_INSTRUCTIONS
      ai_greeting                 → AI_GREETING
      transfer_target             → TRANSFER_TARGET
      crm_base_url                → CRM_BASE_URL
      crm_service_token          → CRM_SERVICE_TOKEN
      crm_lookup_enabled         → CRM_LOOKUP_ENABLED
      whatsapp_access_token       → WHATSAPP_ACCESS_TOKEN
      whatsapp_phone_number_id    → WHATSAPP_PHONE_NUMBER_ID
      whatsapp_business_account_id→ WHATSAPP_BUSINESS_ACCOUNT_ID
      whatsapp_graph_version      → WHATSAPP_GRAPH_VERSION
      whatsapp_verify_token       → WHATSAPP_VERIFY_TOKEN
      whatsapp_app_secret         → WHATSAPP_APP_SECRET
      whatsapp_auto_reply         → WHATSAPP_AUTO_REPLY
      whatsapp_skip_signature_validation → WHATSAPP_SKIP_SIGNATURE_VALIDATION
      jwt_secret                  → JWT_SECRET
      jwt_algorithm               → JWT_ALGORITHM
      jwt_access_token_minutes    → JWT_ACCESS_TOKEN_MINUTES
      jwt_refresh_token_days      → JWT_REFRESH_TOKEN_DAYS
      api_key_pepper              → API_KEY_PEPPER
      credentials_encryption_key  → CREDENTIALS_ENCRYPTION_KEY
      cors_allow_origins          → CORS_ALLOW_ORIGINS
      rate_limit_auth_per_minute  → RATE_LIMIT_AUTH_PER_MINUTE
      rate_limit_whatsapp_per_minute → RATE_LIMIT_WHATSAPP_PER_MINUTE
    """

    model_config = SettingsConfigDict(
        env_file=str(_ENV_FILE),
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
        case_sensitive=False,
    )

    # --- app (override via .env) ---
    app_name: str = "BizVoice"
    app_env: str = "development"
    app_version: str = "0.1.0"
    api_host: str = "0.0.0.0"
    api_port: int = 8000

    # Required for DB access — set DATABASE_URL in .env (no live DB hardcode).
    database_url: str = ""

    # --- OpenAI (secrets from .env) ---
    openai_api_key: str = ""
    openai_project_id: str = ""
    openai_webhook_secret: str = ""
    openai_realtime_model: str = "gpt-realtime-2.1"
    openai_live_model: str = "gpt-live-1"
    openai_responses_model: str = "gpt-4.1-mini"
    # auto = accept whichever webhook arrives (realtime or live)
    # live = only live.transport.incoming; realtime = only realtime.call.incoming
    openai_inbound_api: str = "auto"
    # Cost mode: quality | balanced | economy (see app.voice.cost_profile)
    # Overrides realtime model + inbound API + estimate rates.
    voice_cost_profile: str = "balanced"
    openai_embedding_model: str = "text-embedding-3-small"
    openai_voice: str = "marin"
    skip_signature_validation: bool = False
    # Realtime pricing ($ / 1M tokens) — overridden by VOICE_COST_PROFILE rates
    openai_realtime_audio_input_per_mtok: float = 32.0
    openai_realtime_audio_output_per_mtok: float = 64.0
    openai_realtime_text_input_per_mtok: float = 4.0
    openai_realtime_text_output_per_mtok: float = 24.0
    openai_realtime_image_input_per_mtok: float = 5.0
    openai_realtime_cached_audio_input_per_mtok: float = 0.40
    openai_realtime_cached_text_input_per_mtok: float = 0.40
    # Live SIP pricing ($ / minute) — internal OpenAI Live list rates
    openai_live_active_per_minute: float = 0.05
    openai_live_standby_per_minute: float = 0.02
    # Economy customer-facing rate (Raya-style flat INR / connected minute)
    voice_economy_inr_per_minute: float = 1.0
    voice_economy_currency: str = "INR"
    # Soft margin vs estimated provider cost (display only; 0 = omit)
    voice_economy_margin_pct: float = 0.0
    # Cascade call hard stop (seconds)
    voice_cascade_max_sec: float = 600.0
    # Sarvam PAYG list rates (INR) — Economy A/B provider estimate
    # https://www.sarvam.ai/api-pricing / docs.sarvam.ai pricing
    sarvam_asr_inr_per_minute: float = 0.49
    sarvam_tts_inr_per_1k_chars: float = 2.0  # Bulbul v4 Flash
    # Soft LLM ₹/1M tokens when cascade_usage has no token counters
    # Defaults match sarvam-105b-conversations introductory pricing
    sarvam_llm_input_inr_per_mtok: float = 10.0
    sarvam_llm_output_inr_per_mtok: float = 25.0
    sarvam_llm_cached_input_inr_per_mtok: float = 0.25
    deepseek_llm_input_inr_per_mtok: float = 14.0  # soft INR proxy
    deepseek_llm_output_inr_per_mtok: float = 55.0
    # Soft Vobiz telephony estimate when hangup Cost is missing (0 = omit)
    voice_vobiz_inr_per_minute: float = 0.40
    voice_vobiz_currency: str = "INR"

    # --- Vobiz (secrets from .env) ---
    vobiz_auth_id: str = ""
    vobiz_auth_token: str = ""
    vobiz_phone_number: str = ""
    # Outbound Live SIP trunk (Vobiz Outbound Trunk → SIP domain + credential)
    # Example provider URL: sips:<trunk-id>.sip.vobiz.ai:5061
    vobiz_sip_provider_url: str = ""
    vobiz_sip_username: str = ""
    vobiz_sip_password: str = ""
    # Public HTTPS origin for Vobiz Answer/Stream (ngrok or prod host).
    # Used to build wss://…/ws/voice/cascade in Answer XML. If empty, derived
    # from the Answer request Host / X-Forwarded-* headers.
    public_base_url: str = ""
    # Cascade media plane (D3): echo inbound L16 frames back via playAudio (debug).
    voice_cascade_echo: bool = False
    # Inbound Stream contentType (Vobiz → us). Outbound playAudio is independent.
    voice_cascade_content_type: str = "audio/x-l16;rate=8000"
    # Phase 2 cascade models (OpenAI only — no new providers).
    openai_cascade_asr_model: str = "gpt-4o-mini-transcribe"
    openai_cascade_tts_model: str = "gpt-4o-mini-tts"
    # OpenAI pcm TTS is 24 kHz; Vobiz playAudio accepts 8000/16000/24000.
    voice_cascade_tts_sample_rate: int = 24000
    # Phone audio: higher threshold + longer end-silence avoids cutting mid-sentence.
    voice_cascade_vad_threshold: float = 280.0
    # End-of-utterance silence. Under ~400ms fragments Hindi/PSTN speech into
    # drop-short stubs (agent appears silent between questions).
    voice_cascade_vad_silence_ms: float = 520.0
    # Voice RAG grounding (hybrid keyword + thresholded embeddings).
    # Keyword score: title match ≈3, content match ≈1 per token (ILIKE).
    voice_kb_keyword_min_score: float = 3.0
    # pgvector cosine distance (<=>); lower is better. Reject above this.
    voice_kb_embed_max_distance: float = 0.45
    voice_kb_retrieve_timeout_ms: float = 1800.0
    voice_kb_embed_timeout_ms: float = 600.0

    # --- Economy A/B Sarvam speech stacks (shared ASR/TTS; different LLMs) ---
    # Flip READY flags only after CascadeSession provider wiring.
    voice_economy_a_ready: bool = False
    voice_economy_b_ready: bool = False
    voice_economy_vobiz_ws_ready: bool = False  # legacy alias → enables Economy B
    # Sarvam (Saaras ASR + Bulbul TTS + Token Factory LLM for Economy A)
    sarvam_api_key: str = ""
    sarvam_ai_api_key: str = ""  # alias used in some .env files
    sarvam_asr_model: str = "saaras:v4"
    sarvam_asr_mode: str = "codemix"
    # Economy phone path: Sarvam realtime streaming STT (server VAD) instead of
    # local energy-VAD + REST /speech-to-text (main silence/latency fix).
    sarvam_asr_realtime: bool = True
    sarvam_realtime_silence_ms: int = 700
    sarvam_realtime_min_speech_ms: int = 200
    sarvam_realtime_vad_threshold: str = "0.35"
    sarvam_tts_model: str = "bulbul:v4-flash"
    sarvam_tts_speaker: str = "simran_enhi_customer"
    sarvam_tts_language: str = "hi-IN"
    sarvam_tts_sample_rate: int = 8000
    sarvam_llm_base_url: str = "https://api.sarvam.ai/v2"
    sarvam_llm_model: str = "sarvam-105b-conversations"
    # Legacy Voxtral / Mistral settings (unused by current A/B pipeline)
    voxtral_asr_base_url: str = ""
    voxtral_asr_api_key: str = ""
    voxtral_asr_model: str = "voxtral-realtime"
    voxtral_tts_base_url: str = ""
    voxtral_tts_api_key: str = ""
    voxtral_tts_model: str = "voxtral-tts"
    voxtral_tts_voice: str = "voice_447"
    voxtral_tts_sample_rate: int = 24000
    mistral_api_key: str = ""
    mistral_base_url: str = "https://api.mistral.ai"
    mistral_model: str = "mistral-small-4"
    # Economy B LLM
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-flash"
    economy_ws_tts_base_url: str = ""
    economy_ws_tts_api_key: str = ""
    economy_ws_tts_model: str = ""
    economy_ws_tts_sample_rate: int = 24000

    # --- agent defaults ---
    default_tenant_id: str = "t_local"
    # Full prompt: app/agents/receptionist_prompt.py (override via AI_INSTRUCTIONS).
    ai_instructions: str = RECEPTIONIST_INSTRUCTIONS
    ai_greeting: str = RECEPTIONIST_GREETING
    transfer_target: str = ""

    # --- CRM ---
    crm_base_url: str = ""
    crm_service_token: str = ""
    crm_lookup_enabled: bool = False
    # Contact record file attachments (local disk). Relative paths resolve from backend/.
    attachments_dir: str = "var/attachments"
    attachments_max_bytes: int = 10 * 1024 * 1024

    # --- Google Calendar / Contacts OAuth ---
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/v1/integrations/google/callback"
    # Where to send the browser after OAuth callback (console integrations page).
    google_oauth_success_redirect: str = "http://localhost:3000/app/integrations?google=connected"

    # --- Meta WhatsApp Cloud API (secrets from .env) ---
    whatsapp_access_token: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_business_account_id: str = ""
    whatsapp_graph_version: str = "v25.0"
    whatsapp_verify_token: str = ""
    whatsapp_app_secret: str = ""
    whatsapp_auto_reply: bool = False
    # Dev/test only. Production always requires WHATSAPP_APP_SECRET + valid signature.
    whatsapp_skip_signature_validation: bool = False

    # --- M2 auth (secrets from .env; never commit production values) ---
    jwt_secret: str = ""
    jwt_algorithm: str = "HS256"
    jwt_access_token_minutes: int = 15
    jwt_refresh_token_days: int = 14
    api_key_pepper: str = ""

    # --- M2.6 security hardening ---
    # Min 32 chars. Used to derive Fernet key for WhatsApp tokens at rest.
    credentials_encryption_key: str = ""
    # Comma-separated browser origins. Empty → localhost defaults in development.
    cors_allow_origins: str = ""
    rate_limit_auth_per_minute: int = 30
    rate_limit_whatsapp_per_minute: int = 60
    rate_limit_webchat_per_minute: int = 120


_settings_env_mtime: float | None = None


@lru_cache
def _cached_settings() -> Settings:
    return Settings()


def get_settings() -> Settings:
    """
    Load settings from backend/.env (+ process env).

    In development, re-read when ``.env`` changes so VOBIZ_SIP_* edits apply
    without a full uvicorn restart (WatchFiles only watches ``.py``).
    """
    global _settings_env_mtime
    try:
        mtime = _ENV_FILE.stat().st_mtime if _ENV_FILE.is_file() else None
    except OSError:
        mtime = None
    if mtime is not None and mtime != _settings_env_mtime:
        _cached_settings.cache_clear()
        _settings_env_mtime = mtime
    return _cached_settings()


def clear_settings_cache() -> None:
    """Force re-read of .env on next get_settings()."""
    global _settings_env_mtime
    _settings_env_mtime = None
    _cached_settings.cache_clear()


def cors_origins_list(settings: Settings | None = None) -> list[str]:
    cfg = settings or get_settings()
    raw = (cfg.cors_allow_origins or "").strip()
    if raw:
        return [o.strip() for o in raw.split(",") if o.strip()]
    # Safe local defaults for console
    return [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]
