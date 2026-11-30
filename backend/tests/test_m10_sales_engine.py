"""M10 CRM Sales Engine: pipelines, leads, deals, stage moves."""

from __future__ import annotations

import asyncio

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy import text

from app.auth.passwords import hash_password
from app.auth.rbac import assign_user_system_role
from app.config import Settings, clear_settings_cache, get_settings
from app.db.disposable_guard import validate_disposable_db_name
from app.db.models import Membership, Tenant, User
from app.db.session import expected_alembic_head
from app.main import app
from tests.m1_disposable import (
    DB_M10_SALES,
    alembic,
    async_url,
    live_bizvoice_untouched,
    psql_scalar,
    recreate_disposable_db,
)

TEST_JWT = "test-jwt-secret-m10-sales-engine-not-prod!"
PASSWORD = "SalesEnginePass99!"


@pytest.fixture(scope="module", autouse=True)
def _live_untouched():
    live_bizvoice_untouched()
    yield
    live_bizvoice_untouched()


@pytest.fixture(scope="module")
def sales_db():
    assert DB_M10_SALES == "bizvoice_m10_sales"
    validate_disposable_db_name(DB_M10_SALES, allow_live=False)
    recreate_disposable_db(DB_M10_SALES)
    alembic("upgrade", "head", db_name=DB_M10_SALES)
    return DB_M10_SALES


def test_head_is_0013(sales_db):
    assert expected_alembic_head() == "0027_whatsapp_bot_completion"
    assert psql_scalar(sales_db, "SELECT version_num FROM alembic_version;") == (
        "0027_whatsapp_bot_completion"
    )


def test_sales_tables(sales_db):
    for table in ("pipelines", "pipeline_stages", "leads", "deals"):
        assert (
            psql_scalar(
                sales_db, f"SELECT to_regclass('public.{table}') IS NOT NULL;"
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
                    "TRUNCATE deals, leads, pipeline_stages, pipelines, "
                    "crm_activities, contacts, companies, "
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
            member = User(
                email="member@example.com",
                password_hash=hash_password(PASSWORD),
                status="active",
            )
            session.add_all([owner, member])
            await session.flush()
            session.add(Membership(user_id=owner.id, tenant_id="t_a", role="owner"))
            session.add(Membership(user_id=member.id, tenant_id="t_a", role="member"))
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
def client(sales_db):
    _seed(sales_db)
    eng = create_async_engine(async_url(sales_db), pool_pre_ping=True)
    Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)

    async def _override_db():
        async with Session() as session:
            yield session

    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        jwt_secret=TEST_JWT,
        jwt_algorithm="HS256",
        jwt_access_token_minutes=15,
        api_key_pepper="test-pepper-m10-sales-ok!!",
        database_url=async_url(sales_db),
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


def _login(client: TestClient, email: str = "owner@example.com") -> str:
    r = client.post("/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "X-BizVoice-Tenant": "t_a"}


def test_default_pipeline_and_lead_deal_flow(client):
    token = _login(client)

    pipes = client.get("/v1/pipelines", headers=_auth(token))
    assert pipes.status_code == 200, pipes.text
    items = pipes.json()["items"]
    assert len(items) >= 1
    pipeline = items[0]
    assert pipeline["is_default"] is True
    assert len(pipeline["stages"]) >= 3
    first_stage = pipeline["stages"][0]["id"]
    won_stage = next(s["id"] for s in pipeline["stages"] if s["is_closed_won"])

    co = client.post(
        "/v1/companies",
        headers=_auth(token),
        json={"name": "Acme"},
    )
    assert co.status_code == 200
    company_id = co.json()["id"]

    contact = client.post(
        "/v1/contacts",
        headers=_auth(token),
        json={"full_name": "Casey", "phone_e164": "+15551112222"},
    )
    assert contact.status_code == 200
    contact_id = contact.json()["id"]

    lead = client.post(
        "/v1/leads",
        headers=_auth(token),
        json={
            "title": "Inbound interest",
            "contact_id": contact_id,
            "company_id": company_id,
            "source": "web",
        },
    )
    assert lead.status_code == 200, lead.text
    lead_id = lead.json()["id"]

    deal = client.post(
        "/v1/deals",
        headers=_auth(token),
        json={
            "name": "Acme annual",
            "pipeline_id": pipeline["id"],
            "stage_id": first_stage,
            "contact_id": contact_id,
            "company_id": company_id,
            "lead_id": lead_id,
            "amount": "12000.00",
            "currency": "usd",
        },
    )
    assert deal.status_code == 200, deal.text
    deal_body = deal.json()
    assert deal_body["status"] == "open"
    assert deal_body["currency"] == "USD"

    moved = client.patch(
        f"/v1/deals/{deal_body['id']}/stage",
        headers=_auth(token),
        json={"stage_id": won_stage},
    )
    assert moved.status_code == 200, moved.text
    assert moved.json()["status"] == "won"
    assert moved.json()["stage_id"] == won_stage


def test_member_cannot_write_deals(client):
    owner = _login(client)
    member = _login(client, email="member@example.com")

    pipes = client.get("/v1/pipelines", headers=_auth(owner))
    pipeline = pipes.json()["items"][0]
    stage_id = pipeline["stages"][0]["id"]

    denied = client.post(
        "/v1/deals",
        headers=_auth(member),
        json={
            "name": "Nope",
            "pipeline_id": pipeline["id"],
            "stage_id": stage_id,
        },
    )
    assert denied.status_code == 403

    listed = client.get("/v1/deals", headers=_auth(member))
    assert listed.status_code == 200
