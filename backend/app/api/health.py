from fastapi import APIRouter
from fastapi.responses import RedirectResponse
from sqlalchemy import func, select

from app.config import get_settings
from app.db.models import WhatsAppAccount
from app.db.session import AsyncSessionLocal

router = APIRouter(tags=["health"])


@router.get("/")
async def root():
    """Avoid bare ngrok/browser 404 — point humans to docs/health."""
    settings = get_settings()
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": settings.app_version,
        "docs": "/docs",
        "health": "/health",
        "webhooks": {
            "openai_realtime": "/webhooks/openai/realtime",
            "vobiz_trunk": "/webhooks/vobiz",
            "whatsapp": "/webhooks/whatsapp",
        },
    }


@router.get("/favicon.ico", include_in_schema=False)
async def favicon():
    return RedirectResponse(url="/docs")


@router.get("/health")
async def health():
    settings = get_settings()
    account_count = 0
    accounts_with_verify = 0
    accounts_with_secret = 0
    try:
        async with AsyncSessionLocal() as session:
            account_count = int(
                (await session.scalar(select(func.count()).select_from(WhatsAppAccount)))
                or 0
            )
            accounts_with_verify = int(
                (
                    await session.scalar(
                        select(func.count())
                        .select_from(WhatsAppAccount)
                        .where(WhatsAppAccount.verify_token.is_not(None))
                    )
                )
                or 0
            )
            accounts_with_secret = int(
                (
                    await session.scalar(
                        select(func.count())
                        .select_from(WhatsAppAccount)
                        .where(WhatsAppAccount.app_secret.is_not(None))
                    )
                )
                or 0
            )
    except Exception:
        account_count = -1

    verify_ok = bool((settings.whatsapp_verify_token or "").strip()) or accounts_with_verify > 0
    secret_ok = bool((settings.whatsapp_app_secret or "").strip()) or accounts_with_secret > 0
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": settings.app_version,
        "env": settings.app_env,
        "whatsapp": {
            "webhook_path": "/webhooks/whatsapp",
            "openai_configured": bool((settings.openai_api_key or "").strip()),
            "verify_token_configured": verify_ok,
            "app_secret_configured": secret_ok,
            "auto_reply_env": bool(settings.whatsapp_auto_reply),
            "linked_accounts": account_count,
            "accounts_with_verify_token": accounts_with_verify,
            "accounts_with_app_secret": accounts_with_secret,
        },
    }
