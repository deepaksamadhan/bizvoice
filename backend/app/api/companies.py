"""Companies CRM APIs (M9)."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import AuthContext, get_auth_context
from app.auth.rbac import require_permission
from app.db.models.company import Company
from app.deps import get_db

router = APIRouter(prefix="/v1/companies", tags=["companies"])


class CompanyCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    domain: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=32)
    metadata: dict | None = None


class CompanyUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=255)
    domain: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=32)
    metadata: dict | None = None


def _item(c: Company) -> dict:
    return {
        "id": str(c.id),
        "name": c.name,
        "domain": c.domain,
        "phone": c.phone,
        "metadata": c.metadata_json,
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "updated_at": c.updated_at.isoformat() if c.updated_at else None,
    }


@router.get("")
async def list_companies(
    ctx: AuthContext = Depends(get_auth_context),
    q: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "companies.read")
    stmt = select(Company).where(Company.tenant_id == ctx.tenant_id)
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(Company.name.ilike(like), Company.domain.ilike(like))
        )
    rows = (
        await db.scalars(stmt.order_by(Company.name.asc()).limit(limit))
    ).all()
    return {"items": [_item(c) for c in rows]}


@router.post("")
async def create_company(
    payload: CompanyCreate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "companies.write")
    row = Company(
        tenant_id=ctx.tenant_id,
        name=payload.name.strip(),
        domain=(payload.domain or "").strip() or None,
        phone=payload.phone,
        metadata_json=payload.metadata,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return _item(row)


@router.get("/{company_id}")
async def get_company(
    company_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "companies.read")
    row = await db.get(Company, company_id)
    if row is None or row.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Company not found")
    return _item(row)


@router.patch("/{company_id}")
async def update_company(
    company_id: UUID,
    payload: CompanyUpdate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "companies.write")
    row = await db.get(Company, company_id)
    if row is None or row.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Company not found")
    data = payload.model_dump(exclude_unset=True)
    if "metadata" in data:
        row.metadata_json = data.pop("metadata")
    if "name" in data and data["name"]:
        data["name"] = str(data["name"]).strip()
    for key, value in data.items():
        setattr(row, key, value)
    row.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(row)
    return _item(row)


@router.delete("/{company_id}")
async def delete_company(
    company_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "companies.write")
    row = await db.get(Company, company_id)
    if row is None or row.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Company not found")
    await db.delete(row)
    await db.commit()
    return {"ok": True}
