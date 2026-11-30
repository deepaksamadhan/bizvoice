"""Opaque refresh tokens (hashed at rest)."""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.db.models.refresh_token import RefreshToken


def hash_refresh_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def generate_refresh_token() -> str:
    return secrets.token_urlsafe(48)


async def issue_refresh_token(
    db: AsyncSession,
    *,
    user_id: UUID,
    settings: Settings,
) -> tuple[str, RefreshToken]:
    raw = generate_refresh_token()
    days = max(1, int(settings.jwt_refresh_token_days or 14))
    row = RefreshToken(
        user_id=user_id,
        token_hash=hash_refresh_token(raw),
        expires_at=datetime.now(timezone.utc) + timedelta(days=days),
    )
    db.add(row)
    await db.flush()
    return raw, row


async def rotate_refresh_token(
    db: AsyncSession,
    *,
    raw_token: str,
    settings: Settings,
) -> tuple[UUID, str] | None:
    """
    Validate + revoke old refresh token, issue a new one.
    Returns (user_id, new_raw_token) or None if invalid.
    """
    token_hash = hash_refresh_token(raw_token)
    row = await db.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == token_hash)
    )
    now = datetime.now(timezone.utc)
    if row is None or row.revoked_at is not None:
        return None
    exp = row.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < now:
        row.revoked_at = now
        await db.flush()
        return None

    row.revoked_at = now
    user_id = row.user_id
    new_raw, _ = await issue_refresh_token(db, user_id=user_id, settings=settings)
    return user_id, new_raw


async def revoke_refresh_token(db: AsyncSession, *, raw_token: str) -> bool:
    token_hash = hash_refresh_token(raw_token)
    row = await db.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == token_hash)
    )
    if row is None:
        return False
    if row.revoked_at is None:
        row.revoked_at = datetime.now(timezone.utc)
        await db.flush()
    return True
