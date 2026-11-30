"""Alembic environment — async SQLAlchemy + BizVoice models.

Migrations require ALEMBIC_DATABASE_URL pointing at an allowlisted disposable DB.
The normal development database name `bizvoice` is rejected unless ALEMBIC_ALLOW_LIVE=1.
"""

from __future__ import annotations

import asyncio
import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from app.config import get_settings
from app.db.base import Base
from app.db.disposable_guard import (
    FORBIDDEN_DB_NAME,
    validate_alembic_target_url,
)

# Ensure all models are registered on Base.metadata before autogenerate/upgrade
from app.db import models  # noqa: F401

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def get_database_url(*, for_migration: bool = False) -> str:
    """Prefer ALEMBIC_DATABASE_URL (disposable DBs), else app Settings.

    Migrations refuse the default .env DATABASE_URL unless ALEMBIC_ALLOW_LIVE=1,
    so a bare `alembic upgrade` cannot hit the normal bizvoice DB by accident.
    """
    allow_live = os.environ.get("ALEMBIC_ALLOW_LIVE") == "1"
    override = os.environ.get("ALEMBIC_DATABASE_URL", "").strip()

    if override:
        if "…" in override or override.endswith("://…/") or "/…/" in override:
            raise RuntimeError(
                "ALEMBIC_DATABASE_URL still contains a placeholder (…). "
                "Use a real URL, e.g. postgresql+asyncpg://bizvoice:bizvoice@"
                "127.0.0.1:5433/bizvoice_m1_0002_fresh"
            )
        if for_migration:
            validate_alembic_target_url(override, allow_live=allow_live)
        return override

    if for_migration and not allow_live:
        raise RuntimeError(
            "Refusing migrations against default DATABASE_URL. "
            "Set ALEMBIC_DATABASE_URL to an allowlisted disposable database on "
            f"port 5433 (never {FORBIDDEN_DB_NAME!r}), "
            "or set ALEMBIC_ALLOW_LIVE=1 only after backup + explicit approval."
        )

    url = get_settings().database_url
    if for_migration:
        # Ops override path: still print/validate; may allow live name only with flag.
        validate_alembic_target_url(url, allow_live=allow_live)
    return url


def run_migrations_offline() -> None:
    url = get_database_url(for_migration=True)
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        compare_server_default=True,
    )

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    configuration = config.get_section(config.config_ini_section) or {}
    configuration["sqlalchemy.url"] = get_database_url(for_migration=True)

    connectable = async_engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
