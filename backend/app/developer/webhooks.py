"""Signed outbound webhook dispatch."""

from __future__ import annotations

import hashlib
import hmac
import json
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

import httpx
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.db.models.webhook import WebhookDelivery, WebhookEndpoint
from app.integrations.ssrf import UnsafeIntegrationUrlError, validate_integration_url
from app.security.credentials import seal_secret, unseal_secret

KNOWN_EVENT_TYPES = frozenset(
    {
        "ticket.created",
        "conversation.handover",
        "campaign.completed",
        "lead.created",
        "voice.call_completed",
        "ping",
    }
)

MARKETPLACE_CATALOG = (
    {
        "id": "agent.receptionist",
        "kind": "agent",
        "name": "Receptionist agent template",
        "description": "Greeting + transfer-ready voice agent starter",
    },
    {
        "id": "tool.crm_lookup",
        "kind": "tool",
        "name": "CRM phone lookup",
        "description": "Lookup customer by phone via Integration Engine",
    },
    {
        "id": "template.whatsapp_hello",
        "kind": "template",
        "name": "WhatsApp hello campaign",
        "description": "Starter campaign copy for WA outreach",
    },
)


def sign_payload(secret: str, body: bytes) -> str:
    return hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()


async def create_endpoint(
    session: AsyncSession,
    *,
    settings: Settings,
    tenant_id: str,
    url: str,
    event_types: list[str],
    secret_plain: str | None = None,
    description: str | None = None,
) -> WebhookEndpoint:
    try:
        validate_integration_url(
            url,
            allow_private=(settings.app_env or "").lower()
            in {"development", "dev", "test", "local"},
        )
    except UnsafeIntegrationUrlError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    types = [t.strip() for t in event_types if t and t.strip()]
    if not types:
        raise HTTPException(status_code=400, detail="event_types required")
    unknown = [t for t in types if t not in KNOWN_EVENT_TYPES]
    if unknown:
        raise HTTPException(
            status_code=400, detail=f"Unknown event types: {unknown}"
        )
    sealed = seal_secret(secret_plain, settings) if secret_plain else None
    row = WebhookEndpoint(
        tenant_id=tenant_id,
        url=url.strip(),
        secret=sealed,
        event_types=types,
        status="active",
        description=description,
    )
    session.add(row)
    await session.flush()
    return row


async def dispatch_event(
    session: AsyncSession,
    *,
    settings: Settings,
    tenant_id: str,
    event_type: str,
    payload: dict[str, Any],
    dry_run: bool = False,
) -> list[WebhookDelivery]:
    if event_type not in KNOWN_EVENT_TYPES:
        return []
    endpoints = (
        await session.scalars(
            select(WebhookEndpoint).where(
                WebhookEndpoint.tenant_id == tenant_id,
                WebhookEndpoint.status == "active",
            )
        )
    ).all()
    deliveries: list[WebhookDelivery] = []
    body_obj = {
        "event_type": event_type,
        "tenant_id": tenant_id,
        "payload": payload,
        "sent_at": datetime.now(timezone.utc).isoformat(),
    }
    raw = json.dumps(body_obj, default=str, separators=(",", ":")).encode("utf-8")

    for ep in endpoints:
        types = ep.event_types or []
        if event_type not in types and "*" not in types:
            continue
        delivery = WebhookDelivery(
            tenant_id=tenant_id,
            endpoint_id=ep.id,
            event_type=event_type,
            payload=body_obj,
            status="pending",
            attempts=0,
        )
        session.add(delivery)
        await session.flush()

        headers = {
            "Content-Type": "application/json",
            "X-BizVoice-Event": event_type,
            "X-BizVoice-Delivery": str(delivery.id),
        }
        if ep.secret:
            try:
                secret = unseal_secret(ep.secret, settings)
            except Exception:
                secret = None
            if secret:
                headers["X-BizVoice-Signature"] = sign_payload(secret, raw)

        delivery.attempts = 1
        if dry_run:
            delivery.status = "delivered"
            delivery.response_status = 200
            delivery.error = None
            deliveries.append(delivery)
            continue

        try:
            validate_integration_url(
                ep.url,
                allow_private=(settings.app_env or "").lower()
                in {"development", "dev", "test", "local"},
            )
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(ep.url, content=raw, headers=headers)
            delivery.response_status = resp.status_code
            if 200 <= resp.status_code < 300:
                delivery.status = "delivered"
            else:
                delivery.status = "failed"
                delivery.error = (resp.text or "")[:1000]
        except Exception as exc:  # noqa: BLE001
            delivery.status = "failed"
            delivery.error = str(exc)[:1000]
        deliveries.append(delivery)

    await session.flush()
    return deliveries


async def test_ping(
    session: AsyncSession,
    *,
    settings: Settings,
    endpoint: WebhookEndpoint,
    dry_run: bool = True,
) -> WebhookDelivery:
    """Deliver a ping to one endpoint regardless of its event_types filter."""
    body_obj = {
        "event_type": "ping",
        "tenant_id": endpoint.tenant_id,
        "payload": {"endpoint_id": str(endpoint.id)},
        "sent_at": datetime.now(timezone.utc).isoformat(),
    }
    raw = json.dumps(body_obj, default=str, separators=(",", ":")).encode("utf-8")
    delivery = WebhookDelivery(
        tenant_id=endpoint.tenant_id,
        endpoint_id=endpoint.id,
        event_type="ping",
        payload=body_obj,
        status="pending",
        attempts=1,
    )
    session.add(delivery)
    await session.flush()
    if dry_run:
        delivery.status = "delivered"
        delivery.response_status = 200
        await session.flush()
        return delivery

    headers = {
        "Content-Type": "application/json",
        "X-BizVoice-Event": "ping",
        "X-BizVoice-Delivery": str(delivery.id),
    }
    if endpoint.secret:
        try:
            secret = unseal_secret(endpoint.secret, settings)
        except Exception:
            secret = None
        if secret:
            headers["X-BizVoice-Signature"] = sign_payload(secret, raw)
    try:
        validate_integration_url(
            endpoint.url,
            allow_private=(settings.app_env or "").lower()
            in {"development", "dev", "test", "local"},
        )
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(endpoint.url, content=raw, headers=headers)
        delivery.response_status = resp.status_code
        delivery.status = (
            "delivered" if 200 <= resp.status_code < 300 else "failed"
        )
        if delivery.status == "failed":
            delivery.error = (resp.text or "")[:1000]
    except Exception as exc:  # noqa: BLE001
        delivery.status = "failed"
        delivery.error = str(exc)[:1000]
    await session.flush()
    return delivery
