"""M2.4 API-key auth tests on disposable ``bizvoice_m2_0004_keys`` only."""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.auth.api_keys import hash_api_key
from app.auth.passwords import hash_password
from app.config import Settings, clear_settings_cache, get_settings
from app.db.disposable_guard import validate_disposable_db_name
from app.db.models import ApiKey, Membership, Tenant, User, WhatsAppAccount, WhatsAppConversation
from app.main import app
from tests.m1_disposable import (
    DB_0004_KEYS,
    alembic,
    async_url,
    live_bizvoice_untouched,
    recreate_disposable_db,
)

TEST_JWT = "test-jwt-secret-m2-4-keys-not-prod-32b!!!"
TEST_PEPPER = "test-api-key-pepper-m2-4-ok!!"
TENANT_HDR = "X-BizVoice-Tenant"


@pytest.fixture(scope="module", autouse=True)
def _live_untouched():
    live_bizvoice_untouched()
    yield
    live_bizvoice_untouched()


@pytest.fixture(scope="module")
def keys_db():
    assert DB_0004_KEYS == "bizvoice_m2_0004_keys"
    validate_disposable_db_name(DB_0004_KEYS, allow_live=False)
    recreate_disposable_db(DB_0004_KEYS)
    alembic("upgrade", "head", db_name=DB_0004_KEYS)
    return DB_0004_KEYS


@pytest.fixture
def key_settings(keys_db):
    clear_settings_cache()
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        jwt_secret=TEST_JWT,
        jwt_algorithm="HS256",
        jwt_access_token_minutes=15,
        api_key_pepper=TEST_PEPPER,
        database_url=async_url(keys_db),
        whatsapp_access_token="test-token",
        whatsapp_phone_number_id="1393682180505778",
        whatsapp_graph_version="v25.0",
    )


def _seed(keys_db: str, password: str) -> dict:
    async def _run():
        eng = create_async_engine(async_url(keys_db), pool_pre_ping=True)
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
                ]
            )
            await session.flush()

            owner = User(
                email="owner@example.com",
                password_hash=hash_password(password),
                full_name="Owner",
                status="active",
            )
            member = User(
                email="member@example.com",
                password_hash=hash_password(password),
                full_name="Member",
                status="active",
            )
            session.add_all([owner, member])
            await session.flush()

            session.add_all(
                [
                    Membership(user_id=owner.id, tenant_id="t_a", role="owner"),
                    Membership(user_id=member.id, tenant_id="t_a", role="member"),
                    Membership(user_id=owner.id, tenant_id="t_b", role="admin"),
                ]
            )

            acct_a = WhatsAppAccount(
                tenant_id="t_a",
                phone_number_id="phone_a",
                access_token="acct-a-token",
                is_active=True,
            )
            acct_b = WhatsAppAccount(
                tenant_id="t_b",
                phone_number_id="phone_b",
                access_token="acct-b-token",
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
                "owner_id": str(owner.id),
                "member_id": str(member.id),
                "conv_a": str(conv_a.id),
                "conv_b": str(conv_b.id),
            }
        await eng.dispose()
        return ids

    return asyncio.run(_run())


@pytest.fixture
def client(keys_db, key_settings):
    password = "CorrectHorseBattery!"
    ids = _seed(keys_db, password)

    eng = create_async_engine(async_url(keys_db), pool_pre_ping=True)
    Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)

    async def _override_db():
        async with Session() as session:
            yield session

    def _override_settings():
        return key_settings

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
        c.settings = key_settings  # type: ignore[attr-defined]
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


def _create_key(client, token: str, tenant_id: str = "t_a", name: str = "ci") -> dict:
    r = client.post(
        f"/v1/tenants/{tenant_id}/api-keys",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": name},
    )
    assert r.status_code == 200, r.text
    return r.json()


def test_create_key_returns_raw_once_stores_hash(client, keys_db):
    token = _login(client, "owner@example.com")
    body = _create_key(client, token)
    raw = body["api_key"]
    assert raw.startswith("bv_live_")
    assert body["key_prefix"] in raw
    assert "key_hash" not in body

    async def _check():
        eng = create_async_engine(async_url(keys_db), pool_pre_ping=True)
        Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)
        async with Session() as session:
            row = await session.scalar(
                select(ApiKey).where(ApiKey.id == uuid.UUID(body["id"]))
            )
            assert row is not None
            assert row.key_hash != raw
            assert row.key_hash == hash_api_key(raw, client.settings)
            assert row.key_prefix == body["key_prefix"]
        await eng.dispose()

    asyncio.run(_check())


def test_member_cannot_create_key(client):
    token = _login(client, "member@example.com")
    r = client.post(
        "/v1/tenants/t_a/api-keys",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": "nope"},
    )
    assert r.status_code == 403


def test_list_never_leaks_raw_or_hash(client):
    token = _login(client, "owner@example.com")
    created = _create_key(client, token, name="list-me")
    r = client.get(
        "/v1/tenants/t_a/api-keys",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 200
    items = r.json()["items"]
    assert any(i["id"] == created["id"] for i in items)
    for i in items:
        assert "api_key" not in i
        assert "key_hash" not in i
        assert "key_prefix" in i


def test_api_key_auth_conversations_own_tenant(client):
    token = _login(client, "owner@example.com")
    raw = _create_key(client, token)["api_key"]

    r = client.get(
        "/v1/conversations",
        headers={"Authorization": f"Bearer {raw}"},
    )
    assert r.status_code == 200
    items = r.json()["items"]
    assert len(items) == 1
    assert items[0]["tenant_id"] == "t_a"


def test_api_key_cannot_access_other_tenant(client):
    token = _login(client, "owner@example.com")
    raw = _create_key(client, token, tenant_id="t_a")["api_key"]

    r = client.get(
        "/v1/tenants/t_b",
        headers={"Authorization": f"Bearer {raw}"},
    )
    assert r.status_code == 403

    r2 = client.get(
        "/v1/conversations",
        headers={
            "Authorization": f"Bearer {raw}",
            TENANT_HDR: "t_b",
        },
    )
    assert r2.status_code == 403


def test_wrong_key_401(client):
    r = client.get(
        "/v1/conversations",
        headers={"Authorization": "Bearer bv_live_deadbeef_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"},
    )
    assert r.status_code == 401


def test_revoked_key_401(client):
    token = _login(client, "owner@example.com")
    created = _create_key(client, token, name="revoke-me")
    raw = created["api_key"]

    rev = client.post(
        f"/v1/tenants/t_a/api-keys/{created['id']}/revoke",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert rev.status_code == 200
    assert rev.json()["revoked_at"] is not None

    r = client.get(
        "/v1/tenants/t_a",
        headers={"Authorization": f"Bearer {raw}"},
    )
    assert r.status_code == 401


def test_expired_key_401(client, keys_db, key_settings):
    token = _login(client, "owner@example.com")
    past = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    r = client.post(
        "/v1/tenants/t_a/api-keys",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": "expired", "expires_at": past},
    )
    assert r.status_code == 200
    raw = r.json()["api_key"]

    denied = client.get(
        "/v1/tenants/t_a",
        headers={"Authorization": f"Bearer {raw}"},
    )
    assert denied.status_code == 401


def test_api_key_cannot_manage_keys(client):
    token = _login(client, "owner@example.com")
    raw = _create_key(client, token)["api_key"]
    r = client.post(
        "/v1/tenants/t_a/api-keys",
        headers={"Authorization": f"Bearer {raw}"},
        json={"name": "nested"},
    )
    assert r.status_code == 403


def test_x_api_key_header_works(client):
    token = _login(client, "owner@example.com")
    raw = _create_key(client, token)["api_key"]
    r = client.get(
        "/v1/tenants/t_a",
        headers={"X-Api-Key": raw},
    )
    assert r.status_code == 200
    assert r.json()["id"] == "t_a"
    assert r.json()["role"] is None


def test_whatsapp_send_requires_auth(client):
    r = client.post(
        "/v1/whatsapp/messages",
        json={"type": "template", "to": "916307363671", "template_name": "hello_world"},
    )
    assert r.status_code == 401


def test_whatsapp_send_with_api_key_uses_tenant_account(client):
    token = _login(client, "owner@example.com")
    raw = _create_key(client, token)["api_key"]

    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.content = b'{"messages":[{"id":"wamid.test"}]}'
    mock_response.json.return_value = {"messages": [{"id": "wamid.test"}]}

    mock_client = AsyncMock()
    mock_client.__aenter__.return_value = mock_client
    mock_client.__aexit__.return_value = None
    mock_client.post = AsyncMock(return_value=mock_response)

    with patch(
        "app.integrations.whatsapp_client.httpx.AsyncClient",
        return_value=mock_client,
    ):
        response = client.post(
            "/v1/whatsapp/messages",
            headers={"Authorization": f"Bearer {raw}"},
            json={
                "type": "template",
                "to": "916307363671",
                "template_name": "hello_world",
                "language_code": "en_US",
            },
        )

    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["tenant_id"] == "t_a"
    assert body["credential_source"] == "account"
    call_args = mock_client.post.call_args
    assert "phone_a/messages" in call_args.args[0]
    assert call_args.kwargs["headers"]["Authorization"] == "Bearer acct-a-token"
