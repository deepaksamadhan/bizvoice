"""Business profile APIs."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import AuthContext, get_auth_context
from app.auth.rbac import require_permission
from app.db.models.business_profile import BusinessProfile
from app.deps import get_db

router = APIRouter(prefix="/v1/business", tags=["business"])


class BusinessUpdate(BaseModel):
    legal_name: str | None = Field(default=None, max_length=255)
    display_name: str | None = Field(default=None, max_length=255)
    timezone: str | None = Field(default=None, max_length=64)
    address: str | None = None
    hours_json: dict | None = None
    website: str | None = Field(default=None, max_length=512)
    support_email: str | None = Field(default=None, max_length=320)
    support_phone: str | None = Field(default=None, max_length=32)


def _item(p: BusinessProfile | None, tenant_id: str) -> dict:
    if p is None:
        return {
            "tenant_id": tenant_id,
            "legal_name": None,
            "display_name": None,
            "timezone": None,
            "address": None,
            "hours_json": None,
            "website": None,
            "support_email": None,
            "support_phone": None,
            "updated_at": None,
        }
    return {
        "tenant_id": p.tenant_id,
        "legal_name": p.legal_name,
        "display_name": p.display_name,
        "timezone": p.timezone,
        "address": p.address,
        "hours_json": p.hours_json,
        "website": p.website,
        "support_email": p.support_email,
        "support_phone": p.support_phone,
        "updated_at": p.updated_at.isoformat() if p.updated_at else None,
    }


@router.get("/profile")
async def get_profile(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "business.read")
    row = await db.get(BusinessProfile, ctx.tenant_id)
    return _item(row, ctx.tenant_id)


@router.put("/profile")
async def upsert_profile(
    payload: BusinessUpdate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "business.write")
    row = await db.get(BusinessProfile, ctx.tenant_id)
    data = payload.model_dump(exclude_unset=True)
    if row is None:
        row = BusinessProfile(tenant_id=ctx.tenant_id, **data)
        db.add(row)
    else:
        for key, value in data.items():
            setattr(row, key, value)
    await db.commit()
    await db.refresh(row)
    return _item(row, ctx.tenant_id)
