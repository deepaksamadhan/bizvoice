"""Shared FastAPI dependencies (DB session, auth)."""

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.db.session import get_db as _get_db

# Re-export for convenience (implementation lives in app.auth.deps).
from app.auth.deps import (  # noqa: F401
    AuthContext,
    AuthenticatedUser,
    get_auth_context,
    get_auth_context_for_path_tenant,
    get_current_user,
    get_platform_admin,
)


def settings_dep() -> Settings:
    return get_settings()


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async for session in _get_db():
        yield session
