"""Seed default organization, tenant, and WhatsApp account from .env.

Idempotent. Does not invent schema — readiness must pass before this runs.
Never links an arbitrary tenant: only ``settings.default_tenant_id``.
"""

from __future__ import annotations

import logging

from sqlalchemy import select, text
from sqlalchemy.orm import undefer

from app.config import Settings, get_settings
from app.db.models import Organization, Tenant, WhatsAppAccount
from app.db.session import AsyncSessionLocal
from app.db.tenant_scope import require_tenant_id
from app.security.credentials import seal_secret

logger = logging.getLogger(__name__)

ORG_LOCAL_ID = "org_local"


async def _sync_voice_agent_prompts(
    session,
    *,
    tenant_id: str,
    instructions: str | None,
    greeting: str | None,
) -> None:
    """Push receptionist defaults onto the tenant's published voice agent."""
    prompt = (instructions or "").strip()
    greet = (greeting or "").strip()
    if not prompt and not greet:
        return
    try:
        from app.agents.studio import resolve_voice_agent

        agent, version, _tools = await resolve_voice_agent(session, tenant_id)
        if agent is None:
            return
        changed = False
        if prompt and (agent.system_prompt or "").strip() != prompt:
            agent.system_prompt = prompt
            changed = True
        if greet and (agent.greeting or "").strip() != greet:
            agent.greeting = greet
            changed = True
        if version is not None:
            if prompt and (version.system_prompt or "").strip() != prompt:
                version.system_prompt = prompt
                changed = True
            if greet and (version.greeting or "").strip() != greet:
                version.greeting = greet
                changed = True
        if changed:
            await session.commit()
            logger.info(
                "Synced voice agent prompts from receptionist_prompt tenant=%s agent=%s",
                tenant_id,
                agent.id,
            )
    except Exception:
        logger.exception(
            "Failed to sync voice agent prompts for tenant=%s", tenant_id
        )


async def seed_defaults(
    settings: Settings | None = None,
    *,
    session_factory=None,
) -> None:
    settings = settings or get_settings()
    tenant_id = require_tenant_id(settings.default_tenant_id or "t_local")
    factory = session_factory or AsyncSessionLocal

    async with factory() as session:
        org = await session.get(Organization, ORG_LOCAL_ID)
        if not org:
            org = Organization(
                id=ORG_LOCAL_ID,
                name="Local Dev Organization",
                status="active",
            )
            session.add(org)
            await session.flush()
            logger.info("Seeded organization id=%s", ORG_LOCAL_ID)

        tenant = await session.scalar(
            select(Tenant)
            .where(Tenant.id == tenant_id)
            .options(undefer(Tenant.organization_id))
        )
        if not tenant:
            # Bootstrap only the configured default tenant — never pick another row.
            tenant = Tenant(
                id=tenant_id,
                name="Local Dev Tenant",
                status="active",
                voice_enabled=True,
                # Existing local seed behaves as Premium (Realtime).
                voice_engine="premium_realtime",
                whatsapp_enabled=True,
                system_prompt=settings.ai_instructions,
                greeting=settings.ai_greeting,
                transfer_target=settings.transfer_target or None,
                crm_webhook_url=settings.crm_base_url or None,
                organization_id=ORG_LOCAL_ID,
            )
            session.add(tenant)
            await session.commit()
            logger.info("Seeded tenant id=%s org=%s", tenant_id, ORG_LOCAL_ID)
        else:
            tenant.system_prompt = settings.ai_instructions or tenant.system_prompt
            tenant.greeting = settings.ai_greeting or tenant.greeting
            # Assign without relying on lazy deferred IO in sync attribute getters.
            await session.execute(
                text(
                    "UPDATE tenants SET organization_id = CAST(:org AS VARCHAR(64)) "
                    "WHERE id = CAST(:tid AS VARCHAR(64)) "
                    "AND (organization_id IS NULL OR organization_id IS DISTINCT FROM CAST(:org AS VARCHAR(64)))"
                ),
                {"org": ORG_LOCAL_ID, "tid": tenant_id},
            )
            await session.commit()
            logger.info("Updated tenant id=%s linked org=%s", tenant_id, ORG_LOCAL_ID)

        # Keep default-tenant voice agent prompts aligned with
        # app/agents/receptionist_prompt.py (via settings.ai_* defaults).
        await _sync_voice_agent_prompts(
            session,
            tenant_id=tenant_id,
            instructions=settings.ai_instructions,
            greeting=settings.ai_greeting,
        )

        # Verify link targets only the configured tenant (no arbitrary fallback).
        linked_org = await session.scalar(
            text(
                "SELECT organization_id FROM tenants "
                "WHERE id = CAST(:tid AS VARCHAR(64))"
            ),
            {"tid": tenant_id},
        )
        if linked_org is None and await session.get(Tenant, tenant_id) is None:
            raise RuntimeError(
                f"Configured default tenant {tenant_id!r} is missing after seed; "
                "refusing to select an arbitrary tenant."
            )
        if linked_org != ORG_LOCAL_ID:
            raise RuntimeError(
                f"Configured default tenant {tenant_id!r} is not linked to "
                f"{ORG_LOCAL_ID!r} after seed (got {linked_org!r})."
            )

        if not settings.whatsapp_phone_number_id:
            return

        existing = await session.scalar(
            select(WhatsAppAccount).where(
                WhatsAppAccount.phone_number_id == settings.whatsapp_phone_number_id,
                WhatsAppAccount.tenant_id == tenant_id,
            )
        )
        if existing:
            if settings.whatsapp_access_token:
                existing.access_token = seal_secret(
                    settings.whatsapp_access_token, settings
                )
            existing.business_account_id = (
                settings.whatsapp_business_account_id or existing.business_account_id
            )
            if settings.whatsapp_verify_token:
                existing.verify_token = seal_secret(
                    settings.whatsapp_verify_token, settings
                )
            if settings.whatsapp_app_secret:
                existing.app_secret = seal_secret(
                    settings.whatsapp_app_secret, settings
                )
            existing.is_active = True
            await session.commit()
            return

        # Global unique phone_number_id — if another tenant owns it, fail clearly.
        other = await session.scalar(
            select(WhatsAppAccount).where(
                WhatsAppAccount.phone_number_id == settings.whatsapp_phone_number_id
            )
        )
        if other and other.tenant_id != tenant_id:
            raise RuntimeError(
                f"WhatsApp phone_number_id={settings.whatsapp_phone_number_id!r} "
                f"already belongs to tenant {other.tenant_id!r}; "
                f"refusing to reassign to {tenant_id!r}."
            )

        account = WhatsAppAccount(
            tenant_id=tenant_id,
            phone_number_id=settings.whatsapp_phone_number_id,
            business_account_id=settings.whatsapp_business_account_id or None,
            display_phone_number=settings.vobiz_phone_number or None,
            access_token=seal_secret(settings.whatsapp_access_token or None, settings),
            verify_token=seal_secret(settings.whatsapp_verify_token or None, settings),
            app_secret=seal_secret(settings.whatsapp_app_secret or None, settings),
            is_active=True,
        )
        session.add(account)
        await session.commit()
        logger.info(
            "Seeded WhatsApp account phone_number_id=%s tenant=%s",
            settings.whatsapp_phone_number_id,
            tenant_id,
        )
