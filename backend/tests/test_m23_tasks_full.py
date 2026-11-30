"""M23 HubSpot tasks full clone: associations, queues, soft-delete, import, recurring."""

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
    DB_M23_TASKS_FULL,
    alembic,
    async_url,
    live_bizvoice_untouched,
    psql_scalar,
    recreate_disposable_db,
)

TEST_JWT = "test-jwt-secret-m23-tasks-full-not-prod!!!!"
PASSWORD = "TasksFullPass99!"
HEAD = "0039_hubspot_tasks_full"


@pytest.fixture(scope="module", autouse=True)
def _live_untouched():
    live_bizvoice_untouched()
    yield
    live_bizvoice_untouched()


@pytest.fixture(scope="module")
def tasks_db():
    assert DB_M23_TASKS_FULL == "bizvoice_m23_tasks_full"
    validate_disposable_db_name(DB_M23_TASKS_FULL, allow_live=False)
    recreate_disposable_db(DB_M23_TASKS_FULL)
    alembic("upgrade", "head", db_name=DB_M23_TASKS_FULL)
    return DB_M23_TASKS_FULL


def test_head_is_0039(tasks_db):
    assert expected_alembic_head() == HEAD
    assert psql_scalar(tasks_db, "SELECT version_num FROM alembic_version;") == HEAD
    assert (
        psql_scalar(
            tasks_db, "SELECT to_regclass('public.crm_task_associations') IS NOT NULL;"
        )
        == "t"
    )
    assert (
        psql_scalar(
            tasks_db, "SELECT to_regclass('public.crm_task_queues') IS NOT NULL;"
        )
        == "t"
    )
    nullable = psql_scalar(
        tasks_db,
        "SELECT is_nullable FROM information_schema.columns "
        "WHERE table_name='crm_tasks' AND column_name='contact_id';",
    )
    assert nullable == "YES"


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
        api_key_pepper="test-pepper-m23-tasks-full-ok!!!",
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


def _create_contact(client: TestClient, token: str) -> str:
    r = client.post(
        "/v1/contacts",
        headers=_auth(token),
        json={
            "full_name": "Brian Sample",
            "phone_e164": "+15550004444",
            "email": "brian@example.com",
            "lifecycle_status": "lead",
        },
    )
    assert r.status_code == 200, r.text
    return r.json()["id"]


def test_unassociated_create_soft_delete_restore_queue_import(client):
    token = _login(client)

    created = client.post(
        "/v1/tasks",
        headers=_auth(token),
        json={
            "title": "Standalone",
            "due_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
            "task_type": "todo",
            "priority": "high",
        },
    )
    assert created.status_code == 200, created.text
    body = created.json()
    assert body["contact_id"] is None
    assert body["associations"] == []
    tid = body["id"]

    deleted = client.delete(f"/v1/tasks/{tid}", headers=_auth(token))
    assert deleted.status_code == 200
    gone = client.get(f"/v1/tasks/{tid}", headers=_auth(token))
    assert gone.status_code == 404

    listed_deleted = client.get(
        "/v1/tasks", headers=_auth(token), params={"deleted_only": True}
    )
    assert listed_deleted.status_code == 200
    assert any(i["id"] == tid for i in listed_deleted.json()["items"])

    restored = client.post(f"/v1/tasks/{tid}/restore", headers=_auth(token))
    assert restored.status_code == 200, restored.text
    assert restored.json()["soft_deleted_at"] is None

    q = client.post(
        "/v1/task-queues",
        headers=_auth(token),
        json={"name": "Sales queue", "access_type": "private"},
    )
    assert q.status_code == 200, q.text
    qid = q.json()["id"]
    queues = client.get("/v1/task-queues", headers=_auth(token))
    assert queues.status_code == 200
    assert any(i["id"] == qid for i in queues.json()["items"])

    cid = _create_contact(client, token)
    patched = client.patch(
        f"/v1/tasks/{tid}",
        headers=_auth(token),
        json={
            "queue_id": qid,
            "associations": [{"object_type": "contact", "object_id": cid}],
        },
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["queue_id"] == qid
    assert patched.json()["contact_id"] == cid
    assert len(patched.json()["associations"]) == 1

    bulk = client.post(
        "/v1/tasks/bulk",
        headers=_auth(token),
        json={"task_ids": [tid], "action": "complete"},
    )
    assert bulk.status_code == 200
    assert bulk.json()["updated"] == 1
    completed_view = client.get(
        "/v1/tasks", headers=_auth(token), params={"view": "completed"}
    )
    assert any(i["id"] == tid for i in completed_view.json()["items"])

    csv_body = (
        "title,due_at,task_type,priority,contact_email,notes\n"
        "Imported task,,,todo,medium,brian@example.com,hi\n"
    )
    imp = client.post(
        "/v1/tasks/import",
        headers=_auth(token),
        files={"file": ("tasks.csv", csv_body, "text/csv")},
    )
    assert imp.status_code == 200, imp.text
    assert imp.json()["created"] >= 1

    due = datetime.now(timezone.utc) + timedelta(days=2)
    recur = client.post(
        "/v1/tasks",
        headers=_auth(token),
        json={
            "title": "Weekly standup",
            "due_at": due.isoformat(),
            "contact_id": cid,
            "repeat_active": True,
            "repeat_interval": 1,
            "repeat_unit": "weekly",
        },
    )
    assert recur.status_code == 200, recur.text
    rid = recur.json()["id"]
    client.patch(
        f"/v1/tasks/{rid}",
        headers=_auth(token),
        json={"status": "completed"},
    )
    all_tasks = client.get("/v1/tasks", headers=_auth(token), params={"view": "all"})
    titles = [i["title"] for i in all_tasks.json()["items"]]
    assert titles.count("Weekly standup") >= 2


def test_due_preset_sort_dir_associated_and_hubspot_import(client):
    token = _login(client)
    cid = _create_contact(client, token)
    now = datetime.now(timezone.utc)

    overdue = client.post(
        "/v1/tasks",
        headers=_auth(token),
        json={
            "title": "Alpha overdue",
            "due_at": (now - timedelta(days=2)).isoformat(),
            "task_type": "call",
            "priority": "high",
            "associations": [{"object_type": "contact", "object_id": cid}],
        },
    )
    assert overdue.status_code == 200, overdue.text

    upcoming = client.post(
        "/v1/tasks",
        headers=_auth(token),
        json={
            "title": "Zulu upcoming",
            "due_at": (now + timedelta(days=3)).isoformat(),
            "task_type": "email",
            "priority": "low",
        },
    )
    assert upcoming.status_code == 200, upcoming.text

    due_overdue = client.get(
        "/v1/tasks",
        headers=_auth(token),
        params={"due_preset": "overdue", "view": "all"},
    )
    assert due_overdue.status_code == 200, due_overdue.text
    overdue_titles = [i["title"] for i in due_overdue.json()["items"]]
    assert "Alpha overdue" in overdue_titles
    assert "Zulu upcoming" not in overdue_titles

    sorted_desc = client.get(
        "/v1/tasks",
        headers=_auth(token),
        params={"view": "all", "sort": "title", "sort_dir": "desc"},
    )
    assert sorted_desc.status_code == 200, sorted_desc.text
    titles = [i["title"] for i in sorted_desc.json()["items"]]
    assert titles.index("Zulu upcoming") < titles.index("Alpha overdue")

    assoc = client.get(
        "/v1/tasks",
        headers=_auth(token),
        params={
            "view": "all",
            "associated_type": "contact",
            "associated_id": cid,
        },
    )
    assert assoc.status_code == 200, assoc.text
    assoc_titles = [i["title"] for i in assoc.json()["items"]]
    assert "Alpha overdue" in assoc_titles
    assert "Zulu upcoming" not in assoc_titles

    csv_body = (
        "Task Title,Due Date,Task Type,Priority,Contact Email,Task Notes\n"
        "HubSpot mapped,,,todo,medium,brian@example.com,from hubspot\n"
    )
    imp = client.post(
        "/v1/tasks/import",
        headers=_auth(token),
        files={"file": ("hubspot.csv", csv_body, "text/csv")},
    )
    assert imp.status_code == 200, imp.text
    assert imp.json()["created"] >= 1

    q = client.post(
        "/v1/task-queues",
        headers=_auth(token),
        json={"name": "Shared Q", "access_type": "shared", "member_user_ids": []},
    )
    assert q.status_code == 200, q.text
    qid = q.json()["id"]
    patched_q = client.patch(
        f"/v1/task-queues/{qid}",
        headers=_auth(token),
        json={"name": "Shared Q renamed", "access_type": "shared"},
    )
    assert patched_q.status_code == 200, patched_q.text
    assert patched_q.json()["name"] == "Shared Q renamed"

    page = client.get(
        "/v1/task-queues",
        headers=_auth(token),
        params={"limit": 1, "offset": 0},
    )
    assert page.status_code == 200
    assert page.json()["limit"] == 1
    assert len(page.json()["items"]) <= 1
