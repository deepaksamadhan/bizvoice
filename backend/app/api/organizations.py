"""Organization admin APIs (M18) — tenant's org via Tenant.organization_id."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import AuthContext, get_auth_context
from app.auth.rbac import require_permission
from app.db.models import Membership, Organization, Tenant
from app.deps import get_db
from app.organizations.service import get_tenant_org
from app.security.audit import audit_event

router = APIRouter(prefix="/v1/organizations", tags=["organizations"])


class OrganizationUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)


def _item(org: Organization, *, tenant_count: int | None = None) -> dict:
    body = {
        "id": org.id,
        "name": org.name,
        "status": org.status,
        "created_at": org.created_at.isoformat() if org.created_at else None,
    }
    if tenant_count is not None:
        body["tenant_count"] = tenant_count
    return body


@router.get("/{org_id}")
async def get_organization(
    org_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "organizations.read")
    org = await get_tenant_org(db, tenant_id=ctx.tenant_id, org_id=org_id)
    count = await db.scalar(
        select(func.count())
        .select_from(Tenant)
        .where(Tenant.organization_id == org.id)
    )
    return _item(org, tenant_count=int(count or 0))


@router.patch("/{org_id}")
async def update_organization(
    org_id: str,
    payload: OrganizationUpdate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "organizations.write")
    org = await get_tenant_org(db, tenant_id=ctx.tenant_id, org_id=org_id)
    data = payload.model_dump(exclude_unset=True)
    if data.get("name"):
        org.name = data["name"].strip()
    await db.commit()
    await db.refresh(org)
    audit_event(
        "organization.update",
        tenant_id=ctx.tenant_id,
        actor=str(ctx.user_id) if ctx.user_id else ctx.principal,
        detail={"org_id": org.id},
    )
    return _item(org)


@router.get("/{org_id}/tenants")
async def list_organization_tenants(
    org_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    """Tenants in the org the caller belongs to (API keys: own tenant only)."""
    await require_permission(ctx, db, "organizations.read")
    org = await get_tenant_org(db, tenant_id=ctx.tenant_id, org_id=org_id)
    stmt = select(Tenant).where(Tenant.organization_id == org.id)
    if ctx.principal == "api_key" or ctx.user_id is None:
        stmt = stmt.where(Tenant.id == ctx.tenant_id)
    else:
        stmt = stmt.join(
            Membership,
            (Membership.tenant_id == Tenant.id) & (Membership.user_id == ctx.user_id),
        )
    rows = (await db.scalars(stmt.order_by(Tenant.created_at.asc()))).all()
    return {
        "organization_id": org.id,
        "items": [
            {
                "id": t.id,
                "name": t.name,
                "status": t.status,
                "whatsapp_enabled": t.whatsapp_enabled,
                "voice_enabled": t.voice_enabled,
                "current": t.id == ctx.tenant_id,
            }
            for t in rows
        ],
    }
