"""M19 Usage metering + subscription stub."""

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
from app.db.models import Membership, Organization, Tenant, User
from app.db.session import expected_alembic_head
from app.main import app
from tests.m1_disposable import (
    DB_M19_BILLING,
    alembic,
    async_url,
    live_bizvoice_untouched,
    psql_scalar,
    recreate_disposable_db,
)

TEST_JWT = "test-jwt-secret-m19-usage-billing-not-prod!"
PASSWORD = "UsageBillingPass99!"


@pytest.fixture(scope="module", autouse=True)
def _live_untouched():
    live_bizvoice_untouched()
    yield
    live_bizvoice_untouched()


@pytest.fixture(scope="module")
def billing_db():
    assert DB_M19_BILLING == "bizvoice_m19_billing"
    validate_disposable_db_name(DB_M19_BILLING, allow_live=False)
    recreate_disposable_db(DB_M19_BILLING)
    alembic("upgrade", "head", db_name=DB_M19_BILLING)
    return DB_M19_BILLING


def test_tables(billing_db):
    assert expected_alembic_head() == "0027_whatsapp_bot_completion"
    for table in ("usage_events", "subscriptions"):
        assert (
            psql_scalar(
                billing_db, f"SELECT to_regclass('public.{table}') IS NOT NULL;"
            )
            == "t"
        )


def _seed(db_name: str) -> None:
    async def _run():
        eng = create_async_engine(async_url(db_name), pool_pre_ping=True)
        Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)
        async with Session() as session:
            await session.execute(
                text(
                    "TRUNCATE usage_events, subscriptions, "
                    "user_roles, role_permissions, roles, "
                    "api_keys, memberships, users, "
                    "tenants, organizations RESTART IDENTITY CASCADE"
                )
            )
            await session.commit()
            session.add(Organization(id="org_a", name="Org A", status="active"))
            session.add(
                Tenant(
                    id="t_a",
                    name="A",
                    status="active",
                    voice_enabled=True,
                    whatsapp_enabled=True,
                    organization_id="org_a",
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
def client(billing_db):
    _seed(billing_db)
    eng = create_async_engine(async_url(billing_db), pool_pre_ping=True)
    Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)

    async def _override_db():
        async with Session() as session:
            yield session

    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        jwt_secret=TEST_JWT,
        jwt_algorithm="HS256",
        jwt_access_token_minutes=15,
        api_key_pepper="test-pepper-m19-billing-ok!",
        database_url=async_url(billing_db),
        app_env="test",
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
        "/v1/auth/login", json={"email": "owner@example.com", "password": PASSWORD}
    )
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "X-BizVoice-Tenant": "t_a"}


def test_emit_summary_and_subscription(client):
    token = _login(client)
    emitted = client.post(
        "/v1/usage/events",
        headers=_auth(token),
        json={"event_type": "whatsapp.message_sent", "quantity": 2},
    )
    assert emitted.status_code == 200, emitted.text

    summary = client.get("/v1/usage/summary?days=30", headers=_auth(token))
    assert summary.status_code == 200, summary.text
    body = summary.json()
    assert body["by_type"]["whatsapp.message_sent"]["quantity"] == 2.0

    sub = client.get("/v1/billing/subscription", headers=_auth(token))
    assert sub.status_code == 200, sub.text
    assert sub.json()["plan_code"] == "free"

    updated = client.put(
        "/v1/billing/subscription",
        headers=_auth(token),
        json={"plan_code": "starter", "status": "active"},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["plan_code"] == "starter"
