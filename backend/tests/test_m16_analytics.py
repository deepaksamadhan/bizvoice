"""M16 Analytics: analytics.read gate + module summary counts."""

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
from app.main import app
from app.security.rate_limit import reset_rate_limiter_for_tests
from tests.m1_disposable import (
    DB_M16_ANALYTICS,
    alembic,
    async_url,
    live_bizvoice_untouched,
    psql_scalar,
    recreate_disposable_db,
)

TEST_JWT = "test-jwt-secret-m16-analytics-not-prod!"
PASSWORD = "AnalyticsPass99!"


@pytest.fixture(scope="module", autouse=True)
def _live_untouched():
    live_bizvoice_untouched()
    yield
    live_bizvoice_untouched()


@pytest.fixture(scope="module")
def analytics_db():
    assert DB_M16_ANALYTICS == "bizvoice_m16_analytics"
    validate_disposable_db_name(DB_M16_ANALYTICS, allow_live=False)
    recreate_disposable_db(DB_M16_ANALYTICS)
    alembic("upgrade", "head", db_name=DB_M16_ANALYTICS)
    return DB_M16_ANALYTICS


def _seed(db_name: str) -> None:
    async def _run():
        eng = create_async_engine(async_url(db_name), pool_pre_ping=True)
        Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)
        async with Session() as session:
            await session.execute(
                text(
                    "TRUNCATE workflows, support_ticket_events, support_tickets, "
                    "contacts, user_roles, role_permissions, roles, "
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
def client(analytics_db):
    _seed(analytics_db)
    eng = create_async_engine(async_url(analytics_db), pool_pre_ping=True)
    Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)

    async def _override_db():
        async with Session() as session:
            yield session

    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        jwt_secret=TEST_JWT,
        jwt_algorithm="HS256",
        jwt_access_token_minutes=15,
        api_key_pepper="test-pepper-m16-analytics-ok!",
        database_url=async_url(analytics_db),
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


def _login(client: TestClient) -> str:
    r = client.post(
        "/v1/auth/login", json={"email": "owner@example.com", "password": PASSWORD}
    )
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "X-BizVoice-Tenant": "t_a"}


def test_head_is_0019(analytics_db):
    assert expected_alembic_head() == "0027_whatsapp_bot_completion"
    assert psql_scalar(analytics_db, "SELECT version_num FROM alembic_version;") == (
        "0027_whatsapp_bot_completion"
    )


def test_analytics_permission_seeded(analytics_db):
    assert (
        psql_scalar(
            analytics_db,
            "SELECT count(*) FROM permissions WHERE code = 'analytics.read';",
        )
        == "1"
    )


def test_summary_keys_and_counts(client):
    token = _login(client)
    before = client.get("/v1/analytics/summary", headers=_auth(token))
    assert before.status_code == 200, before.text
    body = before.json()
    for key in ("period_days", "calls", "daily_calls", "modules"):
        assert key in body
    expected = {
        "contacts",
        "companies",
        "leads",
        "deals",
        "deals_open",
        "conversations_open",
        "tickets_open",
        "campaigns",
        "workflows",
        "workflows_active",
        "whatsapp_messages",
        "voice_calls",
    }
    assert expected <= set(body["modules"])
    assert body["modules"]["contacts"] == 0
    assert body["modules"]["tickets_open"] == 0

    c = client.post(
        "/v1/contacts",
        headers=_auth(token),
        json={"full_name": "Analytics Contact", "email": "an@example.com"},
    )
    assert c.status_code == 200, c.text
    t = client.post(
        "/v1/support/tickets",
        headers=_auth(token),
        json={"subject": "Analytics ticket"},
    )
    assert t.status_code == 200, t.text

    after = client.get("/v1/analytics/summary", headers=_auth(token))
    assert after.status_code == 200, after.text
    mods = after.json()["modules"]
    assert mods["contacts"] == 1
    assert mods["tickets_open"] == 1
    assert after.json()["contacts"] == 1

    modules = client.get("/v1/analytics/modules", headers=_auth(token))
    assert modules.status_code == 200, modules.text
    assert modules.json()["modules"]["contacts"] == 1
    assert modules.json()["modules"]["tickets_open"] == 1


def test_summary_requires_analytics_read(client, analytics_db):
    token = _login(client)
    psql_scalar(
        analytics_db,
        "WITH d AS (DELETE FROM role_permissions "
        "WHERE permission_code = 'analytics.read' RETURNING 1) "
        "SELECT count(*) FROM d;",
    )
    r = client.get("/v1/analytics/summary", headers=_auth(token))
    assert r.status_code == 403, r.text
    r2 = client.get("/v1/analytics/modules", headers=_auth(token))
    assert r2.status_code == 403, r2.text
