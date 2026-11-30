"""Integration Engine — resolve connections/actions and dispatch HTTP."""

from __future__ import annotations

import json
import logging
import time
from typing import Any
from uuid import UUID

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.db.models.integration import (
    IntegrationAction,
    IntegrationActionLog,
    IntegrationConnection,
)
from app.db.models.tenant import Tenant
from app.integrations.ssrf import (
    UnsafeIntegrationUrlError,
    join_base_and_path,
    validate_integration_url,
)
from app.security.credentials import unseal_secret

logger = logging.getLogger(__name__)

ACTION_WHATSAPP_MESSAGE = "whatsapp.message"
ACTION_VOICE_CALL_COMPLETED = "voice.call_completed"

ACTION_VOICE_CUSTOMER_LOOKUP = "voice.customer_lookup"
ACTION_CRM_LEAD_SYNC = "crm.lead_sync"

KNOWN_ACTION_KEYS = frozenset(
    {
        ACTION_WHATSAPP_MESSAGE,
        ACTION_VOICE_CALL_COMPLETED,
        ACTION_VOICE_CUSTOMER_LOOKUP,
        ACTION_CRM_LEAD_SYNC,
    }
)


def _allow_private(settings: Settings) -> bool:
    return (settings.app_env or "").strip().lower() in {
        "development",
        "dev",
        "test",
        "local",
    }


def _summarize_payload(payload: dict[str, Any], *, limit: int = 400) -> str:
    try:
        text = json.dumps(payload, default=str)
    except Exception:
        text = str(payload)
    return text[:limit]


async def resolve_action(
    session: AsyncSession,
    *,
    tenant_id: str,
    action_key: str,
) -> tuple[IntegrationConnection, IntegrationAction] | None:
    row = await session.execute(
        select(IntegrationAction, IntegrationConnection)
        .join(
            IntegrationConnection,
            IntegrationConnection.id == IntegrationAction.connection_id,
        )
        .where(
            IntegrationAction.tenant_id == tenant_id,
            IntegrationAction.action_key == action_key,
            IntegrationAction.enabled.is_(True),
            IntegrationConnection.tenant_id == tenant_id,
            IntegrationConnection.status == "active",
        )
        .order_by(IntegrationConnection.created_at.asc())
        .limit(1)
    )
    result = row.first()
    if result is None:
        return None
    action, connection = result
    return connection, action


def _legacy_url_for_action(
    *,
    action_key: str,
    tenant: Tenant | None,
    settings: Settings,
) -> str | None:
    base = (
        (tenant.crm_webhook_url if tenant and tenant.crm_webhook_url else None)
        or settings.crm_base_url
        or ""
    ).rstrip("/")
    if not base:
        return None
    if action_key == ACTION_WHATSAPP_MESSAGE:
        if base.endswith("/whatsapp/message"):
            return base
        return f"{base}/api/internal/whatsapp/message"
    if action_key == ACTION_VOICE_CALL_COMPLETED:
        if "/voice/call-completed" in base or base.endswith("/call-completed"):
            return base
        return f"{base}/api/internal/voice/call-completed"
    if action_key == ACTION_CRM_LEAD_SYNC:
        if "/leads/sync" in base or base.endswith("/lead-sync"):
            return base
        return f"{base}/api/internal/leads/sync"
    return None


async def dispatch_action(
    session: AsyncSession,
    settings: Settings,
    *,
    tenant_id: str,
    action_key: str,
    payload: dict[str, Any],
    timeout: float = 15.0,
) -> dict[str, Any]:
    """
    Run an integration action for a tenant.

    Preference order:
    1) Active connection + enabled action row
    2) Legacy tenant.crm_webhook_url / CRM_BASE_URL fallback
    """
    started = time.perf_counter()
    resolved = await resolve_action(session, tenant_id=tenant_id, action_key=action_key)
    connection: IntegrationConnection | None = None
    action: IntegrationAction | None = None
    url: str | None = None
    headers = {"Content-Type": "application/json"}
    method = "POST"

    if resolved:
        connection, action = resolved
        method = (action.http_method or "POST").upper()
        url = join_base_and_path(connection.base_url, action.path)
        if connection.auth_type == "bearer" and connection.auth_secret:
            try:
                token = unseal_secret(connection.auth_secret, settings)
            except Exception as exc:
                await _log(
                    session,
                    tenant_id=tenant_id,
                    connection_id=connection.id,
                    action_id=action.id,
                    action_key=action_key,
                    status="failed",
                    error=f"auth_secret decrypt failed: {exc}",
                    duration_ms=int((time.perf_counter() - started) * 1000),
                    request_url=url,
                    request_summary=_summarize_payload(payload),
                )
                await session.commit()
                return {"ok": False, "status": "failed", "error": "auth decrypt failed"}
            if token:
                headers["Authorization"] = f"Bearer {token}"
    else:
        tenant = await session.get(Tenant, tenant_id)
        url = _legacy_url_for_action(
            action_key=action_key, tenant=tenant, settings=settings
        )
        if settings.crm_service_token:
            headers["Authorization"] = f"Bearer {settings.crm_service_token}"

    if not url:
        await _log(
            session,
            tenant_id=tenant_id,
            connection_id=None,
            action_id=None,
            action_key=action_key,
            status="skipped",
            error="No integration connection or legacy CRM URL configured",
            duration_ms=int((time.perf_counter() - started) * 1000),
            request_summary=_summarize_payload(payload),
        )
        await session.commit()
        logger.debug("Integration skipped action=%s tenant=%s", action_key, tenant_id)
        return {"ok": True, "status": "skipped"}

    try:
        validate_integration_url(url, allow_private=_allow_private(settings))
    except UnsafeIntegrationUrlError as exc:
        await _log(
            session,
            tenant_id=tenant_id,
            connection_id=connection.id if connection else None,
            action_id=action.id if action else None,
            action_key=action_key,
            status="failed",
            error=str(exc),
            duration_ms=int((time.perf_counter() - started) * 1000),
            request_url=url,
            request_summary=_summarize_payload(payload),
        )
        await session.commit()
        logger.warning("Integration SSRF blocked url=%s err=%s", url, exc)
        return {"ok": False, "status": "failed", "error": str(exc)}

    http_status: int | None = None
    response_summary: str | None = None
    error: str | None = None
    status = "success"
    body: dict[str, Any] | None = None

    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            if method == "GET":
                response = await client.request(
                    method,
                    url,
                    headers=headers,
                    params={
                        k: v
                        for k, v in payload.items()
                        if isinstance(v, (str, int, float, bool))
                    },
                )
            else:
                response = await client.request(
                    method, url, headers=headers, json=payload
                )
        http_status = response.status_code
        response_summary = (response.text or "")[:400]
        if response.status_code >= 400:
            status = "failed"
            error = f"HTTP {response.status_code}"
            logger.warning(
                "Integration failed action=%s status=%s body=%s",
                action_key,
                response.status_code,
                response_summary[:200],
            )
        else:
            try:
                body = response.json() if response.content else {"ok": True}
            except Exception:
                body = {"ok": True, "raw": response_summary}
    except Exception as exc:
        status = "failed"
        error = str(exc)[:500]
        logger.exception("Integration error action=%s tenant=%s", action_key, tenant_id)

    await _log(
        session,
        tenant_id=tenant_id,
        connection_id=connection.id if connection else None,
        action_id=action.id if action else None,
        action_key=action_key,
        status=status,
        http_status=http_status,
        request_url=url,
        request_summary=_summarize_payload(payload),
        response_summary=response_summary,
        error=error,
        duration_ms=int((time.perf_counter() - started) * 1000),
    )
    await session.commit()
    return {
        "ok": status == "success",
        "status": status,
        "http_status": http_status,
        "result": body,
        "error": error,
        "connection_id": str(connection.id) if connection else None,
        "action_id": str(action.id) if action else None,
    }


async def _log(
    session: AsyncSession,
    *,
    tenant_id: str,
    connection_id: UUID | None,
    action_id: UUID | None,
    action_key: str,
    status: str,
    http_status: int | None = None,
    request_url: str | None = None,
    request_summary: str | None = None,
    response_summary: str | None = None,
    error: str | None = None,
    duration_ms: int | None = None,
) -> None:
    session.add(
        IntegrationActionLog(
            tenant_id=tenant_id,
            connection_id=connection_id,
            action_id=action_id,
            action_key=action_key,
            status=status,
            http_status=http_status,
            request_url=request_url,
            request_summary=request_summary,
            response_summary=response_summary,
            error=error,
            duration_ms=duration_ms,
        )
    )
    await session.flush()
