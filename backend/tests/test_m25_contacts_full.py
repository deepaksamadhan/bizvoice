"""M25 HubSpot contacts full: soft-delete, owner filters, import/export."""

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
    DB_M25_CONTACTS_FULL,
    alembic,
    async_url,
    live_bizvoice_untouched,
    psql_scalar,
    recreate_disposable_db,
)

TEST_JWT = "test-jwt-secret-m25-contacts-full-not-prod!!"
PASSWORD = "ContactsFullPass99!"
HEAD = "0045_crm_events_email"


@pytest.fixture(scope="module", autouse=True)
def _live_untouched():
    live_bizvoice_untouched()
    yield
    live_bizvoice_untouched()


@pytest.fixture(scope="module")
def contacts_db():
    assert DB_M25_CONTACTS_FULL == "bizvoice_m25_contacts_full"
    validate_disposable_db_name(DB_M25_CONTACTS_FULL, allow_live=False)
    recreate_disposable_db(DB_M25_CONTACTS_FULL)
    alembic("upgrade", "head", db_name=DB_M25_CONTACTS_FULL)
    return DB_M25_CONTACTS_FULL


def test_head_and_columns(contacts_db):
    assert expected_alembic_head() == HEAD
    assert psql_scalar(contacts_db, "SELECT version_num FROM alembic_version;") == HEAD
    assert (
        psql_scalar(
            contacts_db,
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_name='contacts' AND column_name='soft_deleted_at';",
        )
        == "soft_deleted_at"
    )
    assert (
        psql_scalar(
            contacts_db,
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_name='contacts' AND column_name='job_title';",
        )
        == "job_title"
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
def client(contacts_db):
    _seed(contacts_db)
    eng = create_async_engine(async_url(contacts_db), pool_pre_ping=True)
    Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)

    async def _override_db():
        async with Session() as session:
            yield session

    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        jwt_secret=TEST_JWT,
        jwt_algorithm="HS256",
        jwt_access_token_minutes=15,
        api_key_pepper="test-pepper-m25-contacts-ok!",
        database_url=async_url(contacts_db),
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
        "/v1/contacts",
        headers=_auth(token),
        json={
            "first_name": "Brian",
            "last_name": "Halligan",
            "email": "bh@example.com",
            "lifecycle_status": "lead",
            "lead_status": "new",
            "job_title": "CEO",
        },
    )
    assert created.status_code == 200, created.text
    body = created.json()
    assert body["full_name"] == "Brian Halligan"
    assert body["job_title"] == "CEO"
    assert body["lead_status"] == "new"
    assert body["owner_user_id"]
    assert body["soft_deleted_at"] is None
    tid = body["id"]

    deleted = client.delete(f"/v1/contacts/{tid}", headers=_auth(token))
    assert deleted.status_code == 200

    listed = client.get("/v1/contacts", headers=_auth(token))
    assert listed.status_code == 200
    assert all(c["id"] != tid for c in listed.json()["items"])

    trash = client.get(
        "/v1/contacts", headers=_auth(token), params={"deleted_only": True}
    )
    assert trash.status_code == 200
    assert any(c["id"] == tid for c in trash.json()["items"])

    restored = client.post(f"/v1/contacts/{tid}/restore", headers=_auth(token))
    assert restored.status_code == 200
    assert restored.json()["soft_deleted_at"] is None


def test_my_unassigned_and_bulk(client):
    token = _login(client)
    me = client.get("/v1/auth/me", headers=_auth(token))
    assert me.status_code == 200
    user_id = me.json()["id"]

    owned = client.post(
        "/v1/contacts",
        headers=_auth(token),
        json={"email": "mine@example.com", "full_name": "Mine"},
    ).json()
    unowned = client.post(
        "/v1/contacts",
        headers=_auth(token),
        json={"email": "free@example.com", "full_name": "Free"},
    ).json()

    bulk = client.post(
        "/v1/contacts/bulk",
        headers=_auth(token),
        json={
            "action": "assign",
            "ids": [unowned["id"]],
            "owner_user_id": None,
        },
    )
    assert bulk.status_code == 200, bulk.text

    mine = client.get(
        "/v1/contacts",
        headers=_auth(token),
        params={"owner_user_id": user_id},
    )
    assert mine.status_code == 200
    mine_ids = {c["id"] for c in mine.json()["items"]}
    assert owned["id"] in mine_ids

    free = client.get(
        "/v1/contacts",
        headers=_auth(token),
        params={"unassigned": True},
    )
    assert free.status_code == 200
    free_ids = {c["id"] for c in free.json()["items"]}
    assert unowned["id"] in free_ids

    lifecycle = client.post(
        "/v1/contacts/bulk",
        headers=_auth(token),
        json={
            "action": "change_lifecycle",
            "ids": [owned["id"], unowned["id"]],
            "lifecycle_status": "customer",
        },
    )
    assert lifecycle.status_code == 200, lifecycle.text


def test_import_and_export_csv(client):
    token = _login(client)
    csv_body = (
        "first_name,last_name,email,lifecycle_status,lead_status,job_title\n"
        "Maria,Johnson,maria@example.com,lead,new,VP Sales\n"
        "Sample,Contact,sample@example.com,subscriber,open,Analyst\n"
    )
    imported = client.post(
        "/v1/contacts/import",
        headers=_auth(token),
        files={"file": ("contacts.csv", csv_body, "text/csv")},
    )
    assert imported.status_code == 200, imported.text
    body = imported.json()
    assert body["created"] == 2
    assert body["error_count"] == 0

    exported = client.get("/v1/contacts/export", headers=_auth(token))
    assert exported.status_code == 200, exported.text
    assert "text/csv" in exported.headers.get("content-type", "")
    text_body = exported.text
    assert "Maria Johnson" in text_body or "maria@example.com" in text_body
    assert "sample@example.com" in text_body
