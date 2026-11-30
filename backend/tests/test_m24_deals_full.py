"""M24 HubSpot deals full: probability stages, soft-delete, create fields."""

from __future__ import annotations

import asyncio
from datetime import date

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
    DB_M24_DEALS_FULL,
    alembic,
    async_url,
    live_bizvoice_untouched,
    psql_scalar,
    recreate_disposable_db,
)

TEST_JWT = "test-jwt-secret-m24-deals-full-not-prod!!!!"
PASSWORD = "DealsFullPass99!"
HEAD = "0040_hubspot_deals_full"


@pytest.fixture(scope="module", autouse=True)
def _live_untouched():
    live_bizvoice_untouched()
    yield
    live_bizvoice_untouched()


@pytest.fixture(scope="module")
def deals_db():
    assert DB_M24_DEALS_FULL == "bizvoice_m24_deals_full"
    validate_disposable_db_name(DB_M24_DEALS_FULL, allow_live=False)
    recreate_disposable_db(DB_M24_DEALS_FULL)
    alembic("upgrade", "head", db_name=DB_M24_DEALS_FULL)
    return DB_M24_DEALS_FULL


def test_head_and_columns(deals_db):
    assert expected_alembic_head() == HEAD
    assert psql_scalar(deals_db, "SELECT version_num FROM alembic_version;") == HEAD
    assert (
        psql_scalar(
            deals_db,
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_name='pipeline_stages' AND column_name='probability';",
        )
        == "probability"
    )
    assert (
        psql_scalar(
            deals_db,
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_name='deals' AND column_name='soft_deleted_at';",
        )
        == "soft_deleted_at"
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
def client(deals_db):
    _seed(deals_db)
    eng = create_async_engine(async_url(deals_db), pool_pre_ping=True)
    Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)

    async def _override_db():
        async with Session() as session:
            yield session

    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        jwt_secret=TEST_JWT,
        jwt_algorithm="HS256",
        jwt_access_token_minutes=15,
        api_key_pepper="test-pepper-m24-deals-ok!!",
        database_url=async_url(deals_db),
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


def test_hubspot_default_stages_and_probability(client):
    token = _login(client)
    pipes = client.get("/v1/pipelines", headers=_auth(token))
    assert pipes.status_code == 200, pipes.text
    pipeline = pipes.json()["items"][0]
    assert pipeline["name"] == "Sales Pipeline"
    stages = pipeline["stages"]
    assert len(stages) == 7
    by_name = {s["name"]: s for s in stages}
    assert by_name["Appointment Scheduled"]["probability"] == 20
    assert by_name["Qualified To Buy"]["probability"] == 40
    assert by_name["Closed Won"]["probability"] == 100
    assert by_name["Closed Won"]["is_closed_won"] is True
    assert by_name["Closed Lost"]["probability"] == 0
    assert by_name["Closed Lost"]["is_closed_lost"] is True


def test_create_deal_fields_and_soft_delete(client):
    token = _login(client)
    pipes = client.get("/v1/pipelines", headers=_auth(token))
    pipeline = pipes.json()["items"][0]
    stage = pipeline["stages"][0]

    created = client.post(
        "/v1/deals",
        headers=_auth(token),
        json={
            "name": "HubSpot - New Deal",
            "pipeline_id": pipeline["id"],
            "stage_id": stage["id"],
            "amount": "5000",
            "expected_close_date": date.today().isoformat(),
            "deal_type": "newbusiness",
            "priority": "high",
            "description": "Demo deal",
        },
    )
    assert created.status_code == 200, created.text
    body = created.json()
    assert body["deal_type"] == "newbusiness"
    assert body["priority"] == "high"
    assert body["description"] == "Demo deal"
    assert body["owner_user_id"]
    tid = body["id"]

    deleted = client.delete(f"/v1/deals/{tid}", headers=_auth(token))
    assert deleted.status_code == 200
    listed = client.get("/v1/deals", headers=_auth(token))
    assert listed.status_code == 200
    assert all(d["id"] != tid for d in listed.json()["items"])

    trash = client.get(
        "/v1/deals", headers=_auth(token), params={"deleted_only": True}
    )
    assert trash.status_code == 200
    assert any(d["id"] == tid for d in trash.json()["items"])

    restored = client.post(f"/v1/deals/{tid}/restore", headers=_auth(token))
    assert restored.status_code == 200
    assert restored.json()["soft_deleted_at"] is None


def test_bulk_assign_and_weighted_math(client):
    from decimal import Decimal

    from app.crm.sales import weighted_amount

    assert weighted_amount(Decimal("1000"), 20) == Decimal("200.00")
    assert weighted_amount(None, 40) == Decimal("0")

    token = _login(client)
    pipes = client.get("/v1/pipelines", headers=_auth(token))
    pipeline = pipes.json()["items"][0]
    stage = next(s for s in pipeline["stages"] if s["name"] == "Qualified To Buy")

    d1 = client.post(
        "/v1/deals",
        headers=_auth(token),
        json={
            "name": "A",
            "pipeline_id": pipeline["id"],
            "stage_id": stage["id"],
            "amount": "1000",
        },
    ).json()
    d2 = client.post(
        "/v1/deals",
        headers=_auth(token),
        json={
            "name": "B",
            "pipeline_id": pipeline["id"],
            "stage_id": stage["id"],
            "amount": "500",
        },
    ).json()

    bulk = client.post(
        "/v1/deals/bulk",
        headers=_auth(token),
        json={"action": "assign", "ids": [d1["id"], d2["id"]], "owner_user_id": None},
    )
    assert bulk.status_code == 200, bulk.text

    listed = client.get(
        "/v1/deals",
        headers=_auth(token),
        params={"pipeline_id": pipeline["id"], "q": "A"},
    )
    assert listed.status_code == 200
    assert listed.json()["total"] >= 1


def test_import_and_export_csv(client):
    token = _login(client)
    csv_body = (
        "name,amount,stage,priority,deal_type\n"
        "Import Deal One,2500,Appointment Scheduled,high,newbusiness\n"
        "Import Deal Two,1000,Qualified To Buy,medium,existingbusiness\n"
    )
    imported = client.post(
        "/v1/deals/import",
        headers=_auth(token),
        files={"file": ("deals.csv", csv_body, "text/csv")},
    )
    assert imported.status_code == 200, imported.text
    body = imported.json()
    assert body["created"] == 2
    assert body["error_count"] == 0

    exported = client.get("/v1/deals/export", headers=_auth(token))
    assert exported.status_code == 200, exported.text
    assert "text/csv" in exported.headers.get("content-type", "")
    text = exported.text
    assert "Import Deal One" in text
    assert "Import Deal Two" in text
