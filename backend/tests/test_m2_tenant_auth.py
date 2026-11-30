"""M2.3 tenant AuthContext tests on disposable ``bizvoice_m2_0003_authz`` only."""

from __future__ import annotations

import asyncio
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.auth.passwords import hash_password
from app.config import Settings, clear_settings_cache, get_settings
from app.db.disposable_guard import validate_disposable_db_name
from app.db.models import Membership, Tenant, User, WhatsAppAccount, WhatsAppConversation
from app.main import app
from tests.m1_disposable import (
    DB_0003_AUTHZ,
    alembic,
    async_url,
    live_bizvoice_untouched,
    recreate_disposable_db,
)

TEST_JWT = "test-jwt-secret-m2-3-authz-not-prod-32b!!"
TENANT_HDR = "X-BizVoice-Tenant"


@pytest.fixture(scope="module", autouse=True)
def _live_untouched():
    live_bizvoice_untouched()
    yield
    live_bizvoice_untouched()


@pytest.fixture(scope="module")
def authz_db():
    assert DB_0003_AUTHZ == "bizvoice_m2_0003_authz"
    validate_disposable_db_name(DB_0003_AUTHZ, allow_live=False)
    recreate_disposable_db(DB_0003_AUTHZ)
    alembic("upgrade", "head", db_name=DB_0003_AUTHZ)
    return DB_0003_AUTHZ


@pytest.fixture
def auth_settings(authz_db):
    clear_settings_cache()
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        jwt_secret=TEST_JWT,
        jwt_algorithm="HS256",
        jwt_access_token_minutes=15,
        database_url=async_url(authz_db),
    )


def _seed(authz_db: str, password: str) -> dict:
    async def _run():
        eng = create_async_engine(async_url(authz_db), pool_pre_ping=True)
        Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)
        async with Session() as session:
            await session.execute(
                text(
                    "TRUNCATE api_keys, memberships, users, "
                    "whatsapp_messages, whatsapp_conversations, whatsapp_accounts, "
                    "tenants, organizations RESTART IDENTITY CASCADE"
                )
            )
            await session.commit()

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
                    Tenant(
                        id="t_dead",
                        name="Dead",
                        status="suspended",
                        voice_enabled=True,
                        whatsapp_enabled=True,
                    ),
                ]
            )
            await session.flush()

            user_a = User(
                email="usera@example.com",
                password_hash=hash_password(password),
                full_name="User A",
                status="active",
            )
            user_b = User(
                email="userb@example.com",
                password_hash=hash_password(password),
                full_name="User B",
                status="active",
            )
            session.add_all([user_a, user_b])
            await session.flush()

            session.add_all(
                [
                    Membership(user_id=user_a.id, tenant_id="t_a", role="owner"),
                    Membership(user_id=user_a.id, tenant_id="t_dead", role="member"),
                    Membership(user_id=user_b.id, tenant_id="t_b", role="admin"),
                    Membership(user_id=user_b.id, tenant_id="t_a", role="member"),
                ]
            )

            acct_a = WhatsAppAccount(
                tenant_id="t_a",
                phone_number_id="phone_a",
                is_active=True,
            )
            acct_b = WhatsAppAccount(
                tenant_id="t_b",
                phone_number_id="phone_b",
                is_active=True,
            )
            session.add_all([acct_a, acct_b])
            await session.flush()

            conv_a = WhatsAppConversation(
                tenant_id="t_a",
                account_id=acct_a.id,
                customer_phone="15550001",
                status="open",
            )
            conv_b = WhatsAppConversation(
                tenant_id="t_b",
                account_id=acct_b.id,
                customer_phone="15550002",
                status="open",
            )
            session.add_all([conv_a, conv_b])
            await session.commit()
            ids = {
                "conv_a": str(conv_a.id),
                "conv_b": str(conv_b.id),
            }
        await eng.dispose()
        return ids

    return asyncio.run(_run())


@pytest.fixture
def client(authz_db, auth_settings):
    password = "CorrectHorseBattery!"
    ids = _seed(authz_db, password)

    eng = create_async_engine(async_url(authz_db), pool_pre_ping=True)
    Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)

    async def _override_db():
        async with Session() as session:
            yield session

    def _override_settings():
        return auth_settings

    from app import deps as app_deps
    from app.api import auth as auth_api
    from app.db import session as db_session

    app.dependency_overrides[app_deps.get_db] = _override_db
    app.dependency_overrides[db_session.get_db] = _override_db
    app.dependency_overrides[get_settings] = _override_settings
    app.dependency_overrides[auth_api.get_settings] = _override_settings

    with TestClient(app, raise_server_exceptions=True) as c:
        c.password = password  # type: ignore[attr-defined]
        c.ids = ids  # type: ignore[attr-defined]
        yield c

    app.dependency_overrides.clear()
    clear_settings_cache()
    asyncio.run(eng.dispose())


def _login(client, email: str) -> str:
    r = client.post(
        "/v1/auth/login",
        json={"email": email, "password": client.password},
    )
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def test_tenants_unauthenticated_401(client):
    assert client.get("/v1/tenants").status_code == 401


def test_conversations_unauthenticated_401(client):
    assert client.get("/v1/conversations").status_code == 401


def test_list_tenants_only_own_active(client):
    token = _login(client, "usera@example.com")
    r = client.get("/v1/tenants", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    ids = {i["id"] for i in r.json()["items"]}
    assert ids == {"t_a"}  # t_dead suspended excluded; t_b not a member as owner-only wait — user_a only has t_a and t_dead
    assert "t_b" not in ids
    assert "t_dead" not in ids


def test_member_can_access_own_tenant(client):
    token = _login(client, "usera@example.com")
    r = client.get(
        "/v1/tenants/t_a",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 200
    assert r.json()["id"] == "t_a"
    assert r.json()["role"] == "owner"


def test_cannot_access_other_tenant(client):
    token = _login(client, "usera@example.com")
    r = client.get(
        "/v1/tenants/t_b",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 403


def test_inactive_tenant_403(client):
    token = _login(client, "usera@example.com")
    r = client.get(
        "/v1/tenants/t_dead",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 403


def test_conversations_own_tenant(client):
    token = _login(client, "usera@example.com")
    r = client.get(
        "/v1/conversations",
        headers={
            "Authorization": f"Bearer {token}",
            TENANT_HDR: "t_a",
        },
    )
    assert r.status_code == 200
    items = r.json()["items"]
    assert len(items) == 1
    assert items[0]["tenant_id"] == "t_a"


def test_conversations_wrong_tenant_header_403(client):
    token = _login(client, "usera@example.com")
    r = client.get(
        "/v1/conversations",
        headers={
            "Authorization": f"Bearer {token}",
            TENANT_HDR: "t_b",
        },
    )
    assert r.status_code == 403


def test_cross_tenant_conversation_404(client):
    token = _login(client, "usera@example.com")
    r = client.get(
        f"/v1/conversations/{client.ids['conv_b']}/messages",
        headers={
            "Authorization": f"Bearer {token}",
            TENANT_HDR: "t_a",
        },
    )
    assert r.status_code == 404


def test_member_readonly_cannot_create_whatsapp(client):
    token = _login(client, "userb@example.com")  # member on t_a
    r = client.post(
        "/v1/tenants/t_a/whatsapp-accounts",
        headers={"Authorization": f"Bearer {token}"},
        json={"phone_number_id": "new_phone"},
    )
    assert r.status_code == 403


def test_create_tenant_atomic_owner(client):
    token = _login(client, "usera@example.com")
    tid = f"t_new_{uuid.uuid4().hex[:8]}"
    r = client.post(
        "/v1/tenants",
        headers={"Authorization": f"Bearer {token}"},
        json={"id": tid, "name": "New Tenant"},
    )
    assert r.status_code == 200
    assert r.json()["role"] == "owner"
    listed = client.get(
        "/v1/tenants",
        headers={"Authorization": f"Bearer {token}"},
    ).json()["items"]
    assert any(i["id"] == tid and i["role"] == "owner" for i in listed)
