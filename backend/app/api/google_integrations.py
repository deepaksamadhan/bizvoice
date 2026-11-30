"""Google OAuth + sync routes for HubSpot-style CRM Phase 2."""

from __future__ import annotations

import base64
import json
import logging
from datetime import datetime, timezone
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import AuthContext, get_auth_context
from app.auth.rbac import require_permission
from app.config import Settings
from app.deps import get_db, get_settings
from app.integrations import google_oauth as google

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/v1/integrations/google", tags=["google"])


class SyncBody(BaseModel):
    calendar: bool = True
    contacts: bool = True


class AuthUrlBody(BaseModel):
    sync_calendar: bool = True
    sync_contacts: bool = True


def _encode_state(tenant_id: str, prefs: dict) -> str:
    raw = json.dumps({"tenant_id": tenant_id, **prefs}).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii")


def _decode_state(state: str) -> dict:
    try:
        raw = base64.urlsafe_b64decode(state.encode("ascii"))
        return json.loads(raw.decode("utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid OAuth state") from exc


@router.get("/status")
async def google_status(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    await require_permission(ctx, db, "contacts.read")
    row = await google.get_google_connection(db, tenant_id=ctx.tenant_id)
    cfg = (row.config_json if row else None) or {}
    return {
        "configured": google.google_configured(settings),
        "connected": bool(row and row.status == "active"),
        "status": row.status if row else "disconnected",
        "sync": cfg.get("sync") or {"calendar": True, "contacts": True},
        "last_synced_at": cfg.get("last_synced_at"),
        "email": cfg.get("email"),
    }


@router.post("/auth-url")
async def google_auth_url(
    body: AuthUrlBody | None = None,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    await require_permission(ctx, db, "contacts.write")
    if not google.google_configured(settings):
        raise HTTPException(
            status_code=503,
            detail="Google OAuth is not configured (GOOGLE_CLIENT_ID / SECRET)",
        )
    prefs = {
        "calendar": True if body is None else body.sync_calendar,
        "contacts": True if body is None else body.sync_contacts,
    }
    state = _encode_state(ctx.tenant_id, prefs)
    return {"url": google.build_auth_url(settings=settings, state=state)}


@router.get("/auth-url")
async def google_auth_url_get(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    return await google_auth_url(None, ctx, db, settings)


@router.get("/callback")
async def google_callback(
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    redirect = (settings.google_oauth_success_redirect or "").strip() or (
        "http://localhost:3000/app/integrations"
    )
    if error:
        sep = "&" if "?" in redirect else "?"
        return RedirectResponse(f"{redirect}{sep}google=error&reason={error}")
    if not code or not state:
        raise HTTPException(status_code=400, detail="Missing code/state")
    payload = _decode_state(state)
    tenant_id = str(payload.get("tenant_id") or "").strip()
    if not tenant_id:
        raise HTTPException(status_code=400, detail="Invalid state tenant")
    try:
        tokens = await google.exchange_code(settings=settings, code=code)
        await google.upsert_google_tokens(
            db,
            tenant_id=tenant_id,
            settings=settings,
            token_payload=tokens,
            sync_prefs={
                "calendar": bool(payload.get("calendar", True)),
                "contacts": bool(payload.get("contacts", True)),
            },
        )
    except Exception as exc:
        logger.exception("Google OAuth callback failed")
        sep = "&" if "?" in redirect else "?"
        reason = urlencode({"reason": str(exc)[:80]})
        return RedirectResponse(f"{redirect}{sep}google=error&{reason}")
    sep = "&" if "?" in redirect else "?"
    return RedirectResponse(f"{redirect}{sep}google=connected")


@router.post("/disconnect")
async def google_disconnect(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "contacts.write")
    row = await google.get_google_connection(db, tenant_id=ctx.tenant_id)
    if row is None:
        return {"ok": True}
    row.status = "disconnected"
    row.auth_secret = None
    cfg = dict(row.config_json or {})
    cfg.pop("access_token", None)
    row.config_json = cfg
    row.updated_at = datetime.now(timezone.utc)
    await db.commit()
    return {"ok": True}


@router.post("/sync")
async def google_sync(
    body: SyncBody | None = None,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    await require_permission(ctx, db, "contacts.write")
    try:
        access = await google.resolve_access_token(
            db, tenant_id=ctx.tenant_id, settings=settings
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    do_cal = True if body is None else body.calendar
    do_contacts = True if body is None else body.contacts
    contacts_n = 0
    events_n = 0
    if do_contacts:
        contacts_n = await google.sync_google_contacts(
            db, tenant_id=ctx.tenant_id, access_token=access
        )
    if do_cal:
        events_n = await google.sync_google_calendar(
            db, tenant_id=ctx.tenant_id, access_token=access
        )

    row = await google.get_google_connection(db, tenant_id=ctx.tenant_id)
    if row:
        cfg = dict(row.config_json or {})
        cfg["last_synced_at"] = datetime.now(timezone.utc).isoformat()
        cfg["sync"] = {
            **(cfg.get("sync") or {}),
            "calendar": do_cal,
            "contacts": do_contacts,
        }
        row.config_json = cfg
        row.updated_at = datetime.now(timezone.utc)
        await db.commit()

    return {
        "ok": True,
        "contacts_upserted": contacts_n,
        "calendar_events": events_n,
    }
