"""M26 HubSpot companies full: soft-delete, owner filters, import/export."""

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
    DB_M26_COMPANIES_FULL,
    alembic,
    async_url,
    live_bizvoice_untouched,
    psql_scalar,
    recreate_disposable_db,
)

TEST_JWT = "test-jwt-secret-m26-companies-full-not-prod!"
PASSWORD = "CompaniesFullPass99!"
HEAD = "0045_crm_events_email"


@pytest.fixture(scope="module", autouse=True)
def _live_untouched():
    live_bizvoice_untouched()
    yield
    live_bizvoice_untouched()


@pytest.fixture(scope="module")
def companies_db():
    assert DB_M26_COMPANIES_FULL == "bizvoice_m26_companies_full"
    validate_disposable_db_name(DB_M26_COMPANIES_FULL, allow_live=False)
    recreate_disposable_db(DB_M26_COMPANIES_FULL)
    alembic("upgrade", "head", db_name=DB_M26_COMPANIES_FULL)
    return DB_M26_COMPANIES_FULL


def test_head_and_columns(companies_db):
    assert expected_alembic_head() == HEAD
    assert (
        psql_scalar(companies_db, "SELECT version_num FROM alembic_version;") == HEAD
    )
    for col in (
        "soft_deleted_at",
        "owner_user_id",
        "industry",
        "city",
        "country",
        "lifecycle_status",
        "prospecting_recommended",
    ):
        assert (
            psql_scalar(
                companies_db,
                "SELECT column_name FROM information_schema.columns "
                f"WHERE table_name='companies' AND column_name='{col}';",
            )
            == col
        )


def _seed(db_name: str) -> None:
    async def _run():
        eng = create_async_engine(async_url(db_name), pool_pre_ping=True)
        Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)
        async with Session() as session:
            await session.execute(
                text(
                    "TRUNCATE deals, leads, pipeline_stages, pipelines, "
                    "crm_activities, contact_companies, contacts, companies, "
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
                full_name="Owner User",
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
def client(companies_db):
    _seed(companies_db)
    eng = create_async_engine(async_url(companies_db), pool_pre_ping=True)
    Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)

    async def _override_db():
        async with Session() as session:
            yield session

    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        jwt_secret=TEST_JWT,
        jwt_algorithm="HS256",
        jwt_access_token_minutes=15,
        api_key_pepper="test-pepper-m26-companies-ok!",
        database_url=async_url(companies_db),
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


def test_create_fields_soft_delete_restore(client):
    token = _login(client)
    created = client.post(
        "/v1/companies",
        headers=_auth(token),
        json={
            "name": "HubSpot",
            "domain": "hubspot.com",
            "industry": "Software",
            "city": "Cambridge",
            "country": "United States",
            "lifecycle_status": "customer",
            "phone": "+16175551212",
        },
    )
    assert created.status_code == 200, created.text
    body = created.json()
    assert body["name"] == "HubSpot"
    assert body["industry"] == "Software"
    assert body["lifecycle_status"] == "customer"
    assert body["owner_user_id"]
    assert body["soft_deleted_at"] is None
    tid = body["id"]

    deleted = client.delete(f"/v1/companies/{tid}", headers=_auth(token))
    assert deleted.status_code == 200

    listed = client.get("/v1/companies", headers=_auth(token))
    assert listed.status_code == 200
    assert all(c["id"] != tid for c in listed.json()["items"])

    trash = client.get(
        "/v1/companies", headers=_auth(token), params={"deleted_only": True}
    )
    assert trash.status_code == 200
    assert any(c["id"] == tid for c in trash.json()["items"])

    restored = client.post(f"/v1/companies/{tid}/restore", headers=_auth(token))
    assert restored.status_code == 200
    assert restored.json()["soft_deleted_at"] is None

    detail = client.get(f"/v1/companies/{tid}", headers=_auth(token))
    assert detail.status_code == 200
    assert detail.json()["contact_count"] == 0
    assert detail.json()["deal_count"] == 0


def test_my_unassigned_and_bulk(client):
    token = _login(client)
    me = client.get("/v1/auth/me", headers=_auth(token))
    assert me.status_code == 200
    user_id = me.json()["id"]

    owned = client.post(
        "/v1/companies",
        headers=_auth(token),
        json={"name": "Mine Co", "domain": "mine.example"},
    ).json()
    unowned = client.post(
        "/v1/companies",
        headers=_auth(token),
        json={"name": "Free Co", "domain": "free.example"},
    ).json()

    bulk = client.post(
        "/v1/companies/bulk",
        headers=_auth(token),
        json={
            "action": "assign",
            "ids": [unowned["id"]],
            "owner_user_id": None,
        },
    )
    assert bulk.status_code == 200, bulk.text

    mine = client.get(
        "/v1/companies",
        headers=_auth(token),
        params={"owner_user_id": user_id},
    )
    assert mine.status_code == 200
    assert owned["id"] in {c["id"] for c in mine.json()["items"]}

    free = client.get(
        "/v1/companies",
        headers=_auth(token),
        params={"unassigned": True},
    )
    assert free.status_code == 200
    assert unowned["id"] in {c["id"] for c in free.json()["items"]}

    lifecycle = client.post(
        "/v1/companies/bulk",
        headers=_auth(token),
        json={
            "action": "change_lifecycle",
            "ids": [owned["id"], unowned["id"]],
            "lifecycle_status": "opportunity",
        },
    )
    assert lifecycle.status_code == 200, lifecycle.text

    empty_rec = client.get(
        "/v1/companies",
        headers=_auth(token),
        params={"recommended_only": True},
    )
    assert empty_rec.status_code == 200
    assert empty_rec.json()["items"] == []

    recommend = client.post(
        "/v1/companies/bulk",
        headers=_auth(token),
        json={"action": "recommend", "ids": [owned["id"]]},
    )
    assert recommend.status_code == 200, recommend.text

    recommended = client.get(
        "/v1/companies",
        headers=_auth(token),
        params={"recommended_only": True},
    )
    assert recommended.status_code == 200
    items = recommended.json()["items"]
    assert len(items) == 1
    assert items[0]["id"] == owned["id"]
    assert items[0]["prospecting_recommended"] is True


def test_import_and_export_csv(client):
    token = _login(client)
    csv_body = (
        "name,domain,industry,city,country,lifecycle_status\n"
        "Acme Corp,acme.com,Manufacturing,Boston,USA,lead\n"
        "Globex,globex.com,Software,NYC,USA,customer\n"
    )
    imported = client.post(
        "/v1/companies/import",
        headers=_auth(token),
        files={"file": ("companies.csv", csv_body, "text/csv")},
    )
    assert imported.status_code == 200, imported.text
    body = imported.json()
    assert body["created"] == 2
    assert body["error_count"] == 0

    exported = client.get("/v1/companies/export", headers=_auth(token))
    assert exported.status_code == 200, exported.text
    assert "text/csv" in exported.headers.get("content-type", "")
    text_body = exported.text
    assert "Acme Corp" in text_body
    assert "Globex" in text_body
