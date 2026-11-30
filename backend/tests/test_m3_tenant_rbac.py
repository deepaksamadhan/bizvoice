"""M3.4 tenant RBAC APIs + require_permission on disposable DB."""

from __future__ import annotations

import asyncio

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.auth.passwords import hash_password
from app.auth.permissions_catalog import PERMISSION_CATALOG
from app.auth.rbac import assign_user_system_role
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

TEST_JWT = "test-jwt-secret-m3-4-rbac-not-prod-32b!!"
PASSWORD = "TenantRbacPass99!"


@pytest.fixture(scope="module", autouse=True)
def _live_untouched():
    live_bizvoice_untouched()
    yield
    live_bizvoice_untouched()


@pytest.fixture(scope="module")
def rbac_db():
    validate_disposable_db_name(DB_0004_RBAC, allow_live=False)
    recreate_disposable_db(DB_0004_RBAC)
    alembic("upgrade", "head", db_name=DB_0004_RBAC)
    return DB_0004_RBAC


def _seed(db_name: str) -> None:
    async def _run():
        eng = create_async_engine(async_url(db_name), pool_pre_ping=True)
        Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)
        async with Session() as session:
            await session.execute(
                text(
                    "TRUNCATE user_roles, role_permissions, roles, "
                    "api_keys, memberships, users, "
                    "whatsapp_messages, whatsapp_conversations, whatsapp_accounts, "
                    "tenants, organizations RESTART IDENTITY CASCADE"
                )
            )
            # keep permissions catalog
            await session.commit()

            session.add(
                Tenant(
                    id="t_a",
                    name="A",
                    status="active",
                    voice_enabled=True,
                    whatsapp_enabled=True,
                )
            )
            await session.flush()
            owner = User(
                email="owner@example.com",
                password_hash=hash_password(PASSWORD),
                status="active",
            )
            member = User(
                email="member@example.com",
                password_hash=hash_password(PASSWORD),
                status="active",
            )
            session.add_all([owner, member])
            await session.flush()
            session.add_all(
                [
                    Membership(user_id=owner.id, tenant_id="t_a", role="owner"),
                    Membership(user_id=member.id, tenant_id="t_a", role="member"),
                ]
            )
            await assign_user_system_role(
                session, user_id=owner.id, tenant_id="t_a", role_name="owner"
            )
            await assign_user_system_role(
                session, user_id=member.id, tenant_id="t_a", role_name="member"
            )
            await session.commit()
        await eng.dispose()

    asyncio.run(_run())


@pytest.fixture
def client(rbac_db):
    _seed(rbac_db)
    eng = create_async_engine(async_url(rbac_db), pool_pre_ping=True)
    Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)

    async def _override_db():
        async with Session() as session:
            yield session

    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        jwt_secret=TEST_JWT,
        jwt_algorithm="HS256",
        jwt_access_token_minutes=15,
        api_key_pepper="test-pepper-m3-4-rbac-ok!!",
        database_url=async_url(rbac_db),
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


def test_owner_lists_permission_catalog(client):
    token = _login(client, "owner@example.com")
    r = client.get(
        "/v1/tenants/t_a/permissions",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 200
    assert len(r.json()["items"]) == len(PERMISSION_CATALOG)


def test_member_denied_roles_write(client):
    token = _login(client, "member@example.com")
    r = client.post(
        "/v1/tenants/t_a/roles",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": "custom"},
    )
    assert r.status_code == 403


def test_member_denied_api_keys(client):
    token = _login(client, "member@example.com")
    r = client.post(
        "/v1/tenants/t_a/api-keys",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": "nope"},
    )
    assert r.status_code == 403


def test_owner_custom_role_and_assign_permission(client):
    token = _login(client, "owner@example.com")
    created = client.post(
        "/v1/tenants/t_a/roles",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": "support"},
    )
    assert created.status_code == 200, created.text
    role_id = created.json()["id"]

    put = client.put(
        f"/v1/tenants/t_a/roles/{role_id}/permissions",
        headers={"Authorization": f"Bearer {token}"},
        json={"permission_codes": ["whatsapp.read", "tenants.read"]},
    )
    assert put.status_code == 200
    assert set(put.json()["permission_codes"]) == {"whatsapp.read", "tenants.read"}

    # system role permissions cannot be changed
    roles = client.get(
        "/v1/tenants/t_a/roles",
        headers={"Authorization": f"Bearer {token}"},
    ).json()["items"]
    owner_role = next(r for r in roles if r["name"] == "owner" and r["is_system"])
    denied = client.put(
        f"/v1/tenants/t_a/roles/{owner_role['id']}/permissions",
        headers={"Authorization": f"Bearer {token}"},
        json={"permission_codes": ["tenants.read"]},
    )
    assert denied.status_code == 403


def test_owner_lists_members_and_can_reassign(client):
    token = _login(client, "owner@example.com")
    members = client.get(
        "/v1/tenants/t_a/members",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert members.status_code == 200
    items = members.json()["items"]
    assert {i["email"] for i in items} == {"owner@example.com", "member@example.com"}

    member = next(i for i in items if i["email"] == "member@example.com")
    support = client.post(
        "/v1/tenants/t_a/roles",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": "desk"},
    )
    assert support.status_code == 200, support.text
    r = client.put(
        f"/v1/tenants/t_a/members/{member['user_id']}/roles",
        headers={"Authorization": f"Bearer {token}"},
        json={"role_ids": [support.json()["id"]]},
    )
    assert r.status_code == 200, r.text


def test_api_key_cannot_manage_roles(client):
    token = _login(client, "owner@example.com")
    key = client.post(
        "/v1/tenants/t_a/api-keys",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": "machine"},
    )
    assert key.status_code == 200, key.text
    raw = key.json()["api_key"]
    r = client.get(
        "/v1/tenants/t_a/roles",
        headers={"Authorization": f"Bearer {raw}"},
    )
    assert r.status_code == 403
