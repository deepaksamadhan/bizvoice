import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.config import cors_origins_list, get_settings
from app.integrations.ssl_util import configure_process_truststore
from app.middleware.security_headers import SecurityHeadersMiddleware

# Must run before any OpenAI WebSocket connects (macOS Python CA gap).
configure_process_truststore()

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    from app.config import clear_settings_cache, get_settings

    # Reload .env after restart (uvicorn --reload does not always clear lru_cache)
    clear_settings_cache()
    settings = get_settings()
    logging.basicConfig(level=logging.INFO)
    cafile = configure_process_truststore()
    logger.info(
        "Starting %s env=%s whatsapp_verify_configured=%s credentials_encryption=%s ssl_ca=%s",
        settings.app_name,
        settings.app_env,
        bool(settings.whatsapp_verify_token),
        bool((settings.credentials_encryption_key or "").strip()),
        cafile,
    )

    # Schema ownership is Alembic-only. Do not create_all / ALTER here.
    # Skip seed if readiness fails (unmigrated DBs are not silently marked ready).
    try:
        from app.db.seed import seed_defaults
        from app.db.session import DatabaseNotReadyError, check_db_ready

        head = await check_db_ready()
        logger.info("Database ready at Alembic head=%s", head)
        await seed_defaults(settings)
        logger.info("Database seed complete")
    except DatabaseNotReadyError as exc:
        # Expected when DATABASE_URL still points at unstamped live `bizvoice`.
        logger.warning(
            "Database not ready — skipping seed (%s). "
            "Point DATABASE_URL at a migrated disposable DB (e.g. bizvoice_m2_dev), "
            "or complete the separately approved live stamp/upgrade ops step.",
            exc,
        )
    except Exception:
        logger.exception(
            "Database seed failed — WhatsApp persistence may not work until fixed"
        )

    # OpenAI SIP requires SRTP; plain RTP answers with silence.
    try:
        from app.integrations.vobiz_trunks import ensure_inbound_srtp

        await ensure_inbound_srtp(settings)
    except Exception:
        logger.exception("Vobiz inbound SRTP check failed")

    yield


def create_app() -> FastAPI:
    settings = get_settings()
    origins = cors_origins_list(settings)

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="BizVoice API — AI phone agents, knowledge tools, CRM hooks, BizChat WhatsApp",
        lifespan=lifespan,
    )

    # Outer → inner: CORS wraps security headers wraps routes
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "Accept",
            "X-BizVoice-Tenant",
            "X-Api-Key",
            "X-Widget-Key",
            "X-Webchat-Session",
            "X-Hub-Signature-256",
            "Origin",
            "webhook-id",
            "webhook-timestamp",
            "webhook-signature",
        ],
    )

    app.include_router(api_router)
    return app


app = create_app()
