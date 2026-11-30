"""M17 IID as tenant config: Biz CRM preset via Integration Engine only."""

from __future__ import annotations

import asyncio

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.auth.passwords import hash_password
from app.auth.rbac import assign_user_system_role
from app.config import Settings, clear_settings_cache, get_settings
from app.db.disposable_guard import validate_disposable_db_name
from app.db.models import Membership, Tenant, User
from app.db.session import expected_alembic_head
from app.integrations.engine import KNOWN_ACTION_KEYS
from app.main import app
from app.security.rate_limit import reset_rate_limiter_for_tests
from tests.m1_disposable import (
    DB_M17_IID,
    alembic,
    async_url,
    live_bizvoice_untouched,
    psql_scalar,
    recreate_disposable_db,
)

TEST_JWT = "test-jwt-secret-m17-iid-not-prod!!"
PASSWORD = "IidPass99!"
ENC_KEY = "test-credentials-encryption-key-32b!!"
CRM_URL = "http://127.0.0.1:9"


@pytest.fixture(scope="module", autouse=True)
def _live_untouched():
    live_bizvoice_untouched()
    yield
    live_bizvoice_untouched()


@pytest.fixture(scope="module")
def iid_db():
    assert DB_M17_IID == "bizvoice_m17_iid"
    validate_disposable_db_name(DB_M17_IID, allow_live=False)
    recreate_disposable_db(DB_M17_IID)
    alembic("upgrade", "head", db_name=DB_M17_IID)
    return DB_M17_IID


def _seed(db_name: str) -> None:
    async def _run():
        eng = create_async_engine(async_url(db_name), pool_pre_ping=True)
        Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)
        async with Session() as session:
            await session.execute(
                text(
                    "TRUNCATE integration_action_logs, integration_actions, "
                    "integration_connections, user_roles, role_permissions, roles, "
                    "api_keys, memberships, users, "
                    "tenants, organizations RESTART IDENTITY CASCADE"
                )
            )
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
            for email, role in (
                ("owner@example.com", "owner"),
                ("member@example.com", "member"),
            ):
                user = User(
                    email=email,
                    password_hash=hash_password(PASSWORD),
                    status="active",
                )
                session.add(user)
                await session.flush()
                session.add(Membership(user_id=user.id, tenant_id="t_a", role=role))
                await assign_user_system_role(
                    session, user_id=user.id, tenant_id="t_a", role_name=role
                )
            await session.commit()
        await eng.dispose()

    asyncio.run(_run())


@pytest.fixture
def client(iid_db):
    _seed(iid_db)
    eng = create_async_engine(async_url(iid_db), pool_pre_ping=True)
    Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)

    async def _override_db():
        async with Session() as session:
            yield session

    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        jwt_secret=TEST_JWT,
        jwt_algorithm="HS256",
        jwt_access_token_minutes=15,
        api_key_pepper="test-pepper-m17-iid-ok!!",
        credentials_encryption_key=ENC_KEY,
        database_url=async_url(iid_db),
        app_env="test",
        crm_base_url="",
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

    reset_rate_limiter_for_tests()
    with TestClient(app, raise_server_exceptions=True) as c:
        yield c

    reset_rate_limiter_for_tests()
    app.dependency_overrides.clear()
    clear_settings_cache()
    asyncio.run(eng.dispose())


def _login(client: TestClient, email: str = "owner@example.com") -> str:
    r = client.post("/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "X-BizVoice-Tenant": "t_a"}


def test_head_is_0020(iid_db):
    assert expected_alembic_head() == "0027_whatsapp_bot_completion"
    assert psql_scalar(iid_db, "SELECT version_num FROM alembic_version;") == (
        "0027_whatsapp_bot_completion"
    )


def test_known_action_keys_expanded():
    assert {"whatsapp.message", "voice.call_completed"} <= KNOWN_ACTION_KEYS
    assert {"voice.customer_lookup", "crm.lead_sync"} <= KNOWN_ACTION_KEYS


def test_presets_list_and_catalog(client):
    token = _login(client)
    r = client.get("/v1/integrations/presets", headers=_auth(token))
    assert r.status_code == 200, r.text
    keys = [p["key"] for p in r.json()["items"]]
    assert "biz_crm" in keys
    cat = client.get("/v1/integrations/actions/catalog", headers=_auth(token))
    assert "voice.customer_lookup" in cat.json()["items"]
    assert "crm.lead_sync" in cat.json()["items"]


def test_apply_biz_crm_preset_creates_connection_and_actions(client):
    token = _login(client)
    r = client.post(
        "/v1/integrations/presets/biz-crm",
        headers=_auth(token),
        json={"base_url": CRM_URL, "auth_secret": "crm-service-token"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["created"] is True
    conn = body["connection"]
    assert conn["provider"] == "biz_crm"
    assert conn["has_auth_secret"] is True
    assert "auth_secret" not in conn
    by_key = {a["action_key"]: a for a in body["actions"]}
    assert (
        by_key["voice.call_completed"]["path"] == "/api/internal/voice/call-completed"
    )
    assert (
        by_key["voice.customer_lookup"]["path"]
        == "/api/internal/voice/customer-by-phone"
    )
    assert by_key["voice.customer_lookup"]["http_method"] == "GET"

    lst = client.get("/v1/integrations/connections", headers=_auth(token))
    assert lst.status_code == 200, lst.text
    items = lst.json()["items"]
    assert len(items) == 1 and items[0]["provider"] == "biz_crm"
    acts = client.get(
        f"/v1/integrations/connections/{items[0]['id']}/actions",
        headers=_auth(token),
    )
    assert acts.status_code == 200, acts.text
    keys = {a["action_key"] for a in acts.json()["items"]}
    assert {"voice.call_completed", "voice.customer_lookup"} <= keys


def test_apply_preset_is_idempotent_updates_base_url(client):
    token = _login(client)
    first = client.post(
        "/v1/integrations/presets/biz-crm",
        headers=_auth(token),
        json={"base_url": CRM_URL},
    )
    assert first.status_code == 200, first.text
    second = client.post(
        "/v1/integrations/presets/biz-crm",
        headers=_auth(token),
        json={"base_url": "http://127.0.0.1:19", "auth_secret": "tok2"},
    )
    assert second.status_code == 200, second.text
    assert second.json()["created"] is False
    assert second.json()["connection"]["base_url"] == "http://127.0.0.1:19"
    assert second.json()["connection"]["id"] == first.json()["connection"]["id"]
    lst = client.get("/v1/integrations/connections", headers=_auth(token))
    assert len(lst.json()["items"]) == 1
    assert len(second.json()["actions"]) == len(first.json()["actions"])


def test_member_cannot_apply_preset(client):
    member = _login(client, "member@example.com")
    r = client.post(
        "/v1/integrations/presets/biz-crm",
        headers=_auth(member),
        json={"base_url": CRM_URL},
    )
    assert r.status_code == 403, r.text
    read = client.get("/v1/integrations/presets", headers=_auth(member))
    assert read.status_code == 200, read.text


def test_dispatch_customer_lookup_uses_engine_without_fork(client):
    """Action key routes through Integration Engine (connection to :9 fails, logged)."""
    token = _login(client)
    client.post(
        "/v1/integrations/presets/biz-crm",
        headers=_auth(token),
        json={"base_url": CRM_URL},
    )
    r = client.post(
        "/v1/integrations/dispatch",
        headers=_auth(token),
        json={"action_key": "voice.customer_lookup", "payload": {"phone": "+911"}},
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] in {"failed", "success"}
    assert r.json()["connection_id"]
