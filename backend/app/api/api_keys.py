"""API key management — JWT owner/admin only (M2.4)."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.api_keys import ApiKeyConfigError, generate_api_key
from app.auth.deps import AuthContext, get_auth_context_for_path_tenant
from app.auth.rbac import require_user_permission
from app.config import Settings, get_settings
from app.db.models import ApiKey
from app.deps import get_db

router = APIRouter(prefix="/v1/tenants", tags=["api-keys"])


class ApiKeyCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    expires_at: datetime | None = None


def _public_item(row: ApiKey) -> dict:
    return {
        "id": str(row.id),
        "name": row.name,
        "key_prefix": row.key_prefix,
        "created_by_user_id": str(row.created_by_user_id)
        if row.created_by_user_id
        else None,
        "expires_at": row.expires_at.isoformat() if row.expires_at else None,
        "revoked_at": row.revoked_at.isoformat() if row.revoked_at else None,
        "last_used_at": row.last_used_at.isoformat() if row.last_used_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


@router.post("/{tenant_id}/api-keys")
async def create_tenant_api_key(
    tenant_id: str,
    payload: ApiKeyCreate,
    ctx: AuthContext = Depends(get_auth_context_for_path_tenant),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    await require_user_permission(ctx, db, "api_keys.write")
    try:
        generated = generate_api_key(env="live", settings=settings)
    except ApiKeyConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    row = ApiKey(
        tenant_id=ctx.tenant_id,
        name=payload.name.strip(),
        key_prefix=generated.key_prefix,
        key_hash=generated.key_hash,
        created_by_user_id=ctx.user_id,
        expires_at=payload.expires_at,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)

    body = _public_item(row)
    body["api_key"] = generated.raw_key  # shown once
    body["ok"] = True
    return body


@router.get("/{tenant_id}/api-keys")
async def list_tenant_api_keys(
    tenant_id: str,
    ctx: AuthContext = Depends(get_auth_context_for_path_tenant),
    db: AsyncSession = Depends(get_db),
):
    await require_user_permission(ctx, db, "api_keys.read")
    rows = (
        await db.scalars(
            select(ApiKey)
            .where(ApiKey.tenant_id == ctx.tenant_id)
            .order_by(ApiKey.created_at.desc())
        )
    ).all()
    return {"items": [_public_item(r) for r in rows]}


@router.post("/{tenant_id}/api-keys/{key_id}/revoke")
async def revoke_tenant_api_key(
    tenant_id: str,
    key_id: UUID,
    ctx: AuthContext = Depends(get_auth_context_for_path_tenant),
    db: AsyncSession = Depends(get_db),
):
    await require_user_permission(ctx, db, "api_keys.write")
    row = await db.get(ApiKey, key_id)
    if row is None or row.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="API key not found")

    if row.revoked_at is None:
        row.revoked_at = datetime.now(timezone.utc)
        await db.commit()
        await db.refresh(row)

    return {"ok": True, **_public_item(row)}
