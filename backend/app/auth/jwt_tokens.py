"""Short-lived JWT access tokens. Tenant authorization is membership-based (not JWT claims)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

import jwt

from app.config import Settings


class TokenError(ValueError):
    """Invalid, expired, or malformed access token."""


def create_access_token(
    *,
    user_id: UUID | str,
    settings: Settings,
    expires_delta: timedelta | None = None,
) -> str:
    secret = (settings.jwt_secret or "").strip()
    if not secret:
        raise RuntimeError("JWT_SECRET is not configured")
    algorithm = (settings.jwt_algorithm or "HS256").strip() or "HS256"
    minutes = settings.jwt_access_token_minutes
    if minutes <= 0:
        raise RuntimeError("JWT_ACCESS_TOKEN_MINUTES must be positive")

    now = datetime.now(timezone.utc)
    expire = now + (expires_delta or timedelta(minutes=minutes))
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
        "type": "access",
    }
    # Do NOT embed tenant_id as authorization authority.
    return jwt.encode(payload, secret, algorithm=algorithm)


def decode_access_token(token: str, settings: Settings) -> dict[str, Any]:
    secret = (settings.jwt_secret or "").strip()
    if not secret:
        raise TokenError("JWT_SECRET is not configured")
    algorithm = (settings.jwt_algorithm or "HS256").strip() or "HS256"
    try:
        payload = jwt.decode(
            token,
            secret,
            algorithms=[algorithm],
            options={"require": ["exp", "sub"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise TokenError("Token expired") from exc
    except jwt.InvalidTokenError as exc:
        raise TokenError("Invalid token") from exc

    sub = payload.get("sub")
    if not sub or not str(sub).strip():
        raise TokenError("Invalid token subject")
    if payload.get("type") not in (None, "access"):
        # Allow missing type for forward-compat; reject wrong types.
        raise TokenError("Invalid token type")
    return payload
