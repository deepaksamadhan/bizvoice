"""Authenticated website chat widget admin APIs (M12)."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import AuthContext, get_auth_context
from app.auth.rbac import require_permission
from app.config import Settings, get_settings
from app.db.models.website_chat import WebsiteChatWidget
from app.deps import get_db
from app.webchat.keys import WebchatKeyConfigError
from app.webchat.service import mint_widget_key

router = APIRouter(prefix="/v1/webchat/widgets", tags=["webchat"])


class WidgetCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    greeting: str | None = None
    allowed_origins: list[str] | None = None
    enabled: bool = True


class WidgetUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=128)
    greeting: str | None = None
    allowed_origins: list[str] | None = None
    enabled: bool | None = None


def _item(w: WebsiteChatWidget, *, raw_key: str | None = None) -> dict:
    body = {
        "id": str(w.id),
        "name": w.name,
        "enabled": w.enabled,
        "key_prefix": w.key_prefix,
        "allowed_origins": w.allowed_origins,
        "greeting": w.greeting,
        "created_at": w.created_at.isoformat() if w.created_at else None,
        "updated_at": w.updated_at.isoformat() if w.updated_at else None,
    }
    if raw_key:
        body["widget_key"] = raw_key
    return body


@router.get("")
async def list_widgets(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "webchat.read")
    rows = (
        await db.scalars(
            select(WebsiteChatWidget)
            .where(WebsiteChatWidget.tenant_id == ctx.tenant_id)
            .order_by(WebsiteChatWidget.created_at.desc())
        )
    ).all()
    return {"items": [_item(w) for w in rows]}


@router.post("")
async def create_widget(
    payload: WidgetCreate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    await require_permission(ctx, db, "webchat.write")
    try:
        minted = mint_widget_key(settings, env=(settings.app_env or "live")[:12])
    except WebchatKeyConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    row = WebsiteChatWidget(
        tenant_id=ctx.tenant_id,
        name=payload.name.strip(),
        enabled=payload.enabled,
        key_prefix=minted.key_prefix,
        key_hash=minted.key_hash,
        allowed_origins=payload.allowed_origins,
        greeting=payload.greeting,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return _item(row, raw_key=minted.raw_key)


@router.patch("/{widget_id}")
async def update_widget(
    widget_id: UUID,
    payload: WidgetUpdate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "webchat.write")
    row = await db.get(WebsiteChatWidget, widget_id)
    if row is None or row.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Widget not found")
    data = payload.model_dump(exclude_unset=True)
    if "name" in data and data["name"]:
        data["name"] = str(data["name"]).strip()
    for key, value in data.items():
        setattr(row, key, value)
    row.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(row)
    return _item(row)


@router.post("/{widget_id}/rotate-key")
async def rotate_widget_key(
    widget_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    await require_permission(ctx, db, "webchat.write")
    row = await db.get(WebsiteChatWidget, widget_id)
    if row is None or row.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Widget not found")
    try:
        minted = mint_widget_key(settings, env=(settings.app_env or "live")[:12])
    except WebchatKeyConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    row.key_prefix = minted.key_prefix
    row.key_hash = minted.key_hash
    row.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(row)
    return _item(row, raw_key=minted.raw_key)


@router.delete("/{widget_id}")
async def delete_widget(
    widget_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "webchat.write")
    row = await db.get(WebsiteChatWidget, widget_id)
    if row is None or row.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Widget not found")
    await db.delete(row)
    await db.commit()
    return {"ok": True}
