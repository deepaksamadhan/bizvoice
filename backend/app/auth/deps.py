"""FastAPI dependencies: JWT user + API-key AuthContext (M2.3 / M2.4)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

from fastapi import Depends, Header, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.api_keys import (
    ApiKeyConfigError,
    looks_like_api_key,
    parse_key_prefix,
    verify_api_key,
)
from app.auth.jwt_tokens import TokenError, decode_access_token
from app.config import Settings, get_settings
from app.db.models import ApiKey, Membership, Tenant, User
from app.db.session import get_db
from app.db.tenant_scope import require_tenant_id

_bearer = HTTPBearer(auto_error=False)

TENANT_HEADER = "X-BizVoice-Tenant"
API_KEY_HEADER = "X-Api-Key"
MANAGE_ROLES = frozenset({"owner", "admin"})


@dataclass(frozen=True)
class AuthenticatedUser:
    """Trusted user context from a verified JWT + DB load."""

    id: UUID
    email: str
    full_name: str | None
    status: str
    is_platform_admin: bool = False


@dataclass(frozen=True)
class AuthContext:
    """Trusted tenant context from JWT membership or API key."""

    user_id: UUID | None
    tenant_id: str
    role: str | None
    principal: Literal["user", "api_key"]
    api_key_id: UUID | None = None

    @property
    def can_manage(self) -> bool:
        if self.principal == "api_key":
            return True
        return self.role in MANAGE_ROLES


def _extract_bearer(
    credentials: HTTPAuthorizationCredentials | None,
) -> str | None:
    if credentials is None or credentials.scheme.lower() != "bearer":
        return None
    token = (credentials.credentials or "").strip()
    return token or None


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthenticatedUser:
    """JWT-only. Used by /v1/auth/* and tenant list/create."""
    token = _extract_bearer(credentials)
    if not token or looks_like_api_key(token):
        raise HTTPException(status_code=401, detail="Not authenticated")
    return await _user_from_jwt(token, db=db, settings=settings)


async def _user_from_jwt(
    token: str,
    *,
    db: AsyncSession,
    settings: Settings,
) -> AuthenticatedUser:
    try:
        payload = decode_access_token(token, settings)
        user_id = UUID(str(payload["sub"]))
    except (TokenError, ValueError, TypeError):
        raise HTTPException(status_code=401, detail="Not authenticated") from None

    user = await db.get(User, user_id)
    if user is None or user.status != "active":
        raise HTTPException(status_code=401, detail="Not authenticated")

    return AuthenticatedUser(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        status=user.status,
        is_platform_admin=bool(user.is_platform_admin),
    )


async def get_platform_admin(
    user: AuthenticatedUser = Depends(get_current_user),
) -> AuthenticatedUser:
    """JWT platform super-admin only. API keys never qualify."""
    if not user.is_platform_admin:
        raise HTTPException(status_code=403, detail="Platform admin required")
    return user


async def resolve_membership_context(
    *,
    user: AuthenticatedUser,
    tenant_id: str,
    db: AsyncSession,
) -> AuthContext:
    """Verify membership + active tenant. 403 if selection unauthorized."""
    try:
        tid = require_tenant_id(tenant_id)
    except Exception:
        raise HTTPException(status_code=403, detail="Tenant access denied") from None

    membership = await db.scalar(
        select(Membership).where(
            Membership.user_id == user.id,
            Membership.tenant_id == tid,
        )
    )
    if membership is None:
        raise HTTPException(status_code=403, detail="Tenant access denied")

    tenant = await db.get(Tenant, tid)
    if tenant is None or tenant.status != "active":
        raise HTTPException(status_code=403, detail="Tenant access denied")

    return AuthContext(
        user_id=user.id,
        tenant_id=tid,
        role=membership.role,
        principal="user",
        api_key_id=None,
    )


async def _auth_from_api_key(
    raw_key: str,
    *,
    db: AsyncSession,
    settings: Settings,
) -> AuthContext:
    if not (settings.api_key_pepper or "").strip():
        raise HTTPException(
            status_code=503,
            detail="API key authentication is not configured",
        )

    prefix = parse_key_prefix(raw_key)
    if prefix is None:
        raise HTTPException(status_code=401, detail="Not authenticated")

    candidates = (
        await db.scalars(
            select(ApiKey).where(
                ApiKey.key_prefix == prefix,
                ApiKey.revoked_at.is_(None),
            )
        )
    ).all()

    matched: ApiKey | None = None
    for row in candidates:
        try:
            if verify_api_key(raw_key, row.key_hash, settings):
                matched = row
                break
        except ApiKeyConfigError:
            raise HTTPException(
                status_code=503,
                detail="API key authentication is not configured",
            ) from None

    if matched is None:
        raise HTTPException(status_code=401, detail="Not authenticated")

    now = datetime.now(timezone.utc)
    if matched.expires_at is not None and matched.expires_at <= now:
        raise HTTPException(status_code=401, detail="Not authenticated")

    tenant = await db.get(Tenant, matched.tenant_id)
    if tenant is None or tenant.status != "active":
        raise HTTPException(status_code=401, detail="Not authenticated")

    matched.last_used_at = now
    await db.commit()

    return AuthContext(
        user_id=matched.created_by_user_id,
        tenant_id=matched.tenant_id,
        role=None,
        principal="api_key",
        api_key_id=matched.id,
    )


def _resolve_credential(
    credentials: HTTPAuthorizationCredentials | None,
    x_api_key: str | None,
) -> str | None:
    bearer = _extract_bearer(credentials)
    if bearer:
        return bearer
    if x_api_key and str(x_api_key).strip():
        return str(x_api_key).strip()
    return None


async def get_auth_context(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
    x_bizvoice_tenant: str | None = Header(
        default=None,
        alias=TENANT_HEADER,
        description="Selected tenant (JWT); ignored/matched for API keys",
    ),
    x_api_key: str | None = Header(
        default=None,
        alias=API_KEY_HEADER,
        description="Optional API key (alternative to Bearer)",
    ),
) -> AuthContext:
    """JWT + X-BizVoice-Tenant, or API key (tenant from key row)."""
    token = _resolve_credential(credentials, x_api_key)
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")

    if looks_like_api_key(token):
        ctx = await _auth_from_api_key(token, db=db, settings=settings)
        if x_bizvoice_tenant and str(x_bizvoice_tenant).strip():
            try:
                hdr = require_tenant_id(x_bizvoice_tenant)
            except Exception:
                raise HTTPException(
                    status_code=403, detail="Tenant access denied"
                ) from None
            if hdr != ctx.tenant_id:
                raise HTTPException(status_code=403, detail="Tenant access denied")
        return ctx

    user = await _user_from_jwt(token, db=db, settings=settings)
    if not x_bizvoice_tenant or not str(x_bizvoice_tenant).strip():
        raise HTTPException(
            status_code=403,
            detail=f"Missing {TENANT_HEADER} header",
        )
    return await resolve_membership_context(
        user=user, tenant_id=x_bizvoice_tenant, db=db
    )


async def get_auth_context_for_path_tenant(
    tenant_id: str,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
    x_api_key: str | None = Header(default=None, alias=API_KEY_HEADER),
) -> AuthContext:
    """Path tenant_id is selection for JWT; API key tenant must match path."""
    token = _resolve_credential(credentials, x_api_key)
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")

    if looks_like_api_key(token):
        ctx = await _auth_from_api_key(token, db=db, settings=settings)
        try:
            path_tid = require_tenant_id(tenant_id)
        except Exception:
            raise HTTPException(status_code=403, detail="Tenant access denied") from None
        if path_tid != ctx.tenant_id:
            raise HTTPException(status_code=403, detail="Tenant access denied")
        return ctx

    user = await _user_from_jwt(token, db=db, settings=settings)
    return await resolve_membership_context(user=user, tenant_id=tenant_id, db=db)


def require_manage(ctx: AuthContext) -> None:
    if not ctx.can_manage:
        raise HTTPException(status_code=403, detail="Insufficient permissions")


def require_user_manage(ctx: AuthContext) -> None:
    """JWT owner/admin only — API keys cannot manage API keys."""
    if ctx.principal != "user" or not ctx.can_manage:
        raise HTTPException(status_code=403, detail="Insufficient permissions")
