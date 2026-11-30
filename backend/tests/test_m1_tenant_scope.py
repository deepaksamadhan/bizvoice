"""M1 Step 4: fail-closed tenant scoping (disposable DB only).

M1 tenant filters are not a substitute for M2 authentication / authorization.
"""

from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.bizchat.conversations import (
    AmbiguousWhatsAppAccountError,
    get_or_create_conversation,
    load_tenant,
    recent_history,
    resolve_account,
    resolve_inbound_whatsapp_account,
)
from app.db.models import WhatsAppConversation, WhatsAppMessage
from app.db.tenant_scope import (
    TenantRequiredError,
    apply_tenant_filter,
    get_for_tenant,
    require_tenant_id,
)
from tests.m1_disposable import (
    DB_0004_SCOPE,
    alembic,
    async_url,
    live_bizvoice_untouched,
    psql_ok,
    recreate_disposable_db,
)

ACCOUNT_A = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
ACCOUNT_B = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"
CONV_A = "cccccccc-cccc-cccc-cccc-cccccccccccc"
CONV_B = "dddddddd-dddd-dddd-dddd-dddddddddddd"
MSG_A = "11111111-1111-1111-1111-111111111111"
MSG_B = "22222222-2222-2222-2222-222222222222"
CONV_A_UUID = uuid.UUID(CONV_A)
CONV_B_UUID = uuid.UUID(CONV_B)
MSG_B_UUID = uuid.UUID(MSG_B)
ACCOUNT_A_UUID = uuid.UUID(ACCOUNT_A)


# --- unit: require_tenant_id (no DB) ---


def test_require_tenant_id_rejects_none():
    with pytest.raises(TenantRequiredError):
        require_tenant_id(None)


@pytest.mark.parametrize("bad", ["", "   ", "\t", "\n"])
def test_require_tenant_id_rejects_empty_and_whitespace(bad):
    with pytest.raises(TenantRequiredError):
        require_tenant_id(bad)


def test_require_tenant_id_normalizes():
    assert require_tenant_id("  t_a  ") == "t_a"


def test_apply_tenant_filter_rejects_missing():
    from sqlalchemy import select

    with pytest.raises(TenantRequiredError):
        apply_tenant_filter(select(WhatsAppMessage), WhatsAppMessage, None)


@pytest.mark.asyncio
async def test_inbound_resolver_fails_closed_on_ambiguous():
    """Defense in depth: multiple active matches raise (unique index is the primary guard)."""
    session = AsyncMock()
    result = MagicMock()
    result.all.return_value = [MagicMock(), MagicMock()]
    session.scalars = AsyncMock(return_value=result)
    with pytest.raises(AmbiguousWhatsAppAccountError):
        await resolve_inbound_whatsapp_account(session, phone_number_id="dup_phone")


# --- disposable DB isolation ---


@pytest.fixture(scope="module", autouse=True)
def _live_untouched():
    live_bizvoice_untouched()
    yield
    live_bizvoice_untouched()


@pytest.fixture(scope="module")
def prepared_scope_db():
    """Sync setup once: disposable schema + A/B fixtures (never touches bizvoice)."""
    recreate_disposable_db(DB_0004_SCOPE)
    alembic("upgrade", "head", db_name=DB_0004_SCOPE)
    seed = f"""
    INSERT INTO tenants (id, name, status, voice_enabled, whatsapp_enabled)
    VALUES
      ('t_a', 'Tenant A', 'active', true, true),
      ('t_b', 'Tenant B', 'active', true, true);

    INSERT INTO whatsapp_accounts (id, tenant_id, phone_number_id, is_active)
    VALUES
      ('{ACCOUNT_A}'::uuid, 't_a', 'phone_a', true),
      ('{ACCOUNT_B}'::uuid, 't_b', 'phone_b', true);

    INSERT INTO whatsapp_conversations (
      id, tenant_id, account_id, customer_phone, status
    ) VALUES
      ('{CONV_A}'::uuid, 't_a', '{ACCOUNT_A}'::uuid, '15550000001', 'open'),
      ('{CONV_B}'::uuid, 't_b', '{ACCOUNT_B}'::uuid, '15550000002', 'open');

    INSERT INTO whatsapp_messages (
      id, tenant_id, account_id, conversation_id, direction, from_phone,
      message_type, body, status
    ) VALUES
      (
        '{MSG_A}'::uuid, 't_a', '{ACCOUNT_A}'::uuid, '{CONV_A}'::uuid,
        'inbound', '15550000001', 'text', 'hello from A', 'received'
      ),
      (
        '{MSG_B}'::uuid, 't_b', '{ACCOUNT_B}'::uuid, '{CONV_B}'::uuid,
        'inbound', '15550000002', 'text', 'hello from B', 'received'
      );
    """
    result = psql_ok(DB_0004_SCOPE, seed)
    assert result.returncode == 0, result.stderr or result.stdout
    return DB_0004_SCOPE


@pytest_asyncio.fixture
async def session(prepared_scope_db):
    engine = create_async_engine(async_url(prepared_scope_db), pool_pre_ping=True)
    Session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with Session() as sess:
        yield sess
    await engine.dispose()


@pytest.mark.asyncio
async def test_same_tenant_can_read_own(session):
    conv = await get_for_tenant(session, WhatsAppConversation, CONV_A_UUID, "t_a")
    assert conv is not None
    assert conv.tenant_id == "t_a"

    history = await recent_history(
        session, tenant_id="t_a", conversation_id=CONV_A_UUID, limit=10
    )
    assert any(h["content"] == "hello from A" for h in history)

    account = await resolve_account(
        session, phone_number_id="phone_a", tenant_id="t_a"
    )
    assert account is not None
    assert account.id == ACCOUNT_A_UUID

    tenant = await load_tenant(session, "t_a")
    assert tenant is not None


@pytest.mark.asyncio
async def test_tenant_a_cannot_get_tenant_b_conversation(session):
    assert (
        await get_for_tenant(session, WhatsAppConversation, CONV_B_UUID, "t_a")
    ) is None


@pytest.mark.asyncio
async def test_tenant_a_cannot_get_tenant_b_messages(session):
    history = await recent_history(
        session, tenant_id="t_a", conversation_id=CONV_B_UUID, limit=10
    )
    assert history == []
    assert (await get_for_tenant(session, WhatsAppMessage, MSG_B_UUID, "t_a")) is None


@pytest.mark.asyncio
async def test_uuid_lookup_cannot_bypass_tenant(session):
    assert (
        await get_for_tenant(session, WhatsAppConversation, CONV_B_UUID, "t_a")
    ) is None
    assert (await get_for_tenant(session, WhatsAppMessage, MSG_B_UUID, "t_a")) is None
    assert (
        await get_for_tenant(session, WhatsAppConversation, CONV_B_UUID, "t_b")
    ) is not None


@pytest.mark.asyncio
async def test_resolve_account_requires_tenant_and_scopes(session):
    with pytest.raises(TenantRequiredError):
        await resolve_account(session, phone_number_id="phone_a", tenant_id="")

    assert (
        await resolve_account(session, phone_number_id="phone_b", tenant_id="t_a")
    ) is None


@pytest.mark.asyncio
async def test_inbound_resolver_discovers_by_phone(session):
    account = await resolve_inbound_whatsapp_account(
        session, phone_number_id="phone_b"
    )
    assert account is not None
    assert account.tenant_id == "t_b"
    assert await resolve_inbound_whatsapp_account(session, phone_number_id=None) is None


@pytest.mark.asyncio
async def test_get_or_create_conversation_scoped(session):
    with pytest.raises(TenantRequiredError):
        await get_or_create_conversation(
            session,
            tenant_id=" ",
            account_id=ACCOUNT_A_UUID,
            customer_phone="15559999999",
            contact_name=None,
        )

    row = await get_or_create_conversation(
        session,
        tenant_id="t_a",
        account_id=ACCOUNT_A_UUID,
        customer_phone="15550000001",
        contact_name="A",
    )
    assert row.id == CONV_A_UUID
    assert row.tenant_id == "t_a"
    await session.commit()


@pytest.mark.asyncio
async def test_phone_number_id_unique_assumption(session):
    """Schema uniqueness underpins inbound routing (0001 unique index)."""
    from sqlalchemy import text

    n = await session.scalar(
        text(
            "SELECT COUNT(*) FROM pg_indexes "
            "WHERE tablename = 'whatsapp_accounts' "
            "AND indexdef ILIKE '%UNIQUE%' "
            "AND indexdef ILIKE '%phone_number_id%'"
        )
    )
    assert int(n or 0) >= 1
