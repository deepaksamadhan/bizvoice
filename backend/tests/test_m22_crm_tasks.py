"""M22 HubSpot-style tenant-wide CRM tasks module."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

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
    DB_M22_CRM_TASKS,
    alembic,
    async_url,
    live_bizvoice_untouched,
    psql_scalar,
    recreate_disposable_db,
)

TEST_JWT = "test-jwt-secret-m22-crm-tasks-not-prod!!!!"
PASSWORD = "CrmTasksPass99!"
HEAD = "0039_hubspot_tasks_full"


@pytest.fixture(scope="module", autouse=True)
def _live_untouched():
    live_bizvoice_untouched()
    yield
    live_bizvoice_untouched()


@pytest.fixture(scope="module")
def tasks_db():
    assert DB_M22_CRM_TASKS == "bizvoice_m22_crm_tasks"
    validate_disposable_db_name(DB_M22_CRM_TASKS, allow_live=False)
    recreate_disposable_db(DB_M22_CRM_TASKS)
    alembic("upgrade", "head", db_name=DB_M22_CRM_TASKS)
    return DB_M22_CRM_TASKS


def test_head_is_0039(tasks_db):
    assert expected_alembic_head() == HEAD
    assert psql_scalar(tasks_db, "SELECT version_num FROM alembic_version;") == HEAD


def test_status_column_width(tasks_db):
    width = psql_scalar(
        tasks_db,
        "SELECT character_maximum_length FROM information_schema.columns "
        "WHERE table_name='crm_tasks' AND column_name='status';",
    )
    assert width == "32"


def _seed(db_name: str) -> None:
    async def _run():
        eng = create_async_engine(async_url(db_name), pool_pre_ping=True)
        Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)
        async with Session() as session:
            await session.execute(
                text(
                    "TRUNCATE crm_task_associations, crm_task_queue_members, "
                    "crm_task_queues, crm_tasks, crm_activities, calendar_events, "
                    "contacts, companies, "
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
                full_name="Owner One",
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
def client(tasks_db):
    _seed(tasks_db)
    eng = create_async_engine(async_url(tasks_db), pool_pre_ping=True)
    Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)

    async def _override_db():
        async with Session() as session:
            yield session

    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        jwt_secret=TEST_JWT,
        jwt_algorithm="HS256",
        jwt_access_token_minutes=15,
        api_key_pepper="test-pepper-m22-crm-tasks-ok!!!",
        database_url=async_url(tasks_db),
        openai_api_key="",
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


def _auth(token: str, tenant: str = "t_a") -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "X-BizVoice-Tenant": tenant}


def _create_contact(client: TestClient, token: str, **extra) -> dict:
    payload = {
        "full_name": "Brian Sample",
        "phone_e164": "+15550004444",
        "email": "brian@example.com",
        "lifecycle_status": "lead",
        **extra,
    }
    r = client.post("/v1/contacts", headers=_auth(token), json=payload)
    assert r.status_code == 200, r.text
    return r.json()


def test_tenant_task_crud_and_views(client):
    token = _login(client)
    contact = _create_contact(client, token)
    cid = contact["id"]

    overdue_due = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
    today_due = datetime.now(timezone.utc).replace(
        hour=15, minute=0, second=0, microsecond=0
    ).isoformat()
    upcoming_due = (datetime.now(timezone.utc) + timedelta(days=5)).isoformat()

    created = client.post(
        "/v1/tasks",
        headers=_auth(token),
        json={
            "contact_id": cid,
            "title": "Follow up with Brian",
            "task_type": "todo",
            "priority": "high",
            "due_at": overdue_due,
            "status": "not_started",
        },
    )
    assert created.status_code == 200, created.text
    task = created.json()
    assert task["status"] == "not_started"
    assert task["contact_name"] == "Brian Sample"
    assert task["overdue"] is True
    tid = task["id"]

    client.post(
        "/v1/tasks",
        headers=_auth(token),
        json={
            "contact_id": cid,
            "title": "Call today",
            "task_type": "call",
            "due_at": today_due,
            "status": "in_progress",
        },
    )
    client.post(
        "/v1/tasks",
        headers=_auth(token),
        json={
            "contact_id": cid,
            "title": "Send quote next week",
            "task_type": "email",
            "due_at": upcoming_due,
            "status": "waiting",
        },
    )

    all_items = client.get("/v1/tasks", headers=_auth(token), params={"view": "all"})
    assert all_items.status_code == 200, all_items.text
    assert len(all_items.json()["items"]) >= 3

    overdue = client.get("/v1/tasks", headers=_auth(token), params={"view": "overdue"})
    assert overdue.status_code == 200
    assert any(i["id"] == tid for i in overdue.json()["items"])

    due_today = client.get(
        "/v1/tasks", headers=_auth(token), params={"view": "due_today"}
    )
    assert due_today.status_code == 200
    assert any(i["title"] == "Call today" for i in due_today.json()["items"])

    upcoming = client.get(
        "/v1/tasks", headers=_auth(token), params={"view": "upcoming"}
    )
    assert upcoming.status_code == 200
    assert any(i["title"] == "Send quote next week" for i in upcoming.json()["items"])

    searched = client.get(
        "/v1/tasks", headers=_auth(token), params={"q": "Brian"}
    )
    assert searched.status_code == 200
    assert any(i["id"] == tid for i in searched.json()["items"])

    moved = client.patch(
        f"/v1/tasks/{tid}",
        headers=_auth(token),
        json={"status": "completed"},
    )
    assert moved.status_code == 200, moved.text
    assert moved.json()["status"] == "completed"
    assert moved.json()["completed_at"]

    # Legacy open maps to not_started
    reopen = client.patch(
        f"/v1/tasks/{tid}",
        headers=_auth(token),
        json={"status": "open"},
    )
    assert reopen.status_code == 200
    assert reopen.json()["status"] == "not_started"

    detail = client.get(f"/v1/tasks/{tid}", headers=_auth(token))
    assert detail.status_code == 200
    assert detail.json()["title"] == "Follow up with Brian"

    deleted = client.delete(f"/v1/tasks/{tid}", headers=_auth(token))
    assert deleted.status_code == 200

    gone = client.get(f"/v1/tasks/{tid}", headers=_auth(token))
    assert gone.status_code == 404


def test_create_allows_unassociated(client):
    token = _login(client)
    r = client.post(
        "/v1/tasks",
        headers=_auth(token),
        json={"title": "No contact"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["contact_id"] is None
    assert r.json()["associations"] == []


def test_nested_contact_tasks_still_work(client):
    token = _login(client)
    cid = _create_contact(client, token, phone_e164="+15550005555")["id"]
    created = client.post(
        f"/v1/contacts/{cid}/tasks",
        headers=_auth(token),
        json={"title": "Nested task", "task_type": "call"},
    )
    assert created.status_code == 200, created.text
    assert created.json()["status"] == "not_started"

    listed = client.get("/v1/tasks", headers=_auth(token), params={"contact_id": cid})
    assert listed.status_code == 200
    assert any(i["title"] == "Nested task" for i in listed.json()["items"])
