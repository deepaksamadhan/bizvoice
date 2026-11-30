"""Resolve tenant-scoped WhatsApp Cloud API credentials (M2.5)."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.db.models import WhatsAppAccount
from app.integrations.whatsapp_client import WhatsAppConfigError
from app.security.credentials import CredentialsConfigError, unseal_secret


@dataclass(frozen=True)
class TenantWhatsAppCredentials:
    account_id: UUID
    phone_number_id: str
    access_token: str
    source: str  # "account" | "account+env_token"


async def resolve_tenant_whatsapp_credentials(
    db: AsyncSession,
    *,
    tenant_id: str,
    settings: Settings,
) -> TenantWhatsAppCredentials:
    """
    Bind send to the tenant's active WhatsApp account.

    - ``phone_number_id`` always comes from the account row (tenant-bound).
    - ``access_token`` must come from the account row for non-default tenants.
    - Global ``WHATSAPP_ACCESS_TOKEN`` may fill a null account token **only** for
      ``settings.default_tenant_id`` (legacy single-tenant seed).
    """
    account = await db.scalar(
        select(WhatsAppAccount)
        .where(
            WhatsAppAccount.tenant_id == tenant_id,
            WhatsAppAccount.is_active.is_(True),
        )
        .order_by(WhatsAppAccount.created_at.asc())
        .limit(1)
    )
    if account is None:
        raise WhatsAppConfigError(
            f"No active WhatsApp account for tenant {tenant_id!r}"
        )

    phone_number_id = (account.phone_number_id or "").strip()
    if not phone_number_id:
        raise WhatsAppConfigError(
            f"WhatsApp account {account.id} has empty phone_number_id"
        )

    try:
        token = (unseal_secret(account.access_token, settings) or "").strip()
    except CredentialsConfigError as exc:
        raise WhatsAppConfigError(str(exc)) from exc
    source = "account"
    if not token:
        default_tid = (settings.default_tenant_id or "").strip()
        env_token = (settings.whatsapp_access_token or "").strip()
        if env_token and default_tid and tenant_id == default_tid:
            token = env_token
            source = "account+env_token"
        else:
            raise WhatsAppConfigError(
                f"WhatsApp account for tenant {tenant_id!r} has no access_token. "
                "Store a System User token on the tenant WhatsApp account "
                "(env WHATSAPP_ACCESS_TOKEN fallback is only allowed for DEFAULT_TENANT_ID)."
            )

    return TenantWhatsAppCredentials(
        account_id=account.id,
        phone_number_id=phone_number_id,
        access_token=token,
        source=source,
    )
