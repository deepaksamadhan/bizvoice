"""M12 Website Chat: widgets, public session/poll, inbox reply."""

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
    DB_M12_WEBCHAT,
    alembic,
    async_url,
    live_bizvoice_untouched,
    psql_scalar,
    recreate_disposable_db,
)

TEST_JWT = "test-jwt-secret-m12-website-chat-not-prod!"
PASSWORD = "WebsiteChatPass99!"
PEPPER = "test-pepper-m12-webchat-ok!"


@pytest.fixture(scope="module", autouse=True)
def _live_untouched():
    live_bizvoice_untouched()
    yield
    live_bizvoice_untouched()


@pytest.fixture(scope="module")
def webchat_db():
    assert DB_M12_WEBCHAT == "bizvoice_m12_webchat"
    validate_disposable_db_name(DB_M12_WEBCHAT, allow_live=False)
    recreate_disposable_db(DB_M12_WEBCHAT)
    alembic("upgrade", "head", db_name=DB_M12_WEBCHAT)
    return DB_M12_WEBCHAT


def test_head_is_0015(webchat_db):
    assert expected_alembic_head() == "0027_whatsapp_bot_completion"
    assert psql_scalar(webchat_db, "SELECT version_num FROM alembic_version;") == (
        "0027_whatsapp_bot_completion"
    )


def test_webchat_tables(webchat_db):
    for table in ("website_chat_widgets", "website_chat_sessions"):
        assert (
            psql_scalar(
                webchat_db, f"SELECT to_regclass('public.{table}') IS NOT NULL;"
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
                    "TRUNCATE website_chat_sessions, website_chat_widgets, "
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
def client(webchat_db):
    _seed(webchat_db)
    eng = create_async_engine(async_url(webchat_db), pool_pre_ping=True)
    Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)

    async def _override_db():
        async with Session() as session:
            yield session

    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        jwt_secret=TEST_JWT,
        jwt_algorithm="HS256",
        jwt_access_token_minutes=15,
        api_key_pepper=PEPPER,
        database_url=async_url(webchat_db),
        rate_limit_webchat_per_minute=200,
        app_env="test",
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


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "X-BizVoice-Tenant": "t_a"}


def test_widget_public_flow_and_inbox_reply(client):
    token = _login(client)

    created = client.post(
        "/v1/webchat/widgets",
        headers=_auth(token),
        json={
            "name": "Site widget",
            "greeting": "Hi there",
            "allowed_origins": ["https://shop.example"],
        },
    )
    assert created.status_code == 200, created.text
    widget = created.json()
    assert "widget_key" in widget
    widget_key = widget["widget_key"]
    assert widget_key.startswith("bw_")

    denied_origin = client.post(
        "/v1/public/webchat/sessions",
        headers={"X-Widget-Key": widget_key, "Origin": "https://evil.example"},
        json={"visitor_name": "Sam"},
    )
    assert denied_origin.status_code == 403

    session = client.post(
        "/v1/public/webchat/sessions",
        headers={"X-Widget-Key": widget_key, "Origin": "https://shop.example"},
        json={"visitor_name": "Sam", "visitor_email": "sam@example.com"},
    )
    assert session.status_code == 200, session.text
    sess = session.json()
    session_id = sess["session_id"]
    session_token = sess["session_token"]
    conversation_id = sess["conversation_id"]
    assert sess["greeting"] == "Hi there"

    posted = client.post(
        f"/v1/public/webchat/sessions/{session_id}/messages",
        headers={"X-Webchat-Session": session_token},
        json={"body": "Hello from site"},
    )
    assert posted.status_code == 200, posted.text

    listed = client.get(
        "/v1/platform/conversations?channel=website",
        headers=_auth(token),
    )
    assert listed.status_code == 200
    assert any(i["id"] == conversation_id for i in listed.json()["items"])

    replied = client.post(
        f"/v1/platform/conversations/{conversation_id}/reply",
        headers=_auth(token),
        json={"body": "Thanks for reaching out"},
    )
    assert replied.status_code == 200, replied.text
    assert replied.json()["channel"] == "website"

    polled = client.get(
        f"/v1/public/webchat/sessions/{session_id}/messages",
        headers={"X-Webchat-Session": session_token},
    )
    assert polled.status_code == 200
    bodies = [m["body"] for m in polled.json()["items"]]
    assert "Hello from site" in bodies
    assert "Thanks for reaching out" in bodies


def test_bad_widget_key(client):
    r = client.post(
        "/v1/public/webchat/sessions",
        headers={"X-Widget-Key": "bw_test_deadbeef_notarealsecretvalue1234567890"},
        json={},
    )
    assert r.status_code == 401
