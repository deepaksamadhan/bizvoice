"""Async engine + session factory from DATABASE_URL.

Schema ownership: Alembic only. This module must not create/drop/alter tables.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import get_settings

settings = get_settings()

engine = create_async_engine(
    settings.database_url,
    pool_pre_ping=True,
    echo=False,
)

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)

BACKEND_ROOT = Path(__file__).resolve().parents[2]

REQUIRED_TABLES: tuple[str, ...] = (
    "alembic_version",
    "organizations",
    "tenants",
    "whatsapp_accounts",
    "whatsapp_conversations",
    "whatsapp_messages",
    "users",
    "memberships",
    "api_keys",
    "permissions",
    "roles",
    "role_permissions",
    "user_roles",
)


class DatabaseNotReadyError(RuntimeError):
    """Raised when the database schema is missing or not at the expected Alembic head."""


def expected_alembic_head() -> str:
    """Return the single Alembic head revision id from this repo's script directory."""
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    script = ScriptDirectory.from_config(cfg)
    heads = script.get_heads()
    if len(heads) != 1:
        raise DatabaseNotReadyError(
            f"Expected exactly one Alembic head, found {heads!r}"
        )
    return heads[0]


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        yield session


async def check_db_ready(*, bind=None) -> str:
    """Non-mutating readiness check. Raises DatabaseNotReadyError if not migratable-ready.

    Verifies:
    - DB is reachable
    - ``alembic_version`` exists and has a revision
    - Current revision equals Alembic head
    - Required application tables exist

    Does not create, alter, or drop schema objects.
    Returns the verified head revision string.

    ``bind`` may be an AsyncEngine (tests / disposable DBs); defaults to app engine.
    """
    head = expected_alembic_head()
    eng = bind if bind is not None else engine

    async with eng.connect() as conn:
        # alembic_version present?
        has_alembic = await conn.scalar(
            text("SELECT to_regclass('public.alembic_version') IS NOT NULL")
        )
        if not has_alembic:
            raise DatabaseNotReadyError(
                "Missing public.alembic_version — database is not Alembic-managed. "
                "Apply migrations on an allowlisted disposable DB, or run the "
                "separately approved live stamp/upgrade ops step. "
                f"Expected head={head}."
            )

        current = await conn.scalar(text("SELECT version_num FROM alembic_version LIMIT 1"))
        if not current:
            raise DatabaseNotReadyError(
                "alembic_version exists but has no revision row. "
                f"Expected head={head}."
            )
        if current != head:
            raise DatabaseNotReadyError(
                f"Database revision {current!r} is not at Alembic head {head!r}. "
                "Refuse to treat an unmigrated or partially migrated DB as ready."
            )

        missing: list[str] = []
        for table in REQUIRED_TABLES:
            # table names are fixed constants — not user input
            exists = await conn.scalar(
                text(f"SELECT to_regclass('public.{table}') IS NOT NULL")
            )
            if not exists:
                missing.append(table)
        if missing:
            raise DatabaseNotReadyError(
                f"Missing required tables: {missing}. Expected head={head}."
            )

    return head
