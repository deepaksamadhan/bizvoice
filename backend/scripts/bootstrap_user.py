#!/usr/bin/env python3
"""Create a first dashboard user + tenant membership (M2.6 / M3.3).

Default: allowlisted disposable DBs only. Never echoes the password after entry.

Examples:
  python scripts/bootstrap_user.py \\
    --db-name bizvoice_m2_dev \\
    --email owner@example.com \\
    --password 'ChooseALongPassword!' \\
    --tenant-id t_local \\
    --role owner \\
    --platform-admin

Live ``bizvoice`` requires BOTH:
  ALEMBIC_ALLOW_LIVE=1  and  BOOTSTRAP_ALLOW_LIVE=1
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine  # noqa: E402

from app.auth.passwords import hash_password, normalize_email  # noqa: E402
from app.auth.rbac import assign_user_system_role  # noqa: E402
from app.db.disposable_guard import (  # noqa: E402
    FORBIDDEN_DB_NAME,
    validate_disposable_db_name,
)
from app.db.models import Membership, Tenant, User  # noqa: E402

ALLOWED_ROLES = frozenset({"owner", "admin", "member"})


def _async_url(db_name: str) -> str:
    host = os.environ.get("PGHOST", "127.0.0.1")
    port = os.environ.get("PGPORT", "5433")
    user = os.environ.get("PGUSER", "bizvoice")
    password = os.environ.get("PGPASSWORD", "bizvoice")
    return f"postgresql+asyncpg://{user}:{password}@{host}:{port}/{db_name}"


def _validate_target(db_name: str) -> str:
    name = (db_name or "").strip()
    if name == FORBIDDEN_DB_NAME:
        if (
            os.environ.get("ALEMBIC_ALLOW_LIVE") == "1"
            and os.environ.get("BOOTSTRAP_ALLOW_LIVE") == "1"
        ):
            print(
                "[bootstrap] WARNING: targeting live database "
                f"{FORBIDDEN_DB_NAME!r} with dual allow flags",
                flush=True,
            )
            return name
        raise SystemExit(
            f"Refusing {FORBIDDEN_DB_NAME!r}. Use an allowlisted disposable "
            "(e.g. bizvoice_m2_dev), or set ALEMBIC_ALLOW_LIVE=1 and "
            "BOOTSTRAP_ALLOW_LIVE=1 after explicit approval."
        )
    return validate_disposable_db_name(name, allow_live=False)


async def _run(
    *,
    db_name: str,
    email: str,
    password: str,
    tenant_id: str,
    role: str,
    full_name: str | None,
    platform_admin: bool,
) -> None:
    eng = create_async_engine(_async_url(db_name), pool_pre_ping=True)
    Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)
    norm = normalize_email(email)

    async with Session() as session:
        tenant = await session.get(Tenant, tenant_id)
        if tenant is None:
            raise SystemExit(f"Tenant {tenant_id!r} not found in {db_name}")
        if tenant.status != "active":
            raise SystemExit(f"Tenant {tenant_id!r} is not active ({tenant.status})")

        existing = await session.scalar(select(User).where(User.email == norm))
        if existing is None:
            user = User(
                email=norm,
                password_hash=hash_password(password),
                full_name=full_name,
                status="active",
                is_platform_admin=platform_admin,
            )
            session.add(user)
            await session.flush()
            print(f"[bootstrap] created user email={norm} id={user.id}", flush=True)
        else:
            user = existing
            if user.status != "active":
                user.status = "active"
            # Do not silently rotate password on existing users.
            print(
                f"[bootstrap] user already exists email={norm} id={user.id} "
                "(password unchanged)",
                flush=True,
            )
        if platform_admin and not user.is_platform_admin:
            user.is_platform_admin = True
            print("[bootstrap] granted is_platform_admin=true", flush=True)

        membership = await session.scalar(
            select(Membership).where(
                Membership.user_id == user.id,
                Membership.tenant_id == tenant_id,
            )
        )
        if membership is None:
            session.add(
                Membership(user_id=user.id, tenant_id=tenant_id, role=role)
            )
            print(
                f"[bootstrap] linked membership tenant={tenant_id} role={role}",
                flush=True,
            )
        else:
            print(
                f"[bootstrap] membership already exists tenant={tenant_id} "
                f"role={membership.role} (unchanged)",
                flush=True,
            )

        await assign_user_system_role(
            session, user_id=user.id, tenant_id=tenant_id, role_name=role
        )
        await session.commit()

    await eng.dispose()
    print("[bootstrap] OK", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db-name", required=True, help="Target Postgres database name")
    parser.add_argument("--email", required=True)
    parser.add_argument("--password", required=True, help="Never logged after this process")
    parser.add_argument("--tenant-id", required=True)
    parser.add_argument("--role", default="owner", choices=sorted(ALLOWED_ROLES))
    parser.add_argument("--full-name", default=None)
    parser.add_argument(
        "--platform-admin",
        action="store_true",
        help="Grant users.is_platform_admin (BizVoice ops)",
    )
    args = parser.parse_args()

    db_name = _validate_target(args.db_name)
    if len(args.password) < 10:
        raise SystemExit("password must be at least 10 characters")

    asyncio.run(
        _run(
            db_name=db_name,
            email=args.email,
            password=args.password,
            tenant_id=args.tenant_id,
            role=args.role,
            full_name=args.full_name,
            platform_admin=bool(args.platform_admin),
        )
    )


if __name__ == "__main__":
    main()
