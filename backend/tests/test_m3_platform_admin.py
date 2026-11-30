"""M3.3 platform super-admin APIs on disposable ``bizvoice_m3_0004_rbac``."""

from __future__ import annotations

import asyncio

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.auth.passwords import hash_password
from app.config import Settings, clear_settings_cache, get_settings
from app.db.disposable_guard import validate_disposable_db_name
from app.db.models import Membership, Tenant, User
from app.main import app
from tests.m1_disposable import (
    DB_0004_RBAC,
    alembic,
    async_url,
    live_bizvoice_untouched,
    recreate_disposable_db,
)

TEST_JWT = "test-jwt-secret-m3-3-admin-not-prod-32b!!"
PASSWORD = "PlatformAdminPass99!"


@pytest.fixture(scope="module", autouse=True)
def _live_untouched():
    live_bizvoice_untouched()
    yield
    live_bizvoice_untouched()


@pytest.fixture(scope="module")
def admin_db():
    validate_disposable_db_name(DB_0004_RBAC, allow_live=False)
    recreate_disposable_db(DB_0004_RBAC)
    alembic("upgrade", "head", db_name=DB_0004_RBAC)
    return DB_0004_RBAC


def _seed(db_name: str) -> dict:
    async def _run():
        eng = create_async_engine(async_url(db_name), pool_pre_ping=True)
        Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)
        async with Session() as session:
            await session.execute(
                text(
                    "TRUNCATE user_roles, role_permissions, roles, permissions, "
                    "api_keys, memberships, users, "
                    "whatsapp_messages, whatsapp_conversations, whatsapp_accounts, "
                    "tenants, organizations RESTART IDENTITY CASCADE"
                )
            )
            # Re-seed permission catalog lost by truncate of permissions
            await session.commit()

        # Re-apply 0004 seed by upgrading from 0003 after truncate is messy —
        # insert catalog + tenants manually for this test.
        async with Session() as session:
            from app.auth.permissions_catalog import PERMISSION_CATALOG

            for code, description in PERMISSION_CATALOG:
                await session.execute(
                    text(
                        "INSERT INTO permissions (code, description) "
                        "VALUES (:c, :d) ON CONFLICT DO NOTHING"
                    ),
                    {"c": code, "d": description},
                )
            session.add_all(
                [
                    Tenant(
                        id="t_a",
                        name="A",
                        status="active",
                        voice_enabled=True,
                        whatsapp_enabled=True,
                    ),
                    Tenant(
                        id="t_b",
                        name="B",
                        status="active",
                        voice_enabled=True,
                        whatsapp_enabled=True,
                    ),
                ]
            )
            await session.flush()
            super_u = User(
                email="super@example.com",
                password_hash=hash_password(PASSWORD),
                full_name="Super",
                status="active",
                is_platform_admin=True,
            )
            plain = User(
                email="plain@example.com",
                password_hash=hash_password(PASSWORD),
                full_name="Plain",
                status="active",
                is_platform_admin=False,
            )
            session.add_all([super_u, plain])
            await session.flush()
            session.add(
                Membership(user_id=plain.id, tenant_id="t_a", role="owner")
            )
            await session.commit()
            ids = {"super_id": str(super_u.id), "plain_id": str(plain.id)}
        await eng.dispose()
        return ids

    return asyncio.run(_run())


@pytest.fixture
def client(admin_db):
    ids = _seed(admin_db)
    eng = create_async_engine(async_url(admin_db), pool_pre_ping=True)
    Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)

    async def _override_db():
        async with Session() as session:
            yield session

    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        jwt_secret=TEST_JWT,
        jwt_algorithm="HS256",
        jwt_access_token_minutes=15,
        database_url=async_url(admin_db),
    )

    def _override_settings():
        return settings

    from app import deps as app_deps
    from app.api import auth as auth_api
    from app.db import session as db_session

    clear_settings_cache()
    app.dependency_overrides[app_deps.get_db] = _override_db
    app.dependency_overrides[db_session.get_db] = _override_db
    app.dependency_overrides[get_settings] = _override_settings
    app.dependency_overrides[auth_api.get_settings] = _override_settings

    with TestClient(app, raise_server_exceptions=True) as c:
        c.ids = ids  # type: ignore[attr-defined]
        yield c

    app.dependency_overrides.clear()
    clear_settings_cache()
    asyncio.run(eng.dispose())


def _login(client, email: str) -> str:
    r = client.post(
        "/v1/auth/login",
        json={"email": email, "password": PASSWORD},
    )
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def test_admin_tenants_requires_auth(client):
    assert client.get("/v1/admin/tenants").status_code == 401


def test_plain_user_forbidden(client):
    token = _login(client, "plain@example.com")
    r = client.get(
        "/v1/admin/tenants",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 403


def test_super_lists_all_tenants(client):
    token = _login(client, "super@example.com")
    r = client.get(
        "/v1/admin/tenants",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 200
    ids = {i["id"] for i in r.json()["items"]}
    assert ids == {"t_a", "t_b"}


def test_super_can_suspend_tenant(client):
    token = _login(client, "super@example.com")
    r = client.patch(
        "/v1/admin/tenants/t_b",
        headers={"Authorization": f"Bearer {token}"},
        json={"status": "suspended"},
    )
    assert r.status_code == 200
    assert r.json()["status"] == "suspended"


def test_super_can_grant_platform_admin(client):
    token = _login(client, "super@example.com")
    r = client.post(
        f"/v1/admin/users/{client.ids['plain_id']}/platform-admin",
        headers={"Authorization": f"Bearer {token}"},
        json={"is_platform_admin": True},
    )
    assert r.status_code == 200
    assert r.json()["is_platform_admin"] is True

    # plain can now list tenants
    plain_token = _login(client, "plain@example.com")
    assert (
        client.get(
            "/v1/admin/tenants",
            headers={"Authorization": f"Bearer {plain_token}"},
        ).status_code
        == 200
    )


def test_me_includes_platform_admin_flag(client):
    token = _login(client, "super@example.com")
    r = client.get("/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert r.json()["is_platform_admin"] is True


def test_api_key_cannot_use_admin(client, admin_db):
    # Even with a forged-looking bearer that is an API key shape → 401 from get_current_user
    r = client.get(
        "/v1/admin/tenants",
        headers={
            "Authorization": "Bearer bv_live_deadbeef_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"
        },
    )
    assert r.status_code == 401
