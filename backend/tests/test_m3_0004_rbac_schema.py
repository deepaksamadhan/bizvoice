"""M3.2: RBAC schema on disposable ``bizvoice_m3_0004_rbac`` only.

No admin routes or require_permission in this milestone.
"""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.auth.passwords import hash_password
from app.auth.permissions_catalog import ALL_PERMISSION_CODES, PERMISSION_CATALOG
from app.db.disposable_guard import validate_disposable_db_name
from app.db.models import Membership, Permission, Role, RolePermission, Tenant, User, UserRole
from app.db.session import check_db_ready, expected_alembic_head
from tests.m1_disposable import (
    DB_0004_RBAC,
    alembic,
    async_url,
    live_bizvoice_untouched,
    psql_ok,
    psql_scalar,
    recreate_disposable_db,
)


@pytest.fixture(scope="module", autouse=True)
def _live_untouched():
    live_bizvoice_untouched()
    yield
    live_bizvoice_untouched()


@pytest.fixture(scope="module")
def rbac_db():
    assert DB_0004_RBAC == "bizvoice_m3_0004_rbac"
    validate_disposable_db_name(DB_0004_RBAC, allow_live=False)
    recreate_disposable_db(DB_0004_RBAC)
    alembic("upgrade", "head", db_name=DB_0004_RBAC)
    return DB_0004_RBAC


def test_head_is_0004(rbac_db):
    assert expected_alembic_head() == "0027_whatsapp_bot_completion"
    assert psql_scalar(rbac_db, "SELECT version_num FROM alembic_version;") == (
        "0027_whatsapp_bot_completion"
    )


def test_rbac_tables_exist(rbac_db):
    for table in (
        "permissions",
        "roles",
        "role_permissions",
        "user_roles",
    ):
        assert (
            psql_scalar(
                rbac_db,
                f"SELECT to_regclass('public.{table}') IS NOT NULL;",
            )
            == "t"
        )
    assert (
        psql_scalar(
            rbac_db,
            "SELECT COUNT(*) FROM information_schema.columns "
            "WHERE table_name='users' AND column_name='is_platform_admin';",
        )
        == "1"
    )


def test_permission_catalog_seeded(rbac_db):
    count = int(psql_scalar(rbac_db, "SELECT COUNT(*) FROM permissions;"))
    assert count == len(PERMISSION_CATALOG)
    for code, _ in PERMISSION_CATALOG:
        assert (
            psql_scalar(
                rbac_db,
                f"SELECT code FROM permissions WHERE code = '{code}';",
            )
            == code
        )


@pytest.mark.asyncio
async def test_orm_role_permission_roundtrip(rbac_db):
    from sqlalchemy import func, select

    eng = create_async_engine(async_url(rbac_db), pool_pre_ping=True)
    Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)
    async with Session() as session:
        session.add(
            Tenant(
                id="t_rbac",
                name="RBAC",
                status="active",
                voice_enabled=True,
                whatsapp_enabled=True,
            )
        )
        await session.flush()
        user = User(
            email="rbac@example.com",
            password_hash=hash_password("SchemaTestPass99!"),
            status="active",
            is_platform_admin=False,
        )
        session.add(user)
        await session.flush()
        session.add(Membership(user_id=user.id, tenant_id="t_rbac", role="owner"))
        owner_role = Role(tenant_id="t_rbac", name="owner", is_system=True)
        session.add(owner_role)
        await session.flush()
        for code in sorted(ALL_PERMISSION_CODES):
            session.add(RolePermission(role_id=owner_role.id, permission_code=code))
        session.add(
            UserRole(user_id=user.id, tenant_id="t_rbac", role_id=owner_role.id)
        )
        await session.commit()

        n = await session.scalar(select(func.count()).select_from(Permission))
        assert n == len(PERMISSION_CATALOG)
        ur = await session.scalar(
            select(UserRole).where(
                UserRole.user_id == user.id, UserRole.tenant_id == "t_rbac"
            )
        )
        assert ur is not None
        assert ur.role_id == owner_role.id
    await eng.dispose()


def test_upgrade_seeds_system_roles_when_tenant_exists_at_migrate():
    name = DB_0004_RBAC
    validate_disposable_db_name(name, allow_live=False)
    recreate_disposable_db(name)
    alembic("upgrade", "0003_m2_auth", db_name=name)
    uid = str(uuid.uuid4())
    assert (
        psql_ok(
            name,
            f"""
            INSERT INTO tenants (id, name, status, voice_enabled, whatsapp_enabled)
            VALUES ('t_seed', 'Seed', 'active', true, true);
            INSERT INTO users (id, email, password_hash, status)
            VALUES ('{uid}'::uuid, 'seed@example.com', 'x', 'active');
            INSERT INTO memberships (id, user_id, tenant_id, role)
            VALUES ('{uuid.uuid4()}'::uuid, '{uid}'::uuid, 't_seed', 'owner');
            """,
        ).returncode
        == 0
    )
    alembic("upgrade", "head", db_name=name)
    assert (
        psql_scalar(
            name,
            "SELECT COUNT(*) FROM roles WHERE tenant_id='t_seed' AND is_system;",
        )
        == "3"
    )
    assert (
        psql_scalar(
            name,
            "SELECT COUNT(*) FROM user_roles ur "
            "JOIN roles r ON r.id = ur.role_id "
            "WHERE ur.tenant_id='t_seed' AND r.name='owner';",
        )
        == "1"
    )
    owner_perm_count = int(
        psql_scalar(
            name,
            "SELECT COUNT(*) FROM role_permissions rp "
            "JOIN roles r ON r.id = rp.role_id "
            "WHERE r.tenant_id='t_seed' AND r.name='owner';",
        )
    )
    assert owner_perm_count == len(PERMISSION_CATALOG)


@pytest.mark.asyncio
async def test_check_db_ready_at_head(rbac_db):
    eng = create_async_engine(async_url(rbac_db), pool_pre_ping=True)
    head = await check_db_ready(bind=eng)
    assert head == "0027_whatsapp_bot_completion"
    await eng.dispose()
