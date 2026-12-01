"""Phase 2–3: CRM outbox workflow dispatch + email open/click tracking."""

from __future__ import annotations

import asyncio
import time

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
    alembic,
    async_url,
    live_bizvoice_untouched,
    psql_scalar,
    recreate_disposable_db,
)

DB_NAME = "bizvoice_m27_crm_wf_email"
TEST_JWT = "test-jwt-secret-crm-wf-email-tracking-not-prod!"
PASSWORD = "CrmWorkflowEmailPass99!"
HEAD = "0045_crm_events_email"


@pytest.fixture(scope="module", autouse=True)
def _live_untouched():
    live_bizvoice_untouched()
    yield
    live_bizvoice_untouched()


@pytest.fixture(scope="module")
def tracking_db():
    validate_disposable_db_name(DB_NAME, allow_live=False)
    recreate_disposable_db(DB_NAME)
    alembic("upgrade", "head", db_name=DB_NAME)
    assert expected_alembic_head() == HEAD
    assert psql_scalar(DB_NAME, "SELECT version_num FROM alembic_version;") == HEAD
    for table in (
        "crm_events",
        "workflow_jobs",
        "email_messages",
        "email_tracking_events",
    ):
        assert (
            psql_scalar(DB_NAME, f"SELECT to_regclass('public.{table}') IS NOT NULL;")
            == "t"
        )
    return DB_NAME


def _seed(db_name: str) -> None:
    async def _run():
        eng = create_async_engine(async_url(db_name), pool_pre_ping=True)
        Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)
        async with Session() as session:
            await session.execute(
                text(
                    "TRUNCATE workflow_runs, workflow_versions, workflows, "
                    "workflow_jobs, crm_events, email_tracking_events, email_messages, "
                    "crm_activities, contacts, "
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
def client(tracking_db):
    _seed(tracking_db)
    eng = create_async_engine(async_url(tracking_db), pool_pre_ping=True)
    Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)

    async def _override_db():
        async with Session() as session:
            yield session

    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        jwt_secret=TEST_JWT,
        jwt_algorithm="HS256",
        jwt_access_token_minutes=15,
        api_key_pepper="test-pepper-crm-wf-email-ok!",
        database_url=async_url(tracking_db),
        public_base_url="http://testserver",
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


def test_contact_created_dispatches_workflow(client):
    token = _login(client)
    created = client.post(
        "/v1/workflows",
        headers=_auth(token),
        json={
            "name": "On contact created",
            "trigger_type": "contact.created",
            "definition": {
                "actions": [
                    {"type": "log", "params": {"message": "contact created"}},
                    {
                        "type": "crm.log_activity",
                        "params": {
                            "subject": "Workflow greeted contact",
                            "activity_type": "note",
                        },
                    },
                ]
            },
        },
    )
    assert created.status_code == 200, created.text
    wf_id = created.json()["workflow"]["id"]
    pub = client.post(f"/v1/workflows/{wf_id}/publish", headers=_auth(token))
    assert pub.status_code == 200, pub.text

    contact = client.post(
        "/v1/contacts",
        headers=_auth(token),
        json={
            "full_name": "Workflow Target",
            "email": "wf.target@example.com",
        },
    )
    assert contact.status_code == 200, contact.text
    contact_id = contact.json()["id"]

    # BackgroundTasks run inside TestClient; give drain a moment if needed.
    deadline = time.time() + 5
    items = []
    while time.time() < deadline:
        runs = client.get(f"/v1/workflows/{wf_id}/runs", headers=_auth(token))
        assert runs.status_code == 200, runs.text
        items = runs.json()["items"]
        if items:
            break
        time.sleep(0.1)
    assert len(items) >= 1
    assert items[0]["trigger_type"] == "contact.created"
    assert items[0]["status"] == "succeeded"
    assert items[0]["trigger_payload"]["contact_id"] == contact_id

    feed = client.get("/v1/activity?activity_type=note", headers=_auth(token))
    assert feed.status_code == 200, feed.text
    subjects = [i.get("subject") for i in feed.json()["items"]]
    assert "Workflow greeted contact" in subjects


def test_email_open_and_click_tracking(client):
    token = _login(client)
    contact = client.post(
        "/v1/contacts",
        headers=_auth(token),
        json={"full_name": "Track Me", "email": "track.me@example.com"},
    )
    assert contact.status_code == 200, contact.text
    contact_id = contact.json()["id"]

    email = client.post(
        "/v1/emails",
        headers=_auth(token),
        json={
            "to_addresses": "track.me@example.com",
            "subject": "Hello tracked",
            "body_html": '<p>Click <a href="https://example.com/offer">here</a></p>',
            "contact_id": contact_id,
        },
    )
    assert email.status_code == 200, email.text
    body = email.json()
    token_t = body["tracking_token"]
    email_id = body["id"]
    assert body["open_count"] == 0

    pixel = client.get(f"/v1/t/o/{token_t}.gif")
    assert pixel.status_code == 200
    assert pixel.headers["content-type"].startswith("image/gif")

    detail = client.get(f"/v1/emails/{email_id}", headers=_auth(token))
    assert detail.status_code == 200, detail.text
    d = detail.json()
    assert d["open_count"] >= 1
    assert d["first_opened_at"] is not None
    assert any(e["event_type"] == "open" for e in d["events"])

    links = (d.get("metadata") or {}).get("tracked_links") or {}
    assert links
    link_id = next(iter(links.keys()))
    click = client.get(f"/v1/t/c/{token_t}/{link_id}", follow_redirects=False)
    assert click.status_code in {302, 307}
    assert click.headers["location"] == "https://example.com/offer"

    detail2 = client.get(f"/v1/emails/{email_id}", headers=_auth(token))
    assert detail2.json()["click_count"] >= 1

    feed = client.get("/v1/activity?activity_type=email", headers=_auth(token))
    assert feed.status_code == 200, feed.text
    types = {i["activity_type"] for i in feed.json()["items"]}
    assert "email" in types or "email_open" in types or "email_click" in types
