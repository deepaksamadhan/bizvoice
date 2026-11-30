"""M2.2 auth endpoints: login, refresh, me, membership tenants.

Public registration is intentionally not provided — see docs/15-SAAS-M2-AUTH.md.
SSO (OIDC) is documented for production; not enabled in this build.
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import AuthenticatedUser, get_current_user
from app.auth.jwt_tokens import create_access_token
from app.auth.passwords import normalize_email, verify_password
from app.auth.refresh_tokens import (
    issue_refresh_token,
    revoke_refresh_token,
    rotate_refresh_token,
)
from app.config import Settings, get_settings
from app.db.models import Membership, Tenant, User
from app.deps import get_db
from app.security.audit import audit_event
from app.security.rate_limit import enforce_rate_limit

router = APIRouter(prefix="/v1/auth", tags=["auth"])

_INVALID = "Invalid email or password"


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=320)
    password: str = Field(..., min_length=1, max_length=1024)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str | None = None
    token_type: str = "bearer"
    expires_in: int | None = None


class RefreshRequest(BaseModel):
    refresh_token: str = Field(..., min_length=16)


class LogoutRequest(BaseModel):
    refresh_token: str = Field(..., min_length=16)


class MeResponse(BaseModel):
    id: UUID
    email: str
    full_name: str | None
    status: str
    is_platform_admin: bool = False
    created_at: datetime | None = None


@router.post("/login", response_model=TokenResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    enforce_rate_limit(
        request,
        bucket="auth.login",
        limit=max(1, settings.rate_limit_auth_per_minute),
        window_sec=60.0,
    )
    if not (settings.jwt_secret or "").strip():
        raise HTTPException(
            status_code=503,
            detail="JWT_SECRET is not configured",
        )

    email = normalize_email(payload.email)
    user = await db.scalar(select(User).where(User.email == email))
    if user is None or user.status != "active":
        audit_event("auth.login_failed", actor=email, detail={"reason": "unknown_user"})
        raise HTTPException(status_code=401, detail=_INVALID)
    if not verify_password(user.password_hash, payload.password):
        audit_event("auth.login_failed", actor=email, detail={"reason": "bad_password"})
        raise HTTPException(status_code=401, detail=_INVALID)

    try:
        token = create_access_token(user_id=user.id, settings=settings)
        refresh, _ = await issue_refresh_token(db, user_id=user.id, settings=settings)
        await db.commit()
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    audit_event("auth.login", actor=str(user.id), detail={"email": email})
    return TokenResponse(
        access_token=token,
        refresh_token=refresh,
        token_type="bearer",
        expires_in=settings.jwt_access_token_minutes * 60,
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    payload: RefreshRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    enforce_rate_limit(
        request,
        bucket="auth.refresh",
        limit=max(10, settings.rate_limit_auth_per_minute * 2),
        window_sec=60.0,
    )
    if not (settings.jwt_secret or "").strip():
        raise HTTPException(status_code=503, detail="JWT_SECRET is not configured")
    rotated = await rotate_refresh_token(
        db, raw_token=payload.refresh_token, settings=settings
    )
    if rotated is None:
        raise HTTPException(status_code=401, detail="Invalid or expired refresh token")
    user_id, new_refresh = rotated
    user = await db.get(User, user_id)
    if user is None or user.status != "active":
        raise HTTPException(status_code=401, detail="Invalid or expired refresh token")
    try:
        access = create_access_token(user_id=user.id, settings=settings)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    await db.commit()
    audit_event("auth.refresh", actor=str(user.id))
    return TokenResponse(
        access_token=access,
        refresh_token=new_refresh,
        token_type="bearer",
        expires_in=settings.jwt_access_token_minutes * 60,
    )


@router.post("/logout")
async def logout(
    payload: LogoutRequest,
    db: AsyncSession = Depends(get_db),
):
    await revoke_refresh_token(db, raw_token=payload.refresh_token)
    await db.commit()
    return {"ok": True}


@router.get("/me", response_model=MeResponse)
async def me(
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    user = await db.get(User, current.id)
    if user is None or user.status != "active":
        raise HTTPException(status_code=401, detail="Not authenticated")
    return MeResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        status=user.status,
        is_platform_admin=bool(user.is_platform_admin),
        created_at=user.created_at,
    )


@router.get("/sso/status")
async def sso_status(settings: Settings = Depends(get_settings)):
    """OIDC/SSO is production-ready config only — not active in local MVP."""
    return {
        "enabled": False,
        "providers": [],
        "note": "Configure OIDC_ISSUER / OIDC_CLIENT_ID for production SSO (see docs/19-PRODUCTION-DEPLOY.md).",
        "app_env": settings.app_env,
    }


@router.get("/tenants")
async def list_my_tenants(
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return tenants where the authenticated user has a membership.

    Does not accept a client-supplied tenant_id for authorization.
    """
    rows = (
        await db.execute(
            select(Membership, Tenant)
            .join(Tenant, Tenant.id == Membership.tenant_id)
            .where(
                Membership.user_id == current.id,
                Tenant.status == "active",
            )
            .order_by(Tenant.created_at.desc())
        )
    ).all()

    return {
        "items": [
            {
                "tenant_id": tenant.id,
                "name": tenant.name,
                "status": tenant.status,
                "role": membership.role,
            }
            for membership, tenant in rows
        ]
    }
