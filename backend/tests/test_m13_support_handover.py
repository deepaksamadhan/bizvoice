"""M13 Support / Handover: tickets, notes, conversation handover."""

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
from app.db.models import Conversation, Membership, Tenant, User
from app.db.session import expected_alembic_head
from app.main import app
from tests.m1_disposable import (
    DB_M13_SUPPORT,
    alembic,
    async_url,
    live_bizvoice_untouched,
    psql_scalar,
    recreate_disposable_db,
)

TEST_JWT = "test-jwt-secret-m13-support-handover-not-prod!"
PASSWORD = "SupportHandoverPass99!"


@pytest.fixture(scope="module", autouse=True)
def _live_untouched():
    live_bizvoice_untouched()
    yield
    live_bizvoice_untouched()


@pytest.fixture(scope="module")
def support_db():
    assert DB_M13_SUPPORT == "bizvoice_m13_support"
    validate_disposable_db_name(DB_M13_SUPPORT, allow_live=False)
    recreate_disposable_db(DB_M13_SUPPORT)
    alembic("upgrade", "head", db_name=DB_M13_SUPPORT)
    return DB_M13_SUPPORT


def test_head_is_0016(support_db):
    assert expected_alembic_head() == "0027_whatsapp_bot_completion"
    assert psql_scalar(support_db, "SELECT version_num FROM alembic_version;") == (
        "0027_whatsapp_bot_completion"
    )


def test_support_tables(support_db):
    for table in ("support_tickets", "support_ticket_events"):
        assert (
            psql_scalar(
                support_db, f"SELECT to_regclass('public.{table}') IS NOT NULL;"
            )
            == "t"
        )


def _seed(db_name: str) -> str:
    ids: dict[str, str] = {}

    async def _run():
        eng = create_async_engine(async_url(db_name), pool_pre_ping=True)
        Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)
        async with Session() as session:
            await session.execute(
                text(
                    "TRUNCATE support_ticket_events, support_tickets, "
                    "conversation_messages, conversation_participants, "
                    "conversation_external_refs, conversations, "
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
            ids["member"] = str(member.id)
        await eng.dispose()

    asyncio.run(_run())
    return ids["member"]


@pytest.fixture
def client(support_db):
    member_id = _seed(support_db)
    eng = create_async_engine(async_url(support_db), pool_pre_ping=True)
    Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)

    async def _override_db():
        async with Session() as session:
            yield session

    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        jwt_secret=TEST_JWT,
        jwt_algorithm="HS256",
        jwt_access_token_minutes=15,
        api_key_pepper="test-pepper-m13-support-ok!",
        database_url=async_url(support_db),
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
        c.member_id = member_id  # type: ignore[attr-defined]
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


def _seed_conversation(db_name: str) -> str:
    async def _run() -> str:
        eng = create_async_engine(async_url(db_name), pool_pre_ping=True)
        Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)
        try:
            async with Session() as session:
                conv = Conversation(
                    tenant_id="t_a",
                    channel="website",
                    status="open",
                    subject="Need help",
                    metadata_json={},
                )
                session.add(conv)
                await session.commit()
                return str(conv.id)
        finally:
            await eng.dispose()

    return asyncio.run(_run())


def test_create_ticket_and_note(client):
    token = _login(client)
    created = client.post(
        "/v1/support/tickets",
        headers=_auth(token),
        json={"subject": "Billing question", "priority": "high"},
    )
    assert created.status_code == 200, created.text
    ticket = created.json()
    assert ticket["number"] == 1
    assert ticket["status"] == "open"

    note = client.post(
        f"/v1/support/tickets/{ticket['id']}/notes",
        headers=_auth(token),
        json={"body": "Customer called twice"},
    )
    assert note.status_code == 200, note.text
    assert note.json()["event_type"] == "note"

    events = client.get(
        f"/v1/support/tickets/{ticket['id']}/events",
        headers=_auth(token),
    )
    assert events.status_code == 200
    types = [e["event_type"] for e in events.json()["items"]]
    assert "created" in types
    assert "note" in types


def test_handover_from_conversation(client, support_db):
    token = _login(client)
    conv_id = _seed_conversation(support_db)
    member_id = client.member_id  # type: ignore[attr-defined]

    handed = client.post(
        f"/v1/platform/conversations/{conv_id}/handover",
        headers=_auth(token),
        json={
            "assigned_user_id": member_id,
            "subject": "Escalated chat",
            "note": "Please take over",
            "priority": "high",
        },
    )
    assert handed.status_code == 200, handed.text
    body = handed.json()
    assert body["ok"] is True
    assert body["ticket"]["conversation_id"] == conv_id
    assert body["ticket"]["assigned_user_id"] == member_id
    assert body["conversation"]["assigned_user_id"] == member_id
    assert body["conversation"]["support_ticket_id"] == body["ticket"]["id"]

    listed = client.get(
        "/v1/support/tickets?status=open",
        headers=_auth(token),
    )
    assert listed.status_code == 200
    assert any(t["id"] == body["ticket"]["id"] for t in listed.json()["items"])


def test_member_cannot_write_tickets(client):
    member = _login(client, email="member@example.com")
    denied = client.post(
        "/v1/support/tickets",
        headers=_auth(member),
        json={"subject": "Nope"},
    )
    assert denied.status_code == 403
