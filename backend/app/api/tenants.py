"""Tenant management APIs — JWT + membership (M2.3)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import (
    AuthContext,
    AuthenticatedUser,
    get_auth_context_for_path_tenant,
    get_current_user,
)
from app.auth.rbac import assign_user_system_role, require_permission
from app.config import Settings, get_settings
from app.db.models import Agent, Membership, Tenant, WhatsAppAccount
from app.deps import get_db
from app.organizations.service import tenant_organization_id
from app.security.audit import audit_event
from app.security.credentials import CredentialsConfigError, seal_secret

router = APIRouter(prefix="/v1/tenants", tags=["tenants"])


class TenantCreate(BaseModel):
    id: str = Field(..., min_length=2, max_length=64)
    name: str
    system_prompt: str | None = None
    greeting: str | None = None
    crm_webhook_url: str | None = None
    whatsapp_enabled: bool = True
    voice_enabled: bool = True


class TenantUpdate(BaseModel):
    name: str | None = None
    system_prompt: str | None = None
    greeting: str | None = None
    crm_webhook_url: str | None = None
    whatsapp_enabled: bool | None = None
    voice_enabled: bool | None = None
    whatsapp_auto_reply: bool | None = None
    status: str | None = None


class WhatsAppAccountCreate(BaseModel):
    phone_number_id: str
    business_account_id: str | None = None
    display_phone_number: str | None = None
    access_token: str | None = None
    verify_token: str | None = None
    app_secret: str | None = None
    agent_id: UUID | None = None


class WhatsAppAccountUpdate(BaseModel):
    business_account_id: str | None = None
    display_phone_number: str | None = None
    access_token: str | None = None
    verify_token: str | None = None
    app_secret: str | None = None
    is_active: bool | None = None
    agent_id: UUID | None = None


@router.get("")
async def list_tenants(
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Only active tenants the authenticated user belongs to."""
    rows = (
        await db.execute(
            select(Membership, Tenant)
            .join(Tenant, Tenant.id == Membership.tenant_id)
            .where(
                Membership.user_id == user.id,
                Tenant.status == "active",
            )
            .order_by(Tenant.created_at.desc())
        )
    ).all()
    return {
        "items": [
            {
                "id": t.id,
                "name": t.name,
                "status": t.status,
                "whatsapp_enabled": t.whatsapp_enabled,
                "voice_enabled": t.voice_enabled,
                "crm_webhook_url": t.crm_webhook_url,
                "role": m.role,
            }
            for m, t in rows
        ]
    }


@router.post("")
async def create_tenant(
    payload: TenantCreate,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Create tenant + creator owner membership in one transaction."""
    existing = await db.get(Tenant, payload.id)
    if existing:
        raise HTTPException(status_code=409, detail="Tenant already exists")

    from app.voice.engines import default_voice_engine_for_new_tenant

    settings = get_settings()
    tenant = Tenant(
        id=payload.id,
        name=payload.name,
        system_prompt=payload.system_prompt,
        greeting=payload.greeting,
        crm_webhook_url=payload.crm_webhook_url,
        whatsapp_enabled=payload.whatsapp_enabled,
        voice_enabled=payload.voice_enabled,
        voice_engine=default_voice_engine_for_new_tenant(settings),
        status="active",
    )
    db.add(tenant)
    await db.flush()
    db.add(
        Membership(
            user_id=user.id,
            tenant_id=payload.id,
            role="owner",  # never accept client-supplied role
        )
    )
    await assign_user_system_role(
        db, user_id=user.id, tenant_id=payload.id, role_name="owner"
    )
    await db.commit()
    return {"ok": True, "id": tenant.id, "role": "owner"}


@router.get("/{tenant_id}")
async def get_tenant(
    tenant_id: str,
    ctx: AuthContext = Depends(get_auth_context_for_path_tenant),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "tenants.read")
    tenant = await db.get(Tenant, ctx.tenant_id)
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    settings = get_settings()
    return {
        "id": tenant.id,
        "name": tenant.name,
        "status": tenant.status,
        "system_prompt": tenant.system_prompt,
        "greeting": tenant.greeting,
        "crm_webhook_url": tenant.crm_webhook_url,
        "whatsapp_enabled": tenant.whatsapp_enabled,
        "voice_enabled": tenant.voice_enabled,
        "voice_engine": getattr(tenant, "voice_engine", None) or "premium_realtime",
        "whatsapp_auto_reply": tenant.whatsapp_auto_reply,
        "whatsapp_auto_reply_effective": (
            settings.whatsapp_auto_reply
            if tenant.whatsapp_auto_reply is None
            else bool(tenant.whatsapp_auto_reply)
        ),
        "organization_id": await tenant_organization_id(db, ctx.tenant_id),
        "role": ctx.role,
        "platform": {
            "openai_configured": bool((settings.openai_api_key or "").strip()),
            "whatsapp_verify_token_configured": bool(
                (settings.whatsapp_verify_token or "").strip()
            ),
            "whatsapp_app_secret_configured": bool(
                (settings.whatsapp_app_secret or "").strip()
            ),
            "whatsapp_auto_reply_env": bool(settings.whatsapp_auto_reply),
            "webhook_path": "/webhooks/whatsapp",
        },
    }


@router.patch("/{tenant_id}")
async def update_tenant(
    tenant_id: str,
    payload: TenantUpdate,
    ctx: AuthContext = Depends(get_auth_context_for_path_tenant),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "tenants.write")
    tenant = await db.get(Tenant, ctx.tenant_id)
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    data = payload.model_dump(exclude_unset=True)
    for key, value in data.items():
        setattr(tenant, key, value)
    await db.commit()
    return {"ok": True, "id": tenant.id}


@router.get("/{tenant_id}/whatsapp-accounts")
async def list_whatsapp_accounts(
    tenant_id: str,
    ctx: AuthContext = Depends(get_auth_context_for_path_tenant),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "whatsapp.read")
    rows = (
        await db.scalars(
            select(WhatsAppAccount).where(WhatsAppAccount.tenant_id == ctx.tenant_id)
        )
    ).all()
    return {
        "items": [
            {
                "id": str(a.id),
                "phone_number_id": a.phone_number_id,
                "business_account_id": a.business_account_id,
                "display_phone_number": a.display_phone_number,
                "is_active": a.is_active,
                "has_access_token": bool(a.access_token),
                "has_verify_token": bool(a.verify_token),
                "has_app_secret": bool(a.app_secret),
                "agent_id": str(a.agent_id) if a.agent_id else None,
            }
            for a in rows
        ]
    }


@router.post("/{tenant_id}/whatsapp-accounts")
async def create_whatsapp_account(
    tenant_id: str,
    payload: WhatsAppAccountCreate,
    ctx: AuthContext = Depends(get_auth_context_for_path_tenant),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    await require_permission(ctx, db, "whatsapp.write")

    existing = await db.scalar(
        select(WhatsAppAccount).where(
            WhatsAppAccount.phone_number_id == payload.phone_number_id
        )
    )
    if existing:
        raise HTTPException(status_code=409, detail="phone_number_id already linked")

    if payload.agent_id is not None:
        agent = await db.get(Agent, payload.agent_id)
        if agent is None or agent.tenant_id != ctx.tenant_id:
            raise HTTPException(status_code=400, detail="agent_id not found for tenant")

    try:
        access_token = seal_secret(payload.access_token, settings)
        verify_token = seal_secret(payload.verify_token, settings)
        app_secret = seal_secret(payload.app_secret, settings)
    except CredentialsConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    account = WhatsAppAccount(
        tenant_id=ctx.tenant_id,
        phone_number_id=payload.phone_number_id,
        business_account_id=payload.business_account_id,
        display_phone_number=payload.display_phone_number,
        access_token=access_token,
        verify_token=verify_token,
        app_secret=app_secret,
        agent_id=payload.agent_id,
        is_active=True,
    )
    db.add(account)
    await db.commit()
    await db.refresh(account)
    audit_event(
        "whatsapp_account.create",
        tenant_id=ctx.tenant_id,
        actor=str(ctx.user_id) if ctx.user_id else ctx.principal,
        detail={"account_id": str(account.id), "has_access_token": bool(access_token)},
    )
    return {"ok": True, "id": str(account.id), "phone_number_id": account.phone_number_id}


@router.patch("/{tenant_id}/whatsapp-accounts/{account_id}")
async def update_whatsapp_account(
    tenant_id: str,
    account_id: UUID,
    payload: WhatsAppAccountUpdate,
    ctx: AuthContext = Depends(get_auth_context_for_path_tenant),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """Update credentials / flags for a tenant WhatsApp account (e.g. refresh token)."""
    await require_permission(ctx, db, "whatsapp.write")
    account = await db.get(WhatsAppAccount, account_id)
    if account is None or account.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="WhatsApp account not found")

    data = payload.model_dump(exclude_unset=True)
    if "agent_id" in data and data["agent_id"] is not None:
        agent = await db.get(Agent, data["agent_id"])
        if agent is None or agent.tenant_id != ctx.tenant_id:
            raise HTTPException(status_code=400, detail="agent_id not found for tenant")
    try:
        for secret_key in ("access_token", "verify_token", "app_secret"):
            if secret_key in data and data[secret_key] is not None:
                data[secret_key] = seal_secret(str(data[secret_key]).strip() or None, settings)
    except CredentialsConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    for key, value in data.items():
        setattr(account, key, value)
    await db.commit()
    await db.refresh(account)
    audit_event(
        "whatsapp_account.update",
        tenant_id=ctx.tenant_id,
        actor=str(ctx.user_id) if ctx.user_id else ctx.principal,
        detail={
            "account_id": str(account.id),
            "fields": sorted(data.keys()),
            "has_access_token": bool(account.access_token),
        },
    )
    return {
        "ok": True,
        "id": str(account.id),
        "phone_number_id": account.phone_number_id,
        "has_access_token": bool(account.access_token),
        "has_verify_token": bool(account.verify_token),
        "has_app_secret": bool(account.app_secret),
        "agent_id": str(account.agent_id) if account.agent_id else None,
        "is_active": account.is_active,
    }
