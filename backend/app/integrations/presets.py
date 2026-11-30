"""Integration presets — tenant configuration only (no IID business-logic forks).

IID (and any Biz CRM customer) is configured by creating an Integration Engine
connection + action bindings per tenant. Paths follow docs/09-CRM-INTEGRATION.md.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.db.models.integration import IntegrationAction, IntegrationConnection
from app.integrations.engine import (
    ACTION_CRM_LEAD_SYNC,
    ACTION_VOICE_CALL_COMPLETED,
    ACTION_VOICE_CUSTOMER_LOOKUP,
    ACTION_WHATSAPP_MESSAGE,
)
from app.security.credentials import seal_secret

PRESET_BIZ_CRM = "biz_crm"
PROVIDER_BIZ_CRM = "biz_crm"

PRESETS: dict[str, dict[str, Any]] = {
    PRESET_BIZ_CRM: {
        "key": PRESET_BIZ_CRM,
        "label": "Biz CRM / IID",
        "description": (
            "Biz CRM (customer #1, e.g. IID) via Integration Engine: "
            "call-completed + customer-by-phone lookup."
        ),
        "provider": PROVIDER_BIZ_CRM,
        "default_name": "Biz CRM",
        "auth_type": "bearer",
        "actions": [
            {
                "action_key": ACTION_VOICE_CALL_COMPLETED,
                "http_method": "POST",
                "path": "/api/internal/voice/call-completed",
            },
            {
                "action_key": ACTION_VOICE_CUSTOMER_LOOKUP,
                "http_method": "GET",
                "path": "/api/internal/voice/customer-by-phone",
            },
            {
                "action_key": ACTION_WHATSAPP_MESSAGE,
                "http_method": "POST",
                "path": "/api/internal/whatsapp/message",
            },
            {
                "action_key": ACTION_CRM_LEAD_SYNC,
                "http_method": "POST",
                "path": "/api/internal/leads/sync",
            },
        ],
    }
}


def list_presets() -> list[dict[str, Any]]:
    return [dict(p) for p in PRESETS.values()]


async def apply_biz_crm_preset(
    session: AsyncSession,
    settings: Settings,
    *,
    tenant_id: str,
    base_url: str,
    auth_secret: str | None = None,
    name: str | None = None,
) -> tuple[IntegrationConnection, list[IntegrationAction], bool]:
    """Create or update the tenant's provider=biz_crm connection and ensure actions.

    ``base_url`` must already be validated by the caller. Returns
    ``(connection, actions, created)``.
    """
    preset = PRESETS[PRESET_BIZ_CRM]
    conn = await session.scalar(
        select(IntegrationConnection)
        .where(
            IntegrationConnection.tenant_id == tenant_id,
            IntegrationConnection.provider == PROVIDER_BIZ_CRM,
        )
        .order_by(IntegrationConnection.created_at.asc())
        .limit(1)
    )
    created = conn is None
    sealed = seal_secret(auth_secret, settings)
    if conn is None:
        conn = IntegrationConnection(
            tenant_id=tenant_id,
            provider=PROVIDER_BIZ_CRM,
            name=(name or preset["default_name"]).strip(),
            status="active",
            base_url=base_url,
            auth_type="bearer" if sealed else "none",
            auth_secret=sealed,
            config_json={"preset": PRESET_BIZ_CRM},
        )
        session.add(conn)
        await session.flush()
    else:
        conn.base_url = base_url
        conn.status = "active"
        if name:
            conn.name = name.strip()
        if sealed:
            conn.auth_secret = sealed
            conn.auth_type = "bearer"
        conn.config_json = {**(conn.config_json or {}), "preset": PRESET_BIZ_CRM}
        await session.flush()

    existing = {
        a.action_key: a
        for a in (
            await session.scalars(
                select(IntegrationAction).where(
                    IntegrationAction.connection_id == conn.id
                )
            )
        ).all()
    }
    actions: list[IntegrationAction] = []
    for spec in preset["actions"]:
        row = existing.get(spec["action_key"])
        if row is None:
            row = IntegrationAction(
                connection_id=conn.id,
                tenant_id=tenant_id,
                action_key=spec["action_key"],
                enabled=True,
                http_method=spec["http_method"],
                path=spec["path"],
            )
            session.add(row)
        actions.append(row)
    await session.flush()
    return conn, actions, created
