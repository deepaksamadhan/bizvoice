"""M5 Integration Engine: schema, SSRF, connections/actions, dispatch + logs."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.auth.passwords import hash_password
from app.auth.rbac import assign_user_system_role
from app.config import Settings, clear_settings_cache, get_settings
from app.db.disposable_guard import validate_disposable_db_name
from app.db.models import IntegrationActionLog, Membership, Tenant, User
from app.db.session import expected_alembic_head
from app.integrations.ssrf import UnsafeIntegrationUrlError, validate_integration_url
from app.main import app
from tests.m1_disposable import (
    DB_M5_INTEGRATIONS,
    alembic,
    async_url,
    live_bizvoice_untouched,
    psql_scalar,
    recreate_disposable_db,
)

TEST_JWT = "test-jwt-secret-m5-integrations-not-prod!"
PASSWORD = "IntegrationsPass99!"
ENC_KEY = "test-credentials-encryption-key-32b!!"


@pytest.fixture(scope="module", autouse=True)
def _live_untouched():
    live_bizvoice_untouched()
    yield
    live_bizvoice_untouched()


@pytest.fixture(scope="module")
def integ_db():
    assert DB_M5_INTEGRATIONS == "bizvoice_m5_integrations"
    validate_disposable_db_name(DB_M5_INTEGRATIONS, allow_live=False)
    recreate_disposable_db(DB_M5_INTEGRATIONS)
    alembic("upgrade", "head", db_name=DB_M5_INTEGRATIONS)
    return DB_M5_INTEGRATIONS


def test_head_is_0009(integ_db):
    assert expected_alembic_head() == "0027_whatsapp_bot_completion"
    assert psql_scalar(integ_db, "SELECT version_num FROM alembic_version;") == (
        "0027_whatsapp_bot_completion"
    )


def test_integration_tables_exist(integ_db):
    for table in (
        "integration_connections",
        "integration_actions",
        "integration_action_logs",
    ):
        assert (
            psql_scalar(
                integ_db,
                f"SELECT to_regclass('public.{table}') IS NOT NULL;",
            )
            == "t"
        )
    assert (
        psql_scalar(
            integ_db,
            "SELECT code FROM permissions WHERE code = 'integrations.read';",
        )
        == "integrations.read"
    )


def test_ssrf_blocks_localhost():
    with pytest.raises(UnsafeIntegrationUrlError):
        validate_integration_url("http://localhost/hooks", allow_private=False)
    with pytest.raises(UnsafeIntegrationUrlError):
        validate_integration_url("http://127.0.0.1/hooks", allow_private=False)
    # Dev override
    assert validate_integration_url(
        "http://127.0.0.1/hooks", allow_private=True
    ).startswith("http://")


def _seed(db_name: str) -> None:
    async def _run():
        eng = create_async_engine(async_url(db_name), pool_pre_ping=True)
        Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)
        async with Session() as session:
            await session.execute(
                text(
                    "TRUNCATE integration_action_logs, integration_actions, "
                    "integration_connections, "
                    "user_roles, role_permissions, roles, "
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
            owner = User(
                email="owner@example.com",
                password_hash=hash_password(PASSWORD),
                status="active",
            )
            session.add(owner)
            await session.flush()
            session.add(Membership(user_id=owner.id, tenant_id="t_a", role="owner"))
            await assign_user_system_role(
                session, user_id=owner.id, tenant_id="t_a", role_name="owner"
            )
            await session.commit()
        await eng.dispose()

    asyncio.run(_run())


@pytest.fixture
def client(integ_db):
    _seed(integ_db)
    eng = create_async_engine(async_url(integ_db), pool_pre_ping=True)
    Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)

    async def _override_db():
        async with Session() as session:
            yield session

    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        jwt_secret=TEST_JWT,
        jwt_algorithm="HS256",
        jwt_access_token_minutes=15,
        api_key_pepper="test-pepper-m5-integ-ok!!",
        credentials_encryption_key=ENC_KEY,
        database_url=async_url(integ_db),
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

    with TestClient(app, raise_server_exceptions=True) as c:
        yield c

    app.dependency_overrides.clear()
    clear_settings_cache()
    asyncio.run(eng.dispose())


def _login(client: TestClient) -> str:
    r = client.post(
        "/v1/auth/login",
        json={"email": "owner@example.com", "password": PASSWORD},
    )
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "X-BizVoice-Tenant": "t_a"}


def test_create_connection_action_and_dispatch(client, integ_db):
    token = _login(client)
    # Private URL allowed in app_env=test
    created = client.post(
        "/v1/integrations/connections",
        headers=_auth(token),
        json={
            "name": "Local CRM",
            "base_url": "http://127.0.0.1:9999",
            "auth_type": "bearer",
            "auth_secret": "secret-token",
            "provider": "http_webhook",
        },
    )
    assert created.status_code == 200, created.text
    conn = created.json()
    assert conn["has_auth_secret"] is True
    assert "auth_secret" not in conn

    action = client.post(
        f"/v1/integrations/connections/{conn['id']}/actions",
        headers=_auth(token),
        json={
            "action_key": "whatsapp.message",
            "path": "/api/internal/whatsapp/message",
            "http_method": "POST",
        },
    )
    assert action.status_code == 200, action.text

    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.content = b'{"ok":true}'
    mock_response.text = '{"ok":true}'
    mock_response.json = MagicMock(return_value={"ok": True})

    mock_client = AsyncMock()
    mock_client.__aenter__.return_value = mock_client
    mock_client.__aexit__.return_value = None
    mock_client.request = AsyncMock(return_value=mock_response)

    with patch("app.integrations.engine.httpx.AsyncClient", return_value=mock_client):
        dispatched = client.post(
            "/v1/integrations/dispatch",
            headers=_auth(token),
            json={
                "action_key": "whatsapp.message",
                "payload": {"tenant_id": "t_a", "body": "hi"},
            },
        )
    assert dispatched.status_code == 200, dispatched.text
    body = dispatched.json()
    assert body["ok"] is True
    assert body["status"] == "success"
    mock_client.request.assert_awaited()
    call_kwargs = mock_client.request.await_args
    assert call_kwargs.args[0] == "POST"
    assert "whatsapp/message" in call_kwargs.args[1]
    assert call_kwargs.kwargs["headers"]["Authorization"] == "Bearer secret-token"

    logs = client.get("/v1/integrations/logs", headers=_auth(token))
    assert logs.status_code == 200, logs.text
    assert any(x["status"] == "success" for x in logs.json()["items"])


def test_dispatch_skipped_without_config(client, integ_db):
    token = _login(client)
    r = client.post(
        "/v1/integrations/dispatch",
        headers=_auth(token),
        json={"action_key": "voice.call_completed", "payload": {}},
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "skipped"

    async def _count():
        eng = create_async_engine(async_url(integ_db), pool_pre_ping=True)
        Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)
        async with Session() as session:
            rows = (
                await session.scalars(
                    select(IntegrationActionLog).where(
                        IntegrationActionLog.tenant_id == "t_a",
                        IntegrationActionLog.action_key == "voice.call_completed",
                    )
                )
            ).all()
            assert any(x.status == "skipped" for x in rows)
        await eng.dispose()

    asyncio.run(_count())


def test_catalog(client):
    token = _login(client)
    r = client.get("/v1/integrations/actions/catalog", headers=_auth(token))
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    assert "whatsapp.message" in items
    assert "voice.call_completed" in items
