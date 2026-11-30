"""Read-only complete schema snapshot for M1 verification.

Does not modify the database. Point at any DB via ALEMBIC_DATABASE_URL
or DATABASE_URL / app settings.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any

_BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine


def _database_url() -> str:
    override = os.environ.get("ALEMBIC_DATABASE_URL", "").strip()
    if override:
        return override
    from app.config import get_settings

    return get_settings().database_url


async def snapshot(url: str | None = None) -> dict[str, Any]:
    engine = create_async_engine(url or _database_url(), pool_pre_ping=True)
    result: dict[str, Any] = {
        "database_url_host": None,
        "extensions": [],
        "tables": {},
        "alembic_version": None,
    }

    async with engine.connect() as conn:
        dbname = await conn.scalar(text("SELECT current_database()"))
        result["database"] = dbname

        exts = (
            await conn.execute(
                text(
                    "SELECT extname, extversion FROM pg_extension "
                    "WHERE extname NOT IN ('plpgsql') ORDER BY 1"
                )
            )
        ).fetchall()
        result["extensions"] = [{"name": e[0], "version": e[1]} for e in exts]

        tables = (
            await conn.execute(
                text(
                    "SELECT tablename FROM pg_tables "
                    "WHERE schemaname='public' ORDER BY 1"
                )
            )
        ).fetchall()

        for (tname,) in tables:
            cols = (
                await conn.execute(
                    text(
                        """
                        SELECT
                          column_name,
                          data_type,
                          udt_name,
                          character_maximum_length,
                          is_nullable,
                          column_default,
                          is_identity,
                          identity_generation
                        FROM information_schema.columns
                        WHERE table_schema='public' AND table_name=:t
                        ORDER BY ordinal_position
                        """
                    ),
                    {"t": tname},
                )
            ).fetchall()

            pks = (
                await conn.execute(
                    text(
                        """
                        SELECT kcu.column_name
                        FROM information_schema.table_constraints tc
                        JOIN information_schema.key_column_usage kcu
                          ON tc.constraint_name = kcu.constraint_name
                         AND tc.table_schema = kcu.table_schema
                        WHERE tc.table_schema='public'
                          AND tc.table_name=:t
                          AND tc.constraint_type='PRIMARY KEY'
                        ORDER BY kcu.ordinal_position
                        """
                    ),
                    {"t": tname},
                )
            ).fetchall()

            fks = (
                await conn.execute(
                    text(
                        """
                        SELECT
                          tc.constraint_name,
                          kcu.column_name,
                          ccu.table_name AS foreign_table,
                          ccu.column_name AS foreign_column
                        FROM information_schema.table_constraints AS tc
                        JOIN information_schema.key_column_usage AS kcu
                          ON tc.constraint_name = kcu.constraint_name
                         AND tc.table_schema = kcu.table_schema
                        JOIN information_schema.constraint_column_usage AS ccu
                          ON ccu.constraint_name = tc.constraint_name
                         AND ccu.table_schema = tc.table_schema
                        WHERE tc.constraint_type = 'FOREIGN KEY'
                          AND tc.table_schema='public'
                          AND tc.table_name=:t
                        ORDER BY 1, 2
                        """
                    ),
                    {"t": tname},
                )
            ).fetchall()

            uniques = (
                await conn.execute(
                    text(
                        """
                        SELECT tc.constraint_name, kcu.column_name
                        FROM information_schema.table_constraints tc
                        JOIN information_schema.key_column_usage kcu
                          ON tc.constraint_name = kcu.constraint_name
                         AND tc.table_schema = kcu.table_schema
                        WHERE tc.table_schema='public'
                          AND tc.table_name=:t
                          AND tc.constraint_type='UNIQUE'
                        ORDER BY 1, kcu.ordinal_position
                        """
                    ),
                    {"t": tname},
                )
            ).fetchall()

            checks = (
                await conn.execute(
                    text(
                        """
                        SELECT con.conname, pg_get_constraintdef(con.oid)
                        FROM pg_constraint con
                        JOIN pg_class rel ON rel.oid = con.conrelid
                        JOIN pg_namespace nsp ON nsp.oid = rel.relnamespace
                        WHERE nsp.nspname='public'
                          AND rel.relname=:t
                          AND con.contype='c'
                        ORDER BY 1
                        """
                    ),
                    {"t": tname},
                )
            ).fetchall()

            idxs = (
                await conn.execute(
                    text(
                        """
                        SELECT indexname, indexdef
                        FROM pg_indexes
                        WHERE schemaname='public' AND tablename=:t
                        ORDER BY 1
                        """
                    ),
                    {"t": tname},
                )
            ).fetchall()

            count = await conn.scalar(text(f'SELECT COUNT(*) FROM "{tname}"'))

            result["tables"][tname] = {
                "columns": [
                    {
                        "name": c[0],
                        "data_type": c[1],
                        "udt_name": c[2],
                        "max_length": c[3],
                        "nullable": c[4],
                        "default": c[5],
                        "is_identity": c[6],
                        "identity_generation": c[7],
                    }
                    for c in cols
                ],
                "primary_key": [p[0] for p in pks],
                "foreign_keys": [
                    {
                        "name": f[0],
                        "column": f[1],
                        "ref_table": f[2],
                        "ref_column": f[3],
                    }
                    for f in fks
                ],
                "unique_constraints": [
                    {"name": u[0], "column": u[1]} for u in uniques
                ],
                "check_constraints": [
                    {"name": ch[0], "definition": ch[1]} for ch in checks
                ],
                "indexes": [{"name": i[0], "definition": i[1]} for i in idxs],
                "row_count": count,
            }

        has = await conn.scalar(text("SELECT to_regclass('public.alembic_version')"))
        if has:
            result["alembic_version"] = await conn.scalar(
                text("SELECT version_num FROM alembic_version LIMIT 1")
            )

    await engine.dispose()
    return result


def normalize_for_compare(snap: dict[str, Any]) -> dict[str, Any]:
    """Drop row_count / alembic_version for structural comparison."""
    out = {
        "extensions": snap.get("extensions", []),
        "tables": {},
    }
    for tname, tdata in snap.get("tables", {}).items():
        if tname == "alembic_version":
            continue
        # Compare index names + whether unique; ignore exact CREATE INDEX text formatting
        indexes = sorted(
            [
                {
                    "name": i["name"],
                    "unique": " UNIQUE " in f" {i['definition'].upper()} ",
                }
                for i in tdata["indexes"]
            ],
            key=lambda x: x["name"],
        )
        out["tables"][tname] = {
            "columns": tdata["columns"],
            "primary_key": tdata["primary_key"],
            "foreign_keys": tdata["foreign_keys"],
            "unique_constraints": sorted(
                tdata["unique_constraints"], key=lambda x: (x["name"], x["column"])
            ),
            "check_constraints": tdata["check_constraints"],
            "indexes": indexes,
        }
    return out


if __name__ == "__main__":
    data = asyncio.run(snapshot())
    print(json.dumps(data, indent=2, default=str))
