"""Developer webhooks + marketplace catalog (M20)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import AuthContext, get_auth_context
from app.auth.rbac import require_permission
from app.config import Settings, get_settings
from app.db.models.webhook import WebhookDelivery, WebhookEndpoint
from app.deps import get_db
from app.developer.webhooks import (
    KNOWN_EVENT_TYPES,
    MARKETPLACE_CATALOG,
    create_endpoint,
    dispatch_event,
    test_ping,
)

router = APIRouter(prefix="/v1/developer", tags=["developer"])


class EndpointCreate(BaseModel):
    url: str = Field(..., min_length=8, max_length=512)
    event_types: list[str] = Field(default_factory=list)
    secret: str | None = Field(default=None, max_length=256)
    description: str | None = Field(default=None, max_length=255)


class EndpointUpdate(BaseModel):
    url: str | None = Field(default=None, max_length=512)
    event_types: list[str] | None = None
    status: str | None = Field(default=None, max_length=32)
    secret: str | None = Field(default=None, max_length=256)
    description: str | None = Field(default=None, max_length=255)
    clear_secret: bool = False


class DispatchBody(BaseModel):
    event_type: str = Field(..., min_length=1, max_length=64)
    payload: dict = Field(default_factory=dict)
    dry_run: bool = True


def _ep_item(e: WebhookEndpoint) -> dict:
    return {
        "id": str(e.id),
        "url": e.url,
        "event_types": e.event_types or [],
        "status": e.status,
        "description": e.description,
        "has_secret": bool(e.secret),
        "created_at": e.created_at.isoformat() if e.created_at else None,
        "updated_at": e.updated_at.isoformat() if e.updated_at else None,
    }


def _delivery_item(d: WebhookDelivery) -> dict:
    return {
        "id": str(d.id),
        "endpoint_id": str(d.endpoint_id),
        "event_type": d.event_type,
        "status": d.status,
        "response_status": d.response_status,
        "error": d.error,
        "attempts": d.attempts,
        "created_at": d.created_at.isoformat() if d.created_at else None,
    }


async def _get_ep(
    db: AsyncSession, endpoint_id: UUID, tenant_id: str
) -> WebhookEndpoint:
    row = await db.get(WebhookEndpoint, endpoint_id)
    if row is None or row.tenant_id != tenant_id:
        raise HTTPException(status_code=404, detail="Webhook endpoint not found")
    return row


@router.get("/events")
async def list_event_types(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "developer.read")
    return {"items": sorted(KNOWN_EVENT_TYPES)}


@router.get("/marketplace")
async def marketplace_catalog(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "developer.read")
    return {"items": list(MARKETPLACE_CATALOG)}


@router.get("/webhooks")
async def list_webhooks(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "developer.read")
    rows = (
        await db.scalars(
            select(WebhookEndpoint)
            .where(WebhookEndpoint.tenant_id == ctx.tenant_id)
            .order_by(WebhookEndpoint.created_at.desc())
        )
    ).all()
    return {"items": [_ep_item(e) for e in rows]}


@router.post("/webhooks")
async def create_webhook(
    payload: EndpointCreate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    await require_permission(ctx, db, "developer.write")
    row = await create_endpoint(
        db,
        settings=settings,
        tenant_id=ctx.tenant_id,
        url=payload.url,
        event_types=payload.event_types,
        secret_plain=payload.secret,
        description=payload.description,
    )
    await db.commit()
    await db.refresh(row)
    return _ep_item(row)


@router.patch("/webhooks/{endpoint_id}")
async def update_webhook(
    endpoint_id: UUID,
    payload: EndpointUpdate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    await require_permission(ctx, db, "developer.write")
    row = await _get_ep(db, endpoint_id, ctx.tenant_id)
    data = payload.model_dump(exclude_unset=True)
    clear_secret = data.pop("clear_secret", False)
    if "event_types" in data and data["event_types"] is not None:
        types = [t.strip() for t in data["event_types"] if t and str(t).strip()]
        unknown = [t for t in types if t not in KNOWN_EVENT_TYPES]
        if unknown:
            raise HTTPException(status_code=400, detail=f"Unknown event types: {unknown}")
        data["event_types"] = types
    if "secret" in data:
        secret = data.pop("secret")
        if secret:
            from app.security.credentials import seal_secret

            data["secret"] = seal_secret(secret, settings)
    if clear_secret:
        data["secret"] = None
    for key, value in data.items():
        setattr(row, key, value)
    await db.commit()
    await db.refresh(row)
    return _ep_item(row)


@router.delete("/webhooks/{endpoint_id}")
async def delete_webhook(
    endpoint_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "developer.write")
    row = await _get_ep(db, endpoint_id, ctx.tenant_id)
    await db.delete(row)
    await db.commit()
    return {"ok": True}


@router.get("/webhooks/{endpoint_id}/deliveries")
async def list_deliveries(
    endpoint_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "developer.read")
    await _get_ep(db, endpoint_id, ctx.tenant_id)
    rows = (
        await db.scalars(
            select(WebhookDelivery)
            .where(
                WebhookDelivery.tenant_id == ctx.tenant_id,
                WebhookDelivery.endpoint_id == endpoint_id,
            )
            .order_by(WebhookDelivery.created_at.desc())
            .limit(limit)
        )
    ).all()
    return {"items": [_delivery_item(d) for d in rows]}


@router.post("/webhooks/{endpoint_id}/ping")
async def ping_webhook(
    endpoint_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
    dry_run: bool = Query(default=True),
):
    await require_permission(ctx, db, "developer.write")
    row = await _get_ep(db, endpoint_id, ctx.tenant_id)
    delivery = await test_ping(
        db, settings=settings, endpoint=row, dry_run=dry_run
    )
    await db.commit()
    await db.refresh(delivery)
    return _delivery_item(delivery)


@router.post("/dispatch")
async def dispatch_developer_event(
    payload: DispatchBody,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    await require_permission(ctx, db, "developer.write")
    rows = await dispatch_event(
        db,
        settings=settings,
        tenant_id=ctx.tenant_id,
        event_type=payload.event_type,
        payload=payload.payload,
        dry_run=payload.dry_run,
    )
    await db.commit()
    for row in rows:
        await db.refresh(row)
    return {"items": [_delivery_item(d) for d in rows]}
