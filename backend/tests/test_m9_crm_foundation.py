"""M9 Native CRM foundation: companies, contact identity, timeline, dual-write link."""

from __future__ import annotations

import asyncio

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
    Contact,
    Conversation,
    CrmActivity,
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
    DB_M9_CRM,
    alembic,
    async_url,
    live_bizvoice_untouched,
    psql_scalar,
    recreate_disposable_db,
)

TEST_JWT = "test-jwt-secret-m9-crm-foundation-not-prod!"
PASSWORD = "CrmFoundationPass99!"


@pytest.fixture(scope="module", autouse=True)
def _live_untouched():
    live_bizvoice_untouched()
    yield
    live_bizvoice_untouched()


@pytest.fixture(scope="module")
def crm_db():
    assert DB_M9_CRM == "bizvoice_m9_crm"
    validate_disposable_db_name(DB_M9_CRM, allow_live=False)
    recreate_disposable_db(DB_M9_CRM)
    alembic("upgrade", "head", db_name=DB_M9_CRM)
    return DB_M9_CRM


def test_head_is_0040(crm_db):
    assert expected_alembic_head() == "0040_hubspot_deals_full"
    assert psql_scalar(crm_db, "SELECT version_num FROM alembic_version;") == (
        "0040_hubspot_deals_full"
    )


def test_crm_tables(crm_db):
    assert (
        psql_scalar(crm_db, "SELECT to_regclass('public.companies') IS NOT NULL;")
        == "t"
    )
    assert (
        psql_scalar(
            crm_db, "SELECT to_regclass('public.crm_activities') IS NOT NULL;"
        )
        == "t"
    )
    assert (
        psql_scalar(
            crm_db,
            "SELECT COUNT(*) FROM information_schema.columns "
            "WHERE table_name='contacts' AND column_name='company_id';",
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
                    "TRUNCATE crm_activities, calendar_events, contacts, companies, "
                    "conversation_messages, conversation_participants, "
                    "conversation_external_refs, conversations, "
                    "whatsapp_messages, whatsapp_conversations, whatsapp_accounts, "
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
def client(crm_db):
    _seed(crm_db)
    eng = create_async_engine(async_url(crm_db), pool_pre_ping=True)
    Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)

    async def _override_db():
        async with Session() as session:
            yield session

    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        jwt_secret=TEST_JWT,
        jwt_algorithm="HS256",
        jwt_access_token_minutes=15,
        api_key_pepper="test-pepper-m9-crm-ok!!!!",
        database_url=async_url(crm_db),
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


def test_companies_and_contact_company_link(client):
    token = _login(client)
    co = client.post(
        "/v1/companies",
        headers=_auth(token),
        json={"name": "Acme Corp", "domain": "acme.test"},
    )
    assert co.status_code == 200, co.text
    company_id = co.json()["id"]

    c = client.post(
        "/v1/contacts",
        headers=_auth(token),
        json={
            "full_name": "Ada",
            "phone_e164": "+15550001111",
            "company_id": company_id,
            "lifecycle_status": "customer",
        },
    )
    assert c.status_code == 200, c.text
    body = c.json()
    assert body["company_id"] == company_id
    assert body["lifecycle_status"] == "customer"

    dup = client.post(
        "/v1/contacts",
        headers=_auth(token),
        json={"phone_e164": "15550001111", "full_name": "Other"},
    )
    assert dup.status_code == 409

    detail = client.get(f"/v1/contacts/{body['id']}", headers=_auth(token))
    assert detail.status_code == 200
    assert detail.json()["full_name"] == "Ada"


def test_activity_and_timeline(client):
    token = _login(client)
    c = client.post(
        "/v1/contacts",
        headers=_auth(token),
        json={"full_name": "Bob", "phone_e164": "+15550002222"},
    )
    assert c.status_code == 200, c.text
    cid = c.json()["id"]

    act = client.post(
        f"/v1/contacts/{cid}/activities",
        headers=_auth(token),
        json={"activity_type": "note", "subject": "Follow up", "body": "Call tomorrow"},
    )
    assert act.status_code == 200, act.text

    tl = client.get(f"/v1/contacts/{cid}/timeline", headers=_auth(token))
    assert tl.status_code == 200, tl.text
    items = tl.json()["items"]
    assert any(i.get("subject") == "Follow up" for i in items)


def test_tenant_isolation_companies(client, crm_db):
    token = _login(client)
    co = client.post(
        "/v1/companies",
        headers=_auth(token),
        json={"name": "Secret Co"},
    )
    assert co.status_code == 200
    company_id = co.json()["id"]

    # Same user but wrong tenant header → 403 or empty
    r = client.get(
        f"/v1/companies/{company_id}",
        headers=_auth(token, tenant="t_b"),
    )
    assert r.status_code in {403, 404}


def test_whatsapp_dual_write_sets_contact(client, crm_db):
    token = _login(client)

    async def _seed_and_sync():
        eng = create_async_engine(async_url(crm_db), pool_pre_ping=True)
        Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)
        async with Session() as session:
            account = WhatsAppAccount(
                tenant_id="t_a",
                business_account_id="waba",
                phone_number_id="pnid-m9",
                display_phone_number="15550009999",
                access_token="token",
                is_active=True,
            )
            session.add(account)
            await session.flush()
            wa_conv = WhatsAppConversation(
                tenant_id="t_a",
                account_id=account.id,
                customer_phone="+15559876543",
                contact_name="Pat CRM",
                status="open",
            )
            session.add(wa_conv)
            await session.flush()
            msg = WhatsAppMessage(
                tenant_id="t_a",
                account_id=account.id,
                conversation_id=wa_conv.id,
                direction="inbound",
                wa_message_id="wamid.m9test",
                from_phone="+15559876543",
                to_phone="15550009999",
                message_type="text",
                body="Hello CRM",
                status="received",
            )
            session.add(msg)
            await session.flush()
            await sync_whatsapp_message(
                session, wa_conversation=wa_conv, wa_message=msg
            )
            await session.commit()

            contact = await session.scalar(
                select(Contact).where(
                    Contact.tenant_id == "t_a",
                    Contact.phone_e164 == "+15559876543",
                )
            )
            assert contact is not None
            assert contact.full_name == "Pat CRM"
            conv = await session.scalar(
                select(Conversation).where(
                    Conversation.tenant_id == "t_a",
                    Conversation.contact_id == contact.id,
                )
            )
            assert conv is not None
            acts = (
                await session.scalars(
                    select(CrmActivity).where(CrmActivity.contact_id == contact.id)
                )
            ).all()
            assert any(a.activity_type == "message" for a in acts)
            return str(contact.id)
        await eng.dispose()

    contact_id = asyncio.run(_seed_and_sync())
    tl = client.get(
        f"/v1/contacts/{contact_id}/timeline",
        headers=_auth(token),
    )
    assert tl.status_code == 200, tl.text
    assert len(tl.json()["items"]) >= 1

    linked = client.get(
        f"/v1/contacts/{contact_id}/conversations",
        headers=_auth(token),
    )
    assert linked.status_code == 200
    assert len(linked.json()["items"]) >= 1
