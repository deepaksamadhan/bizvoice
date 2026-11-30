"""Platform super-admin APIs (M3.3). JWT + is_platform_admin only."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import undefer

from app.auth.deps import AuthenticatedUser, get_platform_admin
from app.db.models import Tenant, User
from app.deps import get_db

router = APIRouter(prefix="/v1/admin", tags=["admin"])

_TENANT_STATUSES = frozenset({"active", "suspended"})


class TenantAdminUpdate(BaseModel):
    status: str | None = None
    voice_enabled: bool | None = None
    whatsapp_enabled: bool | None = None
    name: str | None = Field(default=None, min_length=1, max_length=255)


class PlatformAdminSet(BaseModel):
    is_platform_admin: bool


def _tenant_public(t: Tenant) -> dict:
    return {
        "id": t.id,
        "name": t.name,
        "status": t.status,
        "voice_enabled": t.voice_enabled,
        "whatsapp_enabled": t.whatsapp_enabled,
        "organization_id": t.organization_id,
        "created_at": t.created_at.isoformat() if t.created_at else None,
    }


@router.get("/tenants")
async def admin_list_tenants(
    _: AuthenticatedUser = Depends(get_platform_admin),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.scalars(
            select(Tenant)
            .options(undefer(Tenant.organization_id))
            .order_by(Tenant.created_at.desc())
        )
    ).all()
    return {"items": [_tenant_public(t) for t in rows]}


@router.patch("/tenants/{tenant_id}")
async def admin_update_tenant(
    tenant_id: str,
    payload: TenantAdminUpdate,
    _: AuthenticatedUser = Depends(get_platform_admin),
    db: AsyncSession = Depends(get_db),
):
    tenant = await db.scalar(
        select(Tenant)
        .where(Tenant.id == tenant_id)
        .options(undefer(Tenant.organization_id))
    )
    if tenant is None:
        raise HTTPException(status_code=404, detail="Tenant not found")

    if payload.status is not None:
        if payload.status not in _TENANT_STATUSES:
            raise HTTPException(
                status_code=422,
                detail=f"status must be one of {sorted(_TENANT_STATUSES)}",
            )
        tenant.status = payload.status
    if payload.voice_enabled is not None:
        tenant.voice_enabled = payload.voice_enabled
    if payload.whatsapp_enabled is not None:
        tenant.whatsapp_enabled = payload.whatsapp_enabled
    if payload.name is not None:
        tenant.name = payload.name.strip()

    await db.commit()
    await db.refresh(tenant)
    return {"ok": True, **_tenant_public(tenant)}


@router.post("/users/{user_id}/platform-admin")
async def admin_set_platform_admin(
    user_id: UUID,
    payload: PlatformAdminSet,
    actor: AuthenticatedUser = Depends(get_platform_admin),
    db: AsyncSession = Depends(get_db),
):
    target = await db.get(User, user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="User not found")

    # Prevent lockout: last platform admin cannot revoke themselves.
    if (
        target.id == actor.id
        and target.is_platform_admin
        and not payload.is_platform_admin
    ):
        others = await db.scalar(
            select(User.id).where(
                User.is_platform_admin.is_(True),
                User.status == "active",
                User.id != actor.id,
            )
        )
        if others is None:
            raise HTTPException(
                status_code=400,
                detail="Cannot revoke the last active platform admin",
            )

    target.is_platform_admin = payload.is_platform_admin
    await db.commit()
    return {
        "ok": True,
        "id": str(target.id),
        "email": target.email,
        "is_platform_admin": target.is_platform_admin,
    }
