"""M21 HubSpot-style contact record: owner/lifecycle events, tasks, meetings,
company M2M, attachments, timeline filters, AI insights."""

from __future__ import annotations

import asyncio
import io
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import AsyncMock, patch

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
    DB_M21_CONTACT_RECORD,
    alembic,
    async_url,
    live_bizvoice_untouched,
    psql_scalar,
    recreate_disposable_db,
)

TEST_JWT = "test-jwt-secret-m21-contact-record-not-prod!"
PASSWORD = "ContactRecordPass99!"
HEAD = "0039_hubspot_tasks_full"


@pytest.fixture(scope="module", autouse=True)
def _live_untouched():
    live_bizvoice_untouched()
    yield
    live_bizvoice_untouched()


@pytest.fixture(scope="module")
def record_db(tmp_path_factory):
    assert DB_M21_CONTACT_RECORD == "bizvoice_m21_contact_record"
    validate_disposable_db_name(DB_M21_CONTACT_RECORD, allow_live=False)
    recreate_disposable_db(DB_M21_CONTACT_RECORD)
    alembic("upgrade", "head", db_name=DB_M21_CONTACT_RECORD)
    return DB_M21_CONTACT_RECORD


def test_head_is_0038(record_db):
    assert expected_alembic_head() == HEAD
    assert psql_scalar(record_db, "SELECT version_num FROM alembic_version;") == HEAD


def test_record_tables(record_db):
    for table in (
        "crm_tasks",
        "contact_companies",
        "crm_attachments",
        "crm_contact_insights",
    ):
        assert (
            psql_scalar(
                record_db, f"SELECT to_regclass('public.{table}') IS NOT NULL;"
            )
            == "t"
        )
    for col in ("owner_user_id", "city", "lead_status"):
        assert (
            psql_scalar(
                record_db,
                "SELECT COUNT(*) FROM information_schema.columns "
                f"WHERE table_name='contacts' AND column_name='{col}';",
            )
            == "1"
        )


def _seed(db_name: str) -> None:
    async def _run():
        eng = create_async_engine(async_url(db_name), pool_pre_ping=True)
        Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)
        async with Session() as session:
            await session.execute(
                text(
                    "TRUNCATE crm_contact_insights, crm_attachments, crm_tasks, "
                    "contact_companies, crm_activities, calendar_events, "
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
            member = User(
                email="member@example.com",
                password_hash=hash_password(PASSWORD),
                full_name="Member Two",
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
def client(record_db, tmp_path):
    _seed(record_db)
    eng = create_async_engine(async_url(record_db), pool_pre_ping=True)
    Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)

    async def _override_db():
        async with Session() as session:
            yield session

    attachments = tmp_path / "attachments"
    attachments.mkdir()
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        jwt_secret=TEST_JWT,
        jwt_algorithm="HS256",
        jwt_access_token_minutes=15,
        api_key_pepper="test-pepper-m21-contact-ok!!!",
        database_url=async_url(record_db),
        openai_api_key="",
        attachments_dir=str(attachments),
        attachments_max_bytes=10 * 1024 * 1024,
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
        yield c, settings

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
        "full_name": "Ada Lovelace",
        "phone_e164": "+15550001111",
        "email": "ada@example.com",
        "lifecycle_status": "lead",
        **extra,
    }
    r = client.post("/v1/contacts", headers=_auth(token), json=payload)
    assert r.status_code == 200, r.text
    return r.json()


def test_owner_lifecycle_write_system_activity(client):
    c, _ = client
    token = _login(c)
    body = _create_contact(c, token)
    cid = body["id"]

    members = c.get("/v1/tenants/t_a/members", headers=_auth(token))
    assert members.status_code == 200, members.text
    member_id = next(
        m["user_id"] for m in members.json()["items"] if m["email"] == "member@example.com"
    )

    patched = c.patch(
        f"/v1/contacts/{cid}",
        headers=_auth(token),
        json={
            "owner_user_id": member_id,
            "lifecycle_status": "opportunity",
            "lead_status": "open",
            "city": "London",
        },
    )
    assert patched.status_code == 200, patched.text
    detail = patched.json()
    assert detail["owner_user_id"] == member_id
    assert detail["owner"]["email"] == "member@example.com"
    assert detail["lifecycle_status"] == "opportunity"
    assert detail["lead_status"] == "open"
    assert detail["city"] == "London"

    tl = c.get(f"/v1/contacts/{cid}/timeline", headers=_auth(token))
    assert tl.status_code == 200, tl.text
    subjects = [i.get("subject") or "" for i in tl.json()["items"]]
    assert any("Lifecycle stage" in s for s in subjects)
    assert any("Lead status" in s for s in subjects)
    assert any("owner" in s.lower() for s in subjects)


def test_task_crud_writes_timeline(client):
    c, _ = client
    token = _login(c)
    cid = _create_contact(c, token, phone_e164="+15550002222")["id"]

    created = c.post(
        f"/v1/contacts/{cid}/tasks",
        headers=_auth(token),
        json={"title": "Follow up", "priority": "high", "task_type": "call"},
    )
    assert created.status_code == 200, created.text
    task = created.json()
    assert task["status"] == "not_started"
    assert task["priority"] == "high"
    tid = task["id"]

    done = c.patch(
        f"/v1/contacts/{cid}/tasks/{tid}",
        headers=_auth(token),
        json={"status": "completed"},
    )
    assert done.status_code == 200, done.text
    assert done.json()["status"] == "completed"
    assert done.json()["completed_at"]

    tl = c.get(
        f"/v1/contacts/{cid}/timeline",
        headers=_auth(token),
        params={"types": "task"},
    )
    assert tl.status_code == 200, tl.text
    subjects = [i.get("subject") or "" for i in tl.json()["items"]]
    assert any("Task created" in s for s in subjects)
    assert any("Task completed" in s for s in subjects)

    deleted = c.delete(f"/v1/contacts/{cid}/tasks/{tid}", headers=_auth(token))
    assert deleted.status_code == 200


def test_meeting_create(client):
    c, _ = client
    token = _login(c)
    cid = _create_contact(c, token, phone_e164="+15550003333")["id"]
    starts = datetime.now(timezone.utc) + timedelta(days=1)
    ends = starts + timedelta(minutes=30)

    meeting = c.post(
        f"/v1/contacts/{cid}/meetings",
        headers=_auth(token),
        json={
            "title": "Discovery call",
            "description": "Walk through needs",
            "starts_at": starts.isoformat(),
            "ends_at": ends.isoformat(),
        },
    )
    assert meeting.status_code == 200, meeting.text
    body = meeting.json()
    assert body["meeting"]["title"] == "Discovery call"
    assert body["activity_id"]

    listed = c.get(f"/v1/contacts/{cid}/meetings", headers=_auth(token))
    assert listed.status_code == 200
    assert any(m["title"] == "Discovery call" for m in listed.json()["items"])

    cal = c.get(
        "/v1/calendar/events",
        headers=_auth(token),
        params={"contact_id": cid},
    )
    assert cal.status_code == 200
    assert any(e["title"] == "Discovery call" for e in cal.json()["items"])


def test_companies_m2m_primary_switch(client):
    c, _ = client
    token = _login(c)
    a = c.post(
        "/v1/companies", headers=_auth(token), json={"name": "Acme", "domain": "acme.test"}
    )
    b = c.post(
        "/v1/companies", headers=_auth(token), json={"name": "Beta", "domain": "beta.test"}
    )
    assert a.status_code == 200 and b.status_code == 200
    a_id, b_id = a.json()["id"], b.json()["id"]

    contact = _create_contact(
        c, token, phone_e164="+15550004444", company_id=a_id
    )
    cid = contact["id"]
    assert contact["company_id"] == a_id

    detail = c.get(f"/v1/contacts/{cid}", headers=_auth(token))
    assert detail.status_code == 200
    companies = detail.json()["companies"]
    assert len(companies) == 1
    assert companies[0]["company_id"] == a_id
    assert companies[0]["is_primary"] is True

    linked = c.post(
        f"/v1/contacts/{cid}/companies",
        headers=_auth(token),
        json={"company_id": b_id, "is_primary": True, "label": "Billing"},
    )
    assert linked.status_code == 200, linked.text
    items = linked.json()["items"]
    assert len(items) == 2
    primary = next(i for i in items if i["is_primary"])
    assert primary["company_id"] == b_id
    assert primary["label"] == "Billing"

    refreshed = c.get(f"/v1/contacts/{cid}", headers=_auth(token))
    assert refreshed.json()["company_id"] == b_id
    assert refreshed.json()["company"] == "Beta"

    unlinked = c.delete(
        f"/v1/contacts/{cid}/companies/{b_id}", headers=_auth(token)
    )
    assert unlinked.status_code == 200
    remaining = unlinked.json()["items"]
    assert len(remaining) == 1
    assert remaining[0]["company_id"] == a_id
    assert remaining[0]["is_primary"] is True


def test_attachments_upload_download_delete_and_size_limit(client):
    c, settings = client
    token = _login(c)
    cid = _create_contact(c, token, phone_e164="+15550005555")["id"]

    files = {
        "file": ("brief.pdf", io.BytesIO(b"%PDF-1.4 hello"), "application/pdf"),
    }
    up = c.post(
        f"/v1/contacts/{cid}/attachments",
        headers=_auth(token),
        files=files,
    )
    assert up.status_code == 200, up.text
    att = up.json()
    assert att["filename"] == "brief.pdf"
    assert att["size_bytes"] == len(b"%PDF-1.4 hello")
    aid = att["id"]

    listed = c.get(f"/v1/contacts/{cid}/attachments", headers=_auth(token))
    assert listed.status_code == 200
    assert any(a["id"] == aid for a in listed.json()["items"])

    dl = c.get(
        f"/v1/contacts/{cid}/attachments/{aid}/download",
        headers=_auth(token),
    )
    assert dl.status_code == 200
    assert dl.content == b"%PDF-1.4 hello"

    # Stored under attachments_dir
    stored = list(Path(settings.attachments_dir).rglob("*"))
    assert any(p.is_file() for p in stored)

    too_big = c.post(
        f"/v1/contacts/{cid}/attachments",
        headers=_auth(token),
        files={
            "file": (
                "huge.pdf",
                io.BytesIO(b"x" * (settings.attachments_max_bytes + 1)),
                "application/pdf",
            )
        },
    )
    assert too_big.status_code == 413

    bad_type = c.post(
        f"/v1/contacts/{cid}/attachments",
        headers=_auth(token),
        files={"file": ("x.exe", io.BytesIO(b"MZ"), "application/x-msdownload")},
    )
    assert bad_type.status_code == 415

    deleted = c.delete(
        f"/v1/contacts/{cid}/attachments/{aid}", headers=_auth(token)
    )
    assert deleted.status_code == 200
    assert c.get(
        f"/v1/contacts/{cid}/attachments/{aid}/download", headers=_auth(token)
    ).status_code == 404


def test_timeline_types_and_paging(client):
    c, _ = client
    token = _login(c)
    cid = _create_contact(c, token, phone_e164="+15550006666")["id"]

    for i in range(3):
        r = c.post(
            f"/v1/contacts/{cid}/activities",
            headers=_auth(token),
            json={"activity_type": "note", "subject": f"Note {i}", "body": f"Body {i}"},
        )
        assert r.status_code == 200
    c.post(
        f"/v1/contacts/{cid}/activities",
        headers=_auth(token),
        json={
            "activity_type": "email",
            "subject": "Hello",
            "body": "Logged mail",
            "metadata": {"email_to": "ada@example.com"},
        },
    )

    notes = c.get(
        f"/v1/contacts/{cid}/timeline",
        headers=_auth(token),
        params={"types": "note", "limit": 2},
    )
    assert notes.status_code == 200, notes.text
    page = notes.json()
    assert len(page["items"]) == 2
    assert all(i.get("category") == "note" for i in page["items"])
    assert page["next_before"]
    assert page["counts"].get("note", 0) >= 3

    more = c.get(
        f"/v1/contacts/{cid}/timeline",
        headers=_auth(token),
        params={"types": "note", "limit": 10, "before": page["next_before"]},
    )
    assert more.status_code == 200
    assert len(more.json()["items"]) >= 1

    emails = c.get(
        f"/v1/contacts/{cid}/timeline",
        headers=_auth(token),
        params={"types": "email"},
    )
    assert emails.status_code == 200
    assert any(i.get("subject") == "Hello" for i in emails.json()["items"])

    # Manual activity edit/delete
    note_id = page["items"][0]["id"]
    edited = c.patch(
        f"/v1/contacts/{cid}/activities/{note_id}",
        headers=_auth(token),
        json={"body": "Edited body"},
    )
    assert edited.status_code == 200
    assert edited.json()["body"] == "Edited body"
    assert c.delete(
        f"/v1/contacts/{cid}/activities/{note_id}", headers=_auth(token)
    ).status_code == 200


def test_insights_disabled_without_openai_key(client):
    c, _ = client
    token = _login(c)
    cid = _create_contact(c, token, phone_e164="+15550007777")["id"]

    got = c.get(f"/v1/contacts/{cid}/insights", headers=_auth(token))
    assert got.status_code == 200, got.text
    assert got.json()["enabled"] is False
    assert got.json()["insights"] is None

    refresh = c.post(f"/v1/contacts/{cid}/insights/refresh", headers=_auth(token))
    assert refresh.status_code == 200
    assert refresh.json()["enabled"] is False


def test_insights_refresh_with_mocked_openai(client):
    c, settings = client
    token = _login(c)
    cid = _create_contact(c, token, phone_e164="+15550008888")["id"]
    c.post(
        f"/v1/contacts/{cid}/activities",
        headers=_auth(token),
        json={"activity_type": "note", "subject": "Pricing", "body": "Asked about enterprise plan"},
    )

    settings.openai_api_key = "sk-test-fake"
    payload = {
        "summary_points": [{"text": "Discussed pricing", "sources": ["S1"]}],
        "suggested_actions": [{"text": "Send quote", "sources": ["S1"]}],
        "recent_interactions": [{"text": "Note about pricing", "sources": ["S1"]}],
        "sentiment": {
            "label": "positive",
            "score": 0.8,
            "explanation": "Interested buyer",
        },
        "challenges": [],
        "positive_feedback": [{"text": "Liked the demo", "sources": ["S1"]}],
    }

    with patch(
        "app.crm.insights._complete_json",
        new=AsyncMock(return_value=payload),
    ):
        refreshed = c.post(
            f"/v1/contacts/{cid}/insights/refresh", headers=_auth(token)
        )
    assert refreshed.status_code == 200, refreshed.text
    body = refreshed.json()
    assert body["enabled"] is True
    assert body["insights"]["summary_points"][0]["text"] == "Discussed pricing"
    assert body["insights"]["sentiment"]["label"] == "positive"
    assert body["source_count"] >= 1

    cached = c.get(f"/v1/contacts/{cid}/insights", headers=_auth(token))
    assert cached.status_code == 200
    assert cached.json()["insights"]["summary_points"][0]["text"] == "Discussed pricing"

    with patch(
        "app.crm.insights._complete_json",
        new=AsyncMock(return_value={"answer": "They asked about enterprise.", "sources": ["S1"]}),
    ):
        asked = c.post(
            f"/v1/contacts/{cid}/insights/ask",
            headers=_auth(token),
            json={"question": "What did they ask?"},
        )
    assert asked.status_code == 200, asked.text
    assert asked.json()["enabled"] is True
    assert "enterprise" in (asked.json()["answer"] or "").lower()
