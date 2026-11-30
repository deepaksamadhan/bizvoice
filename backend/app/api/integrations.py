"""Integration Engine management APIs (M5)."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import AuthContext, get_auth_context
from app.auth.rbac import require_permission
from app.config import Settings, get_settings
from app.db.models.integration import (
    IntegrationAction,
    IntegrationActionLog,
    IntegrationConnection,
)
from app.deps import get_db
from app.integrations.engine import KNOWN_ACTION_KEYS, dispatch_action
from app.integrations.presets import apply_biz_crm_preset, list_presets
from app.integrations.ssrf import UnsafeIntegrationUrlError, validate_integration_url
from app.security.credentials import CredentialsConfigError, seal_secret

router = APIRouter(prefix="/v1/integrations", tags=["integrations"])


class ConnectionCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    provider: str = Field(default="http_webhook", max_length=64)
    base_url: str = Field(..., min_length=8, max_length=512)
    auth_type: str = Field(default="none", max_length=32)
    auth_secret: str | None = None
    status: str = Field(default="active", max_length=32)
    config_json: dict | None = None


class ConnectionUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=128)
    base_url: str | None = Field(default=None, max_length=512)
    auth_type: str | None = Field(default=None, max_length=32)
    auth_secret: str | None = None
    status: str | None = Field(default=None, max_length=32)
    config_json: dict | None = None
    clear_auth_secret: bool = False


class ActionCreate(BaseModel):
    action_key: str = Field(..., min_length=1, max_length=64)
    path: str = Field(..., min_length=1, max_length=512)
    http_method: str = Field(default="POST", max_length=16)
    enabled: bool = True


class ActionUpdate(BaseModel):
    path: str | None = Field(default=None, max_length=512)
    http_method: str | None = Field(default=None, max_length=16)
    enabled: bool | None = None


class BizCrmPresetApply(BaseModel):
    base_url: str = Field(..., min_length=8, max_length=512)
    auth_secret: str | None = None
    name: str | None = Field(default=None, max_length=128)


class DispatchRequest(BaseModel):
    action_key: str = Field(..., min_length=1, max_length=64)
    payload: dict = Field(default_factory=dict)


def _conn_item(c: IntegrationConnection) -> dict:
    return {
        "id": str(c.id),
        "name": c.name,
        "provider": c.provider,
        "status": c.status,
        "base_url": c.base_url,
        "auth_type": c.auth_type,
        "has_auth_secret": bool(c.auth_secret),
        "config_json": c.config_json,
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "updated_at": c.updated_at.isoformat() if c.updated_at else None,
    }


def _action_item(a: IntegrationAction) -> dict:
    return {
        "id": str(a.id),
        "connection_id": str(a.connection_id),
        "action_key": a.action_key,
        "enabled": a.enabled,
        "http_method": a.http_method,
        "path": a.path,
        "created_at": a.created_at.isoformat() if a.created_at else None,
    }


def _log_item(row: IntegrationActionLog) -> dict:
    return {
        "id": str(row.id),
        "action_key": row.action_key,
        "status": row.status,
        "http_status": row.http_status,
        "request_url": row.request_url,
        "request_summary": row.request_summary,
        "response_summary": row.response_summary,
        "error": row.error,
        "duration_ms": row.duration_ms,
        "connection_id": str(row.connection_id) if row.connection_id else None,
        "action_id": str(row.action_id) if row.action_id else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


async def _get_connection(
    db: AsyncSession, connection_id: UUID, tenant_id: str
) -> IntegrationConnection:
    row = await db.get(IntegrationConnection, connection_id)
    if row is None or row.tenant_id != tenant_id:
        raise HTTPException(status_code=404, detail="Connection not found")
    return row


def _validate_base(url: str, settings: Settings) -> str:
    allow_private = (settings.app_env or "").strip().lower() in {
        "development",
        "dev",
        "test",
        "local",
    }
    try:
        return validate_integration_url(url, allow_private=allow_private)
    except UnsafeIntegrationUrlError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/actions/catalog")
async def action_catalog(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "integrations.read")
    return {
        "items": sorted(KNOWN_ACTION_KEYS),
        "notes": {
            "whatsapp.message": "Fired after WhatsApp inbound/outbound persist",
            "voice.call_completed": "Fired when a voice call completes",
            "voice.customer_lookup": "Customer lookup by phone during a call (GET)",
            "crm.lead_sync": "Sync a lead/contact to the external CRM",
        },
    }


@router.get("/presets")
async def integration_presets(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "integrations.read")
    return {"items": list_presets()}


@router.post("/presets/biz-crm")
async def apply_biz_crm(
    payload: BizCrmPresetApply,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """Configure Biz CRM / IID for this tenant via Integration Engine (no forks)."""
    await require_permission(ctx, db, "integrations.write")
    base = _validate_base(payload.base_url, settings)
    try:
        conn, actions, created = await apply_biz_crm_preset(
            db,
            settings,
            tenant_id=ctx.tenant_id,
            base_url=base,
            auth_secret=payload.auth_secret,
            name=payload.name,
        )
    except CredentialsConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    await db.commit()
    await db.refresh(conn)
    for a in actions:
        await db.refresh(a)
    return {
        "created": created,
        "connection": _conn_item(conn),
        "actions": [_action_item(a) for a in actions],
    }


@router.get("/connections")
async def list_connections(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "integrations.read")
    rows = (
        await db.scalars(
            select(IntegrationConnection)
            .where(IntegrationConnection.tenant_id == ctx.tenant_id)
            .order_by(IntegrationConnection.created_at.desc())
        )
    ).all()
    return {"items": [_conn_item(c) for c in rows]}


@router.post("/connections")
async def create_connection(
    payload: ConnectionCreate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    await require_permission(ctx, db, "integrations.write")
    base = _validate_base(payload.base_url, settings)
    auth_type = (payload.auth_type or "none").strip().lower()
    if auth_type not in {"none", "bearer"}:
        raise HTTPException(status_code=400, detail="auth_type must be none|bearer")
    row = IntegrationConnection(
        tenant_id=ctx.tenant_id,
        provider=(payload.provider or "http_webhook").strip(),
        name=payload.name.strip(),
        status=(payload.status or "active").strip(),
        base_url=base,
        auth_type=auth_type,
        auth_secret=seal_secret(payload.auth_secret, settings),
        config_json=payload.config_json,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return _conn_item(row)


@router.patch("/connections/{connection_id}")
async def update_connection(
    connection_id: UUID,
    payload: ConnectionUpdate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    await require_permission(ctx, db, "integrations.write")
    row = await _get_connection(db, connection_id, ctx.tenant_id)
    data = payload.model_dump(exclude_unset=True)
    clear = data.pop("clear_auth_secret", False)
    if "base_url" in data and data["base_url"]:
        data["base_url"] = _validate_base(data["base_url"], settings)
    if "auth_type" in data and data["auth_type"]:
        auth_type = str(data["auth_type"]).strip().lower()
        if auth_type not in {"none", "bearer"}:
            raise HTTPException(status_code=400, detail="auth_type must be none|bearer")
        data["auth_type"] = auth_type
    if "auth_secret" in data:
        data["auth_secret"] = seal_secret(data["auth_secret"], settings)
    if clear:
        data["auth_secret"] = None
    for key, value in data.items():
        setattr(row, key, value)
    row.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(row)
    return _conn_item(row)


@router.delete("/connections/{connection_id}")
async def delete_connection(
    connection_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "integrations.write")
    row = await _get_connection(db, connection_id, ctx.tenant_id)
    await db.delete(row)
    await db.commit()
    return {"ok": True}


@router.get("/connections/{connection_id}/actions")
async def list_actions(
    connection_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "integrations.read")
    await _get_connection(db, connection_id, ctx.tenant_id)
    rows = (
        await db.scalars(
            select(IntegrationAction)
            .where(
                IntegrationAction.connection_id == connection_id,
                IntegrationAction.tenant_id == ctx.tenant_id,
            )
            .order_by(IntegrationAction.action_key.asc())
        )
    ).all()
    return {"items": [_action_item(a) for a in rows]}


@router.post("/connections/{connection_id}/actions")
async def create_action(
    connection_id: UUID,
    payload: ActionCreate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "integrations.write")
    await _get_connection(db, connection_id, ctx.tenant_id)
    key = payload.action_key.strip()
    if key not in KNOWN_ACTION_KEYS:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown action_key; known: {sorted(KNOWN_ACTION_KEYS)}",
        )
    existing = await db.scalar(
        select(IntegrationAction).where(
            IntegrationAction.connection_id == connection_id,
            IntegrationAction.action_key == key,
        )
    )
    if existing:
        raise HTTPException(status_code=409, detail="Action already exists on connection")
    row = IntegrationAction(
        connection_id=connection_id,
        tenant_id=ctx.tenant_id,
        action_key=key,
        enabled=payload.enabled,
        http_method=(payload.http_method or "POST").upper(),
        path=payload.path.strip(),
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return _action_item(row)


@router.patch("/connections/{connection_id}/actions/{action_id}")
async def update_action(
    connection_id: UUID,
    action_id: UUID,
    payload: ActionUpdate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "integrations.write")
    await _get_connection(db, connection_id, ctx.tenant_id)
    row = await db.get(IntegrationAction, action_id)
    if (
        row is None
        or row.connection_id != connection_id
        or row.tenant_id != ctx.tenant_id
    ):
        raise HTTPException(status_code=404, detail="Action not found")
    data = payload.model_dump(exclude_unset=True)
    if "http_method" in data and data["http_method"]:
        data["http_method"] = str(data["http_method"]).upper()
    for key, value in data.items():
        setattr(row, key, value)
    await db.commit()
    await db.refresh(row)
    return _action_item(row)


@router.delete("/connections/{connection_id}/actions/{action_id}")
async def delete_action(
    connection_id: UUID,
    action_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "integrations.write")
    await _get_connection(db, connection_id, ctx.tenant_id)
    row = await db.get(IntegrationAction, action_id)
    if (
        row is None
        or row.connection_id != connection_id
        or row.tenant_id != ctx.tenant_id
    ):
        raise HTTPException(status_code=404, detail="Action not found")
    await db.delete(row)
    await db.commit()
    return {"ok": True}


@router.get("/logs")
async def list_logs(
    ctx: AuthContext = Depends(get_auth_context),
    action_key: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "integrations.read")
    stmt = (
        select(IntegrationActionLog)
        .where(IntegrationActionLog.tenant_id == ctx.tenant_id)
        .order_by(IntegrationActionLog.created_at.desc())
        .limit(limit)
    )
    if action_key:
        stmt = stmt.where(IntegrationActionLog.action_key == action_key.strip())
    rows = (await db.scalars(stmt)).all()
    return {"items": [_log_item(r) for r in rows]}


@router.post("/dispatch")
async def dispatch_test(
    payload: DispatchRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """Manual/test dispatch of a known action_key (writes an action log)."""
    await require_permission(ctx, db, "integrations.write")
    key = payload.action_key.strip()
    if key not in KNOWN_ACTION_KEYS:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown action_key; known: {sorted(KNOWN_ACTION_KEYS)}",
        )
    result = await dispatch_action(
        db,
        settings,
        tenant_id=ctx.tenant_id,
        action_key=key,
        payload=payload.payload or {},
    )
    return result
