"""M11 Unified Inbox: assign/status/filters + WhatsApp reply routing."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, patch
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.auth.passwords import hash_password
from app.auth.rbac import assign_user_system_role
from app.config import Settings, clear_settings_cache, get_settings
from app.conversations.adapters import sync_whatsapp_message
from app.db.disposable_guard import validate_disposable_db_name
from app.db.models import (
    Conversation,
    Membership,
    Tenant,
    User,
    WhatsAppAccount,
    WhatsAppConversation,
    WhatsAppMessage,
)
from app.db.session import expected_alembic_head
from app.main import app
from tests.m1_disposable import (
    DB_M11_INBOX,
    alembic,
    async_url,
    live_bizvoice_untouched,
    psql_scalar,
    recreate_disposable_db,
)

TEST_JWT = "test-jwt-secret-m11-unified-inbox-not-prod!"
PASSWORD = "UnifiedInboxPass99!"


@pytest.fixture(scope="module", autouse=True)
def _live_untouched():
    live_bizvoice_untouched()
    yield
    live_bizvoice_untouched()


@pytest.fixture(scope="module")
def inbox_db():
    assert DB_M11_INBOX == "bizvoice_m11_inbox"
    validate_disposable_db_name(DB_M11_INBOX, allow_live=False)
    recreate_disposable_db(DB_M11_INBOX)
    alembic("upgrade", "head", db_name=DB_M11_INBOX)
    return DB_M11_INBOX


def test_head_is_0014(inbox_db):
    assert expected_alembic_head() == "0027_whatsapp_bot_completion"
    assert psql_scalar(inbox_db, "SELECT version_num FROM alembic_version;") == (
        "0027_whatsapp_bot_completion"
    )


def test_assigned_user_column(inbox_db):
    assert (
        psql_scalar(
            inbox_db,
            "SELECT COUNT(*) FROM information_schema.columns "
            "WHERE table_name='conversations' AND column_name='assigned_user_id';",
        )
        == "1"
    )


def _seed(db_name: str) -> tuple[str, str]:
    ids: dict[str, str] = {}

    async def _run():
        eng = create_async_engine(async_url(db_name), pool_pre_ping=True)
        Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)
        async with Session() as session:
            await session.execute(
                text(
                    "TRUNCATE conversation_messages, conversation_participants, "
                    "conversation_external_refs, conversations, "
                    "whatsapp_messages, whatsapp_conversations, whatsapp_accounts, "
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
            ids["owner"] = str(owner.id)
            ids["member"] = str(member.id)
        await eng.dispose()

    asyncio.run(_run())
    return ids["owner"], ids["member"]


@pytest.fixture
def client(inbox_db):
    owner_id, member_id = _seed(inbox_db)
    eng = create_async_engine(async_url(inbox_db), pool_pre_ping=True)
    Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)

    async def _override_db():
        async with Session() as session:
            yield session

    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        jwt_secret=TEST_JWT,
        jwt_algorithm="HS256",
        jwt_access_token_minutes=15,
        api_key_pepper="test-pepper-m11-inbox-ok!!",
        database_url=async_url(inbox_db),
        rate_limit_whatsapp_per_minute=120,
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
        c.owner_id = owner_id  # type: ignore[attr-defined]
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


def _seed_platform_wa(db_name: str) -> str:
    async def _run() -> str:
        eng = create_async_engine(async_url(db_name), pool_pre_ping=True)
        Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)
        async with Session() as session:
            account = WhatsAppAccount(
                tenant_id="t_a",
                business_account_id="waba",
                phone_number_id="pnid-m11",
                display_phone_number="15550001111",
                access_token="token",
                is_active=True,
            )
            session.add(account)
            await session.flush()
            wa_conv = WhatsAppConversation(
                tenant_id="t_a",
                account_id=account.id,
                customer_phone="15559870001",
                contact_name="Inbox Pat",
                status="open",
            )
            session.add(wa_conv)
            await session.flush()
            msg = WhatsAppMessage(
                tenant_id="t_a",
                account_id=account.id,
                conversation_id=wa_conv.id,
                direction="inbound",
                wa_message_id="wamid.m11",
                from_phone="15559870001",
                to_phone="15550001111",
                message_type="text",
                body="Need help",
                status="received",
            )
            session.add(msg)
            await session.flush()
            await sync_whatsapp_message(
                session, wa_conversation=wa_conv, wa_message=msg
            )
            await session.commit()
            conv = await session.scalar(
                select(Conversation).where(
                    Conversation.tenant_id == "t_a",
                    Conversation.channel == "whatsapp",
                )
            )
            assert conv is not None
            return str(conv.id)
        await eng.dispose()

    return asyncio.run(_run())


def test_assign_close_and_filter(client, inbox_db):
    token = _login(client)
    conv_id = _seed_platform_wa(inbox_db)
    member_id = client.member_id  # type: ignore[attr-defined]

    patched = client.patch(
        f"/v1/platform/conversations/{conv_id}",
        headers=_auth(token),
        json={"assigned_user_id": member_id, "status": "closed"},
    )
    assert patched.status_code == 200, patched.text
    body = patched.json()
    assert body["assigned_user_id"] == member_id
    assert body["status"] == "closed"

    filtered = client.get(
        "/v1/platform/conversations?status=closed&assigned_user_id=" + member_id,
        headers=_auth(token),
    )
    assert filtered.status_code == 200
    assert any(i["id"] == conv_id for i in filtered.json()["items"])

    unassigned = client.get(
        "/v1/platform/conversations?unassigned=true",
        headers=_auth(token),
    )
    assert unassigned.status_code == 200
    assert all(i["id"] != conv_id for i in unassigned.json()["items"])


def test_member_cannot_write(client, inbox_db):
    owner = _login(client)
    member = _login(client, email="member@example.com")
    conv_id = _seed_platform_wa(inbox_db)

    denied = client.patch(
        f"/v1/platform/conversations/{conv_id}",
        headers=_auth(member),
        json={"status": "closed"},
    )
    assert denied.status_code == 403

    # owner can still reopen
    ok = client.patch(
        f"/v1/platform/conversations/{conv_id}",
        headers=_auth(owner),
        json={"status": "open", "clear_assigned_user_id": True},
    )
    assert ok.status_code == 200


def test_whatsapp_reply_routes(client, inbox_db):
    token = _login(client)
    conv_id = _seed_platform_wa(inbox_db)

    mock_creds = type(
        "C",
        (),
        {
            "account_id": None,
            "access_token": "tok",
            "phone_number_id": "pnid-m11",
            "source": "db",
        },
    )()

    async def _fill_account_id():
        eng = create_async_engine(async_url(inbox_db), pool_pre_ping=True)
        Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)
        async with Session() as session:
            account = await session.scalar(select(WhatsAppAccount))
            assert account is not None
            mock_creds.account_id = account.id
        await eng.dispose()

    asyncio.run(_fill_account_id())

    with (
        patch(
            "app.conversations.reply.resolve_tenant_whatsapp_credentials",
            new=AsyncMock(return_value=mock_creds),
        ),
        patch(
            "app.conversations.reply.send_text_message",
            new=AsyncMock(
                return_value={"messages": [{"id": "wamid.reply.m11"}]}
            ),
        ),
    ):
        r = client.post(
            f"/v1/platform/conversations/{conv_id}/reply",
            headers=_auth(token),
            json={"body": "We can help"},
        )
    assert r.status_code == 200, r.text
    assert r.json()["ok"] is True
    assert r.json()["channel"] == "whatsapp"

    msgs = client.get(
        f"/v1/platform/conversations/{conv_id}/messages",
        headers=_auth(token),
    )
    assert msgs.status_code == 200
    bodies = [m["body"] for m in msgs.json()["items"]]
    assert "We can help" in bodies


def test_voice_reply_rejected(client, inbox_db):
    token = _login(client)

    async def _seed_voice() -> str:
        eng = create_async_engine(async_url(inbox_db), pool_pre_ping=True)
        Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)
        async with Session() as session:
            conv = Conversation(
                tenant_id="t_a",
                channel="voice",
                status="open",
                subject="+15550009999",
                metadata_json={"from_e164": "+15550009999"},
            )
            session.add(conv)
            await session.commit()
            return str(conv.id)
        await eng.dispose()

    conv_id = asyncio.run(_seed_voice())
    r = client.post(
        f"/v1/platform/conversations/{conv_id}/reply",
        headers=_auth(token),
        json={"body": "hello"},
    )
    assert r.status_code == 422
