"""M14 Campaign Engine: recipients + dry-run send."""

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
from tests.m1_disposable import (
    DB_M14_CAMPAIGNS,
    alembic,
    async_url,
    live_bizvoice_untouched,
    psql_scalar,
    recreate_disposable_db,
)

TEST_JWT = "test-jwt-secret-m14-campaign-engine-not-prod!"
PASSWORD = "CampaignEnginePass99!"


@pytest.fixture(scope="module", autouse=True)
def _live_untouched():
    live_bizvoice_untouched()
    yield
    live_bizvoice_untouched()


@pytest.fixture(scope="module")
def campaigns_db():
    assert DB_M14_CAMPAIGNS == "bizvoice_m14_campaigns"
    validate_disposable_db_name(DB_M14_CAMPAIGNS, allow_live=False)
    recreate_disposable_db(DB_M14_CAMPAIGNS)
    alembic("upgrade", "head", db_name=DB_M14_CAMPAIGNS)
    return DB_M14_CAMPAIGNS


def test_head_is_0017(campaigns_db):
    assert expected_alembic_head() == "0027_whatsapp_bot_completion"
    assert psql_scalar(campaigns_db, "SELECT version_num FROM alembic_version;") == (
        "0027_whatsapp_bot_completion"
    )


def test_recipients_table(campaigns_db):
    assert (
        psql_scalar(
            campaigns_db,
            "SELECT to_regclass('public.campaign_recipients') IS NOT NULL;",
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
                    "TRUNCATE campaign_recipients, campaigns, "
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
def client(campaigns_db):
    _seed(campaigns_db)
    eng = create_async_engine(async_url(campaigns_db), pool_pre_ping=True)
    Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)

    async def _override_db():
        async with Session() as session:
            yield session

    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        jwt_secret=TEST_JWT,
        jwt_algorithm="HS256",
        jwt_access_token_minutes=15,
        api_key_pepper="test-pepper-m14-campaigns-ok!",
        database_url=async_url(campaigns_db),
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


def test_create_recipients_and_dry_run(client):
    token = _login(client)
    created = client.post(
        "/v1/campaigns",
        headers=_auth(token),
        json={
            "name": "Spring promo",
            "channel": "whatsapp",
            "message_template": "Hello from BizVoice",
        },
    )
    assert created.status_code == 200, created.text
    campaign = created.json()
    assert campaign["status"] == "draft"

    added = client.post(
        f"/v1/campaigns/{campaign['id']}/recipients",
        headers=_auth(token),
        json={"phones": ["+919876543210", "+14155550100", "+919876543210"]},
    )
    assert added.status_code == 200, added.text
    assert added.json()["added"] == 2
    assert added.json()["campaign"]["stats"]["total"] == 2
    assert added.json()["campaign"]["stats"]["pending"] == 2

    listed = client.get(
        f"/v1/campaigns/{campaign['id']}/recipients",
        headers=_auth(token),
    )
    assert listed.status_code == 200
    assert len(listed.json()["items"]) == 2

    ran = client.post(
        f"/v1/campaigns/{campaign['id']}/run",
        headers=_auth(token),
        json={"dry_run": True},
    )
    assert ran.status_code == 200, ran.text
    body = ran.json()
    assert body["ok"] is True
    assert body["sent"] == 2
    assert body["dry_run"] is True
    assert body["campaign"]["status"] == "completed"
    assert body["campaign"]["stats"]["sent"] == 2
    assert body["campaign"]["stats"]["pending"] == 0


def test_voice_channel_rejected(client):
    token = _login(client)
    bad = client.post(
        "/v1/campaigns",
        headers=_auth(token),
        json={"name": "Dial blast", "channel": "voice"},
    )
    assert bad.status_code == 400
