"""M2.1: users / memberships / api_keys schema on disposable DB only.

Uses allowlisted ``bizvoice_m2_0003_auth``. Never touches ``bizvoice``.
No login, hashing, or API routes in this milestone.
"""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db.disposable_guard import validate_disposable_db_name
from app.db.models import ApiKey, Membership, User
from app.db.session import check_db_ready, expected_alembic_head
from tests.m1_disposable import (
    DB_0003_AUTH,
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
def auth_db():
    assert DB_0003_AUTH == "bizvoice_m2_0003_auth"
    validate_disposable_db_name(DB_0003_AUTH, allow_live=False)
    recreate_disposable_db(DB_0003_AUTH)
    alembic("upgrade", "head", db_name=DB_0003_AUTH)
    return DB_0003_AUTH


def test_head_includes_m2_auth_tables(auth_db):
    # Head advances with later milestones; M2 auth tables must still exist.
    assert expected_alembic_head() == "0027_whatsapp_bot_completion"
    assert psql_scalar(auth_db, "SELECT version_num FROM alembic_version;") == (
        "0027_whatsapp_bot_completion"
    )


def test_auth_tables_exist(auth_db):
    for table in ("users", "memberships", "api_keys"):
        assert (
            psql_scalar(
                auth_db,
                f"SELECT to_regclass('public.{table}') IS NOT NULL;",
            )
            == "t"
        )


def test_email_unique_and_membership_unique(auth_db):
    uid = str(uuid.uuid4())
    # need a tenant for membership FK
    assert (
        psql_ok(
            auth_db,
            """
            INSERT INTO tenants (id, name, status, voice_enabled, whatsapp_enabled)
            VALUES ('t_auth', 'Auth Tenant', 'active', true, true)
            ON CONFLICT (id) DO NOTHING;
            """,
        ).returncode
        == 0
    )
    assert (
        psql_ok(
            auth_db,
            f"""
            INSERT INTO users (id, email, password_hash, status)
            VALUES ('{uid}'::uuid, 'user@example.com', 'not-a-real-hash', 'active');
            """,
        ).returncode
        == 0
    )
    dup_email = psql_ok(
        auth_db,
        f"""
        INSERT INTO users (id, email, password_hash, status)
        VALUES ('{uuid.uuid4()}'::uuid, 'user@example.com', 'other', 'active');
        """,
    )
    assert dup_email.returncode != 0

    mid = str(uuid.uuid4())
    assert (
        psql_ok(
            auth_db,
            f"""
            INSERT INTO memberships (id, user_id, tenant_id, role)
            VALUES ('{mid}'::uuid, '{uid}'::uuid, 't_auth', 'owner');
            """,
        ).returncode
        == 0
    )
    dup_mem = psql_ok(
        auth_db,
        f"""
        INSERT INTO memberships (id, user_id, tenant_id, role)
        VALUES ('{uuid.uuid4()}'::uuid, '{uid}'::uuid, 't_auth', 'admin');
        """,
    )
    assert dup_mem.returncode != 0


def test_api_key_columns_and_indexes(auth_db):
    assert (
        psql_scalar(
            auth_db,
            "SELECT COUNT(*) FROM information_schema.columns "
            "WHERE table_name='api_keys' AND column_name='key_hash';",
        )
        == "1"
    )
    # No raw_key / secret column
    assert (
        psql_scalar(
            auth_db,
            "SELECT COUNT(*) FROM information_schema.columns "
            "WHERE table_name='api_keys' AND column_name IN "
            "('raw_key','secret','api_key','key_plaintext');",
        )
        == "0"
    )
    assert (
        psql_scalar(
            auth_db,
            "SELECT COUNT(*) FROM pg_indexes WHERE indexname='ix_api_keys_key_prefix';",
        )
        == "1"
    )
    assert (
        psql_scalar(
            auth_db,
            "SELECT COUNT(*) FROM pg_indexes WHERE indexname='ix_api_keys_tenant_id';",
        )
        == "1"
    )


def test_downgrade_removes_only_0003_objects(auth_db):
    alembic("downgrade", "0002_m1_tenant_hygiene", db_name=auth_db)
    assert psql_scalar(auth_db, "SELECT version_num FROM alembic_version;") == (
        "0002_m1_tenant_hygiene"
    )
    for table in ("users", "memberships", "api_keys"):
        assert (
            psql_scalar(
                auth_db,
                f"SELECT to_regclass('public.{table}') IS NULL;",
            )
            == "t"
        )
    # Prior M1 tables remain
    assert (
        psql_scalar(
            auth_db,
            "SELECT to_regclass('public.organizations') IS NOT NULL;",
        )
        == "t"
    )
    assert (
        psql_scalar(
            auth_db,
            "SELECT to_regclass('public.tenants') IS NOT NULL;",
        )
        == "t"
    )
    # Re-upgrade for subsequent tests / cleanliness
    alembic("upgrade", "head", db_name=auth_db)


@pytest.mark.asyncio
async def test_orm_insert_roundtrip(auth_db):
    recreate_disposable_db(auth_db)
    alembic("upgrade", "head", db_name=auth_db)
    # seed tenant
    assert (
        psql_ok(
            auth_db,
            """
            INSERT INTO tenants (id, name, status, voice_enabled, whatsapp_enabled)
            VALUES ('t_orm', 'ORM Tenant', 'active', true, true);
            """,
        ).returncode
        == 0
    )

    eng = create_async_engine(async_url(auth_db), pool_pre_ping=True)
    Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)
    try:
        head = await check_db_ready(bind=eng)
        assert head == "0027_whatsapp_bot_completion"

        async with Session() as session:
            user = User(
                email="orm@example.com",
                password_hash="placeholder-hash-only",
                full_name="ORM User",
                status="active",
            )
            session.add(user)
            await session.flush()
            mem = Membership(
                user_id=user.id, tenant_id="t_orm", role="member"
            )
            key = ApiKey(
                tenant_id="t_orm",
                name="test",
                key_prefix="bv_test_",
                key_hash="a" * 64,
                created_by_user_id=user.id,
            )
            session.add_all([mem, key])
            await session.commit()

            assert user.id is not None
            assert mem.role == "member"
            assert key.key_hash == "a" * 64
    finally:
        await eng.dispose()


def test_refuse_bizvoice_name():
    with pytest.raises(RuntimeError, match="normal development"):
        validate_disposable_db_name("bizvoice", allow_live=False)
