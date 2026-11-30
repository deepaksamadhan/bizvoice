"""M15 Workflow Builder: publish + ticket.created trigger."""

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
    DB_M15_WORKFLOWS,
    alembic,
    async_url,
    live_bizvoice_untouched,
    psql_scalar,
    recreate_disposable_db,
)

TEST_JWT = "test-jwt-secret-m15-workflow-builder-not-prod!"
PASSWORD = "WorkflowBuilderPass99!"


@pytest.fixture(scope="module", autouse=True)
def _live_untouched():
    live_bizvoice_untouched()
    yield
    live_bizvoice_untouched()


@pytest.fixture(scope="module")
def workflows_db():
    assert DB_M15_WORKFLOWS == "bizvoice_m15_workflows"
    validate_disposable_db_name(DB_M15_WORKFLOWS, allow_live=False)
    recreate_disposable_db(DB_M15_WORKFLOWS)
    alembic("upgrade", "head", db_name=DB_M15_WORKFLOWS)
    return DB_M15_WORKFLOWS


def test_head_is_0018(workflows_db):
    assert expected_alembic_head() == "0027_whatsapp_bot_completion"
    assert psql_scalar(workflows_db, "SELECT version_num FROM alembic_version;") == (
        "0027_whatsapp_bot_completion"
    )


def test_workflow_tables(workflows_db):
    for table in ("workflows", "workflow_versions", "workflow_runs"):
        assert (
            psql_scalar(
                workflows_db, f"SELECT to_regclass('public.{table}') IS NOT NULL;"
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
                    "TRUNCATE workflow_runs, workflow_versions, workflows, "
                    "support_ticket_events, support_tickets, "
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
def client(workflows_db):
    _seed(workflows_db)
    eng = create_async_engine(async_url(workflows_db), pool_pre_ping=True)
    Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)

    async def _override_db():
        async with Session() as session:
            yield session

    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        jwt_secret=TEST_JWT,
        jwt_algorithm="HS256",
        jwt_access_token_minutes=15,
        api_key_pepper="test-pepper-m15-workflows-ok!",
        database_url=async_url(workflows_db),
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


def test_publish_and_ticket_trigger(client):
    token = _login(client)
    created = client.post(
        "/v1/workflows",
        headers=_auth(token),
        json={
            "name": "On ticket created",
            "trigger_type": "ticket.created",
            "definition": {
                "actions": [
                    {"type": "log", "params": {"message": "ticket flow"}},
                    {
                        "type": "ticket.add_note",
                        "params": {"body": "Auto note from workflow"},
                    },
                ]
            },
        },
    )
    assert created.status_code == 200, created.text
    wf = created.json()["workflow"]
    assert wf["status"] == "draft"

    published = client.post(
        f"/v1/workflows/{wf['id']}/publish",
        headers=_auth(token),
    )
    assert published.status_code == 200, published.text
    assert published.json()["status"] == "active"

    ticket = client.post(
        "/v1/support/tickets",
        headers=_auth(token),
        json={"subject": "Workflow trigger me"},
    )
    assert ticket.status_code == 200, ticket.text
    ticket_id = ticket.json()["id"]

    runs = client.get(
        f"/v1/workflows/{wf['id']}/runs",
        headers=_auth(token),
    )
    assert runs.status_code == 200, runs.text
    items = runs.json()["items"]
    assert len(items) >= 1
    assert items[0]["trigger_type"] == "ticket.created"
    assert items[0]["status"] == "succeeded"

    events = client.get(
        f"/v1/support/tickets/{ticket_id}/events",
        headers=_auth(token),
    )
    assert events.status_code == 200
    bodies = [e.get("body") for e in events.json()["items"]]
    assert "Auto note from workflow" in bodies
