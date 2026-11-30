"""M4 conversation engine: schema, dual-write adapters, platform APIs."""

from __future__ import annotations

import asyncio
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.auth.passwords import hash_password
from app.auth.rbac import assign_user_system_role
from app.config import Settings, clear_settings_cache, get_settings
from app.conversations.adapters import sync_voice_call, sync_whatsapp_message
from app.db.disposable_guard import validate_disposable_db_name
from app.db.models import (
    Conversation,
    ConversationExternalRef,
    ConversationMessage,
    Membership,
    Tenant,
    User,
    VoiceCall,
    WhatsAppAccount,
    WhatsAppConversation,
    WhatsAppMessage,
)
from app.db.session import expected_alembic_head
from app.main import app
from tests.m1_disposable import (
    DB_M4_CONVERSATIONS,
    alembic,
    async_url,
    live_bizvoice_untouched,
    psql_scalar,
    recreate_disposable_db,
)

TEST_JWT = "test-jwt-secret-m4-conv-engine-not-prod!!"
PASSWORD = "ConvEnginePass99!"


@pytest.fixture(scope="module", autouse=True)
def _live_untouched():
    live_bizvoice_untouched()
    yield
    live_bizvoice_untouched()


@pytest.fixture(scope="module")
def conv_db():
    assert DB_M4_CONVERSATIONS == "bizvoice_m4_conversations"
    validate_disposable_db_name(DB_M4_CONVERSATIONS, allow_live=False)
    recreate_disposable_db(DB_M4_CONVERSATIONS)
    alembic("upgrade", "head", db_name=DB_M4_CONVERSATIONS)
    return DB_M4_CONVERSATIONS


def test_head_is_0008(conv_db):
    assert expected_alembic_head() == "0027_whatsapp_bot_completion"
    assert psql_scalar(conv_db, "SELECT version_num FROM alembic_version;") == (
        "0027_whatsapp_bot_completion"
    )


def test_conversation_tables_exist(conv_db):
    for table in (
        "conversations",
        "conversation_messages",
        "conversation_participants",
        "conversation_external_refs",
    ):
        assert (
            psql_scalar(
                conv_db,
                f"SELECT to_regclass('public.{table}') IS NOT NULL;",
            )
            == "t"
        )
    assert (
        psql_scalar(
            conv_db,
            "SELECT code FROM permissions WHERE code = 'conversations.read';",
        )
        == "conversations.read"
    )


def _seed(db_name: str) -> None:
    async def _run():
        eng = create_async_engine(async_url(db_name), pool_pre_ping=True)
        Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)
        async with Session() as session:
            await session.execute(
                text(
                    "TRUNCATE conversation_messages, conversation_participants, "
                    "conversation_external_refs, conversations, "
                    "whatsapp_messages, whatsapp_conversations, whatsapp_accounts, "
                    "voice_messages, voice_calls, "
                    "user_roles, role_permissions, roles, "
                    "api_keys, memberships, users, "
                    "tenants, organizations RESTART IDENTITY CASCADE"
                )
            )
            # Keep permissions catalog rows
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
def client(conv_db):
    _seed(conv_db)
    eng = create_async_engine(async_url(conv_db), pool_pre_ping=True)
    Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)

    async def _override_db():
        async with Session() as session:
            yield session

    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        jwt_secret=TEST_JWT,
        jwt_algorithm="HS256",
        jwt_access_token_minutes=15,
        api_key_pepper="test-pepper-m4-conv-ok!!",
        database_url=async_url(conv_db),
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


def test_whatsapp_dual_write_and_platform_api(client, conv_db):
    token = _login(client)

    async def _seed_wa():
        eng = create_async_engine(async_url(conv_db), pool_pre_ping=True)
        Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)
        async with Session() as session:
            account = WhatsAppAccount(
                tenant_id="t_a",
                business_account_id="waba",
                phone_number_id="pnid-m4",
                display_phone_number="15550001111",
                access_token="token",
                is_active=True,
            )
            session.add(account)
            await session.flush()
            wa_conv = WhatsAppConversation(
                tenant_id="t_a",
                account_id=account.id,
                customer_phone="15551234567",
                contact_name="Pat",
                status="open",
            )
            session.add(wa_conv)
            await session.flush()
            msg = WhatsAppMessage(
                tenant_id="t_a",
                account_id=account.id,
                conversation_id=wa_conv.id,
                direction="inbound",
                wa_message_id="wamid.m4test",
                from_phone="15551234567",
                to_phone="15550001111",
                message_type="text",
                body="Hello platform",
                status="received",
            )
            session.add(msg)
            await session.flush()
            await sync_whatsapp_message(
                session, wa_conversation=wa_conv, wa_message=msg
            )
            await session.commit()
            return wa_conv.id
        await eng.dispose()

    wa_id = asyncio.run(_seed_wa())

    listed = client.get(
        "/v1/platform/conversations",
        headers=_auth(token),
        params={"channel": "whatsapp"},
    )
    assert listed.status_code == 200, listed.text
    items = listed.json()["items"]
    assert len(items) >= 1
    assert items[0]["channel"] == "whatsapp"
    conv_id = items[0]["id"]

    detail = client.get(
        f"/v1/platform/conversations/{conv_id}",
        headers=_auth(token),
    )
    assert detail.status_code == 200, detail.text
    body = detail.json()
    assert body["channel_refs"]
    assert body["channel_refs"][0]["external_type"] == "whatsapp_conversation"
    assert body["channel_refs"][0]["external_id"] == str(wa_id)

    msgs = client.get(
        f"/v1/platform/conversations/{conv_id}/messages",
        headers=_auth(token),
    )
    assert msgs.status_code == 200, msgs.text
    assert any(m["body"] == "Hello platform" for m in msgs.json()["items"])


def test_voice_dual_write(client, conv_db):
    token = _login(client)

    async def _seed_voice():
        eng = create_async_engine(async_url(conv_db), pool_pre_ping=True)
        Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)
        async with Session() as session:
            call = VoiceCall(
                tenant_id="t_a",
                provider_call_id=f"rtc-{uuid.uuid4()}",
                direction="inbound",
                from_e164="15557654321",
                to_e164="15550009999",
                status="active",
            )
            session.add(call)
            await session.flush()
            await sync_voice_call(session, call=call)
            await session.commit()
            return call.id
        await eng.dispose()

    call_id = asyncio.run(_seed_voice())

    listed = client.get(
        "/v1/platform/conversations",
        headers=_auth(token),
        params={"channel": "voice"},
    )
    assert listed.status_code == 200, listed.text
    items = listed.json()["items"]
    assert any(
        any(
            r.get("external_id") == str(call_id)
            for r in (
                client.get(
                    f"/v1/platform/conversations/{i['id']}",
                    headers=_auth(token),
                ).json()["channel_refs"]
            )
        )
        for i in items
    )


def test_tenant_isolation_refs(conv_db):
    _seed(conv_db)

    async def _run():
        eng = create_async_engine(async_url(conv_db), pool_pre_ping=True)
        Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)
        async with Session() as session:
            if await session.get(Tenant, "t_b") is None:
                session.add(
                    Tenant(
                        id="t_b",
                        name="B",
                        status="active",
                        voice_enabled=True,
                        whatsapp_enabled=True,
                    )
                )
                await session.flush()
            call = VoiceCall(
                tenant_id="t_a",
                provider_call_id=f"iso-{uuid.uuid4()}",
                direction="inbound",
                from_e164="100",
                to_e164="200",
                status="active",
            )
            session.add(call)
            await session.flush()
            await sync_voice_call(session, call=call)
            await session.commit()

            other = await session.scalar(
                select(Conversation).where(Conversation.tenant_id == "t_b")
            )
            assert other is None
            mine = await session.scalar(
                select(ConversationExternalRef).where(
                    ConversationExternalRef.external_id == call.id,
                    ConversationExternalRef.tenant_id == "t_a",
                )
            )
            assert mine is not None
            msgs = (
                await session.scalars(
                    select(ConversationMessage).where(
                        ConversationMessage.conversation_id == mine.conversation_id
                    )
                )
            ).all()
            assert msgs == []
        await eng.dispose()

    asyncio.run(_run())
