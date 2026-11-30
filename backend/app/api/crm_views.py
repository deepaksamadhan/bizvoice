"""Saved CRM views + contact form definitions."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import AuthContext, get_auth_context
from app.auth.rbac import require_permission
from app.db.models.crm_view import CrmFormDef, CrmView, TenantCrmSettings
from app.deps import get_db

router = APIRouter(prefix="/v1/crm", tags=["crm-views"])


class ViewCreate(BaseModel):
    object_type: str = Field(default="contact", max_length=32)
    name: str = Field(min_length=1, max_length=128)
    view_type: str = Field(default="table", max_length=16)
    filters: dict | None = None
    sort: dict | None = None
    columns: list | None = None
    sharing: str = Field(default="private", max_length=32)


class ViewUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=128)
    view_type: str | None = Field(default=None, max_length=16)
    filters: dict | None = None
    sort: dict | None = None
    columns: list | None = None
    sharing: str | None = Field(default=None, max_length=32)


class FormFieldsBody(BaseModel):
    fields: list[dict] = Field(default_factory=list)


class EnrichmentSettingsBody(BaseModel):
    contact_enrichment_enabled: bool


def _view_item(v: CrmView) -> dict:
    return {
        "id": str(v.id),
        "object_type": v.object_type,
        "name": v.name,
        "view_type": v.view_type,
        "filters": v.filters_json,
        "sort": v.sort_json,
        "columns": v.columns_json,
        "owner_user_id": v.owner_user_id,
        "sharing": v.sharing,
        "created_at": v.created_at.isoformat() if v.created_at else None,
        "updated_at": v.updated_at.isoformat() if v.updated_at else None,
    }


@router.get("/views")
async def list_views(
    object_type: str = "contact",
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "contacts.read")
    rows = (
        await db.scalars(
            select(CrmView)
            .where(
                CrmView.tenant_id == ctx.tenant_id,
                CrmView.object_type == object_type,
            )
            .order_by(CrmView.created_at.asc())
        )
    ).all()
    return {"items": [_view_item(v) for v in rows]}


@router.post("/views")
async def create_view(
    body: ViewCreate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "contacts.write")
    row = CrmView(
        id=uuid4(),
        tenant_id=ctx.tenant_id,
        object_type=body.object_type,
        name=body.name.strip(),
        view_type=body.view_type,
        filters_json=body.filters,
        sort_json=body.sort,
        columns_json=body.columns,
        owner_user_id=str(ctx.user_id) if getattr(ctx, "user_id", None) else None,
        sharing=body.sharing,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return _view_item(row)


@router.patch("/views/{view_id}")
async def update_view(
    view_id: UUID,
    body: ViewUpdate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "contacts.write")
    row = await db.get(CrmView, view_id)
    if row is None or row.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="View not found")
    if body.name is not None:
        row.name = body.name.strip()
    if body.view_type is not None:
        row.view_type = body.view_type
    if body.filters is not None:
        row.filters_json = body.filters
    if body.sort is not None:
        row.sort_json = body.sort
    if body.columns is not None:
        row.columns_json = body.columns
    if body.sharing is not None:
        row.sharing = body.sharing
    row.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(row)
    return _view_item(row)


@router.delete("/views/{view_id}")
async def delete_view(
    view_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "contacts.write")
    row = await db.get(CrmView, view_id)
    if row is None or row.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="View not found")
    await db.delete(row)
    await db.commit()
    return {"ok": True}


@router.get("/forms/contact")
async def get_contact_form(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "contacts.read")
    row = (
        await db.scalars(
            select(CrmFormDef).where(
                CrmFormDef.tenant_id == ctx.tenant_id,
                CrmFormDef.object_type == "contact",
            )
        )
    ).first()
    return {"fields": (row.fields_json if row else None) or []}


@router.put("/forms/contact")
async def save_contact_form(
    body: FormFieldsBody,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "contacts.write")
    row = (
        await db.scalars(
            select(CrmFormDef).where(
                CrmFormDef.tenant_id == ctx.tenant_id,
                CrmFormDef.object_type == "contact",
            )
        )
    ).first()
    if row is None:
        row = CrmFormDef(
            id=uuid4(),
            tenant_id=ctx.tenant_id,
            object_type="contact",
            fields_json=body.fields,
        )
        db.add(row)
    else:
        row.fields_json = body.fields
        row.updated_at = datetime.now(timezone.utc)
    await db.commit()
    return {"fields": body.fields}


@router.get("/settings")
async def get_crm_settings(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "contacts.read")
    row = await db.get(TenantCrmSettings, ctx.tenant_id)
    return {
        "contact_enrichment_enabled": bool(
            row.contact_enrichment_enabled if row else False
        ),
        "settings": row.settings_json if row else None,
    }


@router.put("/settings")
async def put_crm_settings(
    body: EnrichmentSettingsBody,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "contacts.write")
    row = await db.get(TenantCrmSettings, ctx.tenant_id)
    if row is None:
        row = TenantCrmSettings(
            tenant_id=ctx.tenant_id,
            contact_enrichment_enabled=body.contact_enrichment_enabled,
        )
        db.add(row)
    else:
        row.contact_enrichment_enabled = body.contact_enrichment_enabled
        row.updated_at = datetime.now(timezone.utc)
    await db.commit()
    return {"contact_enrichment_enabled": body.contact_enrichment_enabled}
