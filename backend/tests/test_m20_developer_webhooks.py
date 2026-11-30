"""M20 Developer webhooks + marketplace catalog."""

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
    DB_M20_WEBHOOKS,
    alembic,
    async_url,
    live_bizvoice_untouched,
    psql_scalar,
    recreate_disposable_db,
)

TEST_JWT = "test-jwt-secret-m20-developer-webhooks!!"
PASSWORD = "DeveloperWebhooksPass99!"


@pytest.fixture(scope="module", autouse=True)
def _live_untouched():
    live_bizvoice_untouched()
    yield
    live_bizvoice_untouched()


@pytest.fixture(scope="module")
def webhooks_db():
    assert DB_M20_WEBHOOKS == "bizvoice_m20_webhooks"
    validate_disposable_db_name(DB_M20_WEBHOOKS, allow_live=False)
    recreate_disposable_db(DB_M20_WEBHOOKS)
    alembic("upgrade", "head", db_name=DB_M20_WEBHOOKS)
    return DB_M20_WEBHOOKS


def test_head_and_tables(webhooks_db):
    assert expected_alembic_head() == "0027_whatsapp_bot_completion"
    assert psql_scalar(
        webhooks_db, "SELECT version_num FROM alembic_version;"
    ) == "0027_whatsapp_bot_completion"
    for table in ("webhook_endpoints", "webhook_deliveries"):
        assert (
            psql_scalar(
                webhooks_db, f"SELECT to_regclass('public.{table}') IS NOT NULL;"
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
                    "TRUNCATE webhook_deliveries, webhook_endpoints, "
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
def client(webhooks_db):
    _seed(webhooks_db)
    eng = create_async_engine(async_url(webhooks_db), pool_pre_ping=True)
    Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)

    async def _override_db():
        async with Session() as session:
            yield session

    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        jwt_secret=TEST_JWT,
        jwt_algorithm="HS256",
        jwt_access_token_minutes=15,
        api_key_pepper="test-pepper-m20-webhooks-ok!",
        database_url=async_url(webhooks_db),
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


def test_webhook_crud_ping_and_marketplace(client):
    token = _login(client)
    catalog = client.get("/v1/developer/marketplace", headers=_auth(token))
    assert catalog.status_code == 200, catalog.text
    assert len(catalog.json()["items"]) >= 1

    created = client.post(
        "/v1/developer/webhooks",
        headers=_auth(token),
        json={
            "url": "https://example.com/hooks/bizvoice",
            "event_types": ["ticket.created", "ping"],
            "secret": "whsec_test_secret",
            "description": "Test hook",
        },
    )
    assert created.status_code == 200, created.text
    ep = created.json()
    assert ep["has_secret"] is True

    ping = client.post(
        f"/v1/developer/webhooks/{ep['id']}/ping?dry_run=true",
        headers=_auth(token),
    )
    assert ping.status_code == 200, ping.text
    assert ping.json()["status"] == "delivered"

    dispatched = client.post(
        "/v1/developer/dispatch",
        headers=_auth(token),
        json={
            "event_type": "ticket.created",
            "payload": {"ticket_id": "demo"},
            "dry_run": True,
        },
    )
    assert dispatched.status_code == 200, dispatched.text
    assert len(dispatched.json()["items"]) == 1

    deliveries = client.get(
        f"/v1/developer/webhooks/{ep['id']}/deliveries",
        headers=_auth(token),
    )
    assert deliveries.status_code == 200
    assert len(deliveries.json()["items"]) >= 2
