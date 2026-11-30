"""Disposable-DB tests for 0002_m1_tenant_hygiene.

Uses only allowlisted DBs:
  - bizvoice_m1_0002_fresh
  - bizvoice_m1_0002_existing

Never migrates, drops, resets, or truncates the normal `bizvoice` database.

Backfill match/unmatch assertions use disposable fixtures only — not live data.
"""

from __future__ import annotations

import uuid

import pytest

from tests.m1_disposable import (
    DB_0002_EXISTING,
    DB_0002_FRESH,
    alembic,
    live_bizvoice_untouched,
    psql_ok,
    psql_scalar,
    recreate_disposable_db,
)

ACCOUNT_ID = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
OTHER_ACCOUNT_ID = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"
MATCH_MSG_ID = "11111111-1111-1111-1111-111111111111"
UNMATCH_MSG_ID = "22222222-2222-2222-2222-222222222222"
PHONE_MATCH = "phone_match_001"
PHONE_OTHER_TENANT = "phone_other_tenant_001"


def _seed_baseline_fixtures(db_name: str) -> None:
    """Insert tenants/accounts/messages after 0001, before 0002.

    Fixture design (disposable only):
    - match row: same tenant + phone_number_id as account → should backfill
    - unmatched row: phone exists on another tenant's account → stay NULL
    """
    sql = f"""
    INSERT INTO tenants (id, name, status, voice_enabled, whatsapp_enabled)
    VALUES
      ('t_local', 'Local Tenant', 'active', true, true),
      ('t_other', 'Other Tenant', 'active', true, true);

    INSERT INTO whatsapp_accounts (
      id, tenant_id, phone_number_id, is_active
    ) VALUES
      ('{ACCOUNT_ID}'::uuid, 't_local', '{PHONE_MATCH}', true),
      ('{OTHER_ACCOUNT_ID}'::uuid, 't_other', '{PHONE_OTHER_TENANT}', true);

    INSERT INTO whatsapp_messages (
      id, tenant_id, direction, from_phone, message_type, status,
      phone_number_id, body, account_id, conversation_id
    ) VALUES
      (
        '{MATCH_MSG_ID}'::uuid, 't_local', 'inbound', '15550001111',
        'text', 'received', '{PHONE_MATCH}', 'match fixture', NULL, NULL
      ),
      (
        '{UNMATCH_MSG_ID}'::uuid, 't_local', 'inbound', '15550002222',
        'text', 'received', '{PHONE_OTHER_TENANT}', 'unmatched fixture', NULL, NULL
      );
    """
    result = psql_ok(db_name, sql)
    assert result.returncode == 0, result.stderr or result.stdout


@pytest.fixture(scope="module", autouse=True)
def _confirm_live_untouched_before_and_after():
    live_bizvoice_untouched()
    yield
    live_bizvoice_untouched()


def test_guard_rejects_migrate_url_targeting_bizvoice():
    """Alembic env must refuse the normal DB name without ALEMBIC_ALLOW_LIVE."""
    from app.db.disposable_guard import validate_alembic_target_url

    with pytest.raises(RuntimeError, match="normal development"):
        validate_alembic_target_url(
            "postgresql+asyncpg://bizvoice:bizvoice@127.0.0.1:5433/bizvoice",
            allow_live=False,
        )


def test_0002_fresh_upgrade_head():
    recreate_disposable_db(DB_0002_FRESH)
    # Pin to 0002 so this suite stays focused on tenant-hygiene (not later heads).
    alembic("upgrade", "0002_m1_tenant_hygiene", db_name=DB_0002_FRESH)

    assert psql_scalar(DB_0002_FRESH, "SELECT version_num FROM alembic_version;") == (
        "0002_m1_tenant_hygiene"
    )
    assert (
        psql_scalar(
            DB_0002_FRESH,
            "SELECT to_regclass('public.organizations') IS NOT NULL;",
        )
        == "t"
    )
    # Seed org exists even with no tenants
    assert (
        psql_scalar(
            DB_0002_FRESH,
            "SELECT COUNT(*) FROM organizations WHERE id='org_local';",
        )
        == "1"
    )
    # Indexes
    assert (
        psql_scalar(
            DB_0002_FRESH,
            "SELECT COUNT(*) FROM pg_indexes WHERE indexname="
            "'ix_whatsapp_messages_tenant_created';",
        )
        == "1"
    )
    assert (
        psql_scalar(
            DB_0002_FRESH,
            "SELECT COUNT(*) FROM pg_indexes WHERE indexname="
            "'ix_whatsapp_conversations_tenant_last_message';",
        )
        == "1"
    )
    # FKs on messages
    assert (
        psql_scalar(
            DB_0002_FRESH,
            "SELECT COUNT(*) FROM information_schema.table_constraints "
            "WHERE table_name='whatsapp_messages' AND constraint_type='FOREIGN KEY';",
        )
        == "3"
    )


def test_0002_existing_backfill_and_downgrade():
    recreate_disposable_db(DB_0002_EXISTING)
    alembic("upgrade", "0001_baseline", db_name=DB_0002_EXISTING)
    _seed_baseline_fixtures(DB_0002_EXISTING)

    before = int(psql_scalar(DB_0002_EXISTING, "SELECT COUNT(*) FROM whatsapp_messages;"))
    assert before == 2

    alembic("upgrade", "0002_m1_tenant_hygiene", db_name=DB_0002_EXISTING)

    after = int(psql_scalar(DB_0002_EXISTING, "SELECT COUNT(*) FROM whatsapp_messages;"))
    assert after == before == 2

    # org_local linked to t_local
    assert (
        psql_scalar(
            DB_0002_EXISTING,
            "SELECT organization_id FROM tenants WHERE id='t_local';",
        )
        == "org_local"
    )
    # Matching fixture backfilled
    match_account = psql_scalar(
        DB_0002_EXISTING,
        f"SELECT account_id::text FROM whatsapp_messages WHERE id='{MATCH_MSG_ID}';",
    )
    assert match_account == ACCOUNT_ID

    # Cross-tenant phone must stay NULL (tenant-safe)
    unmatch_account = psql_scalar(
        DB_0002_EXISTING,
        f"SELECT account_id FROM whatsapp_messages WHERE id='{UNMATCH_MSG_ID}';",
    )
    assert unmatch_account == ""  # psql -At prints empty for NULL

    # FK rejects invalid tenant_id insert
    bad = psql_ok(
        DB_0002_EXISTING,
        f"""
        INSERT INTO whatsapp_messages (
          id, tenant_id, direction, from_phone, message_type, status
        ) VALUES (
          '{uuid.uuid4()}'::uuid, 'no_such_tenant', 'inbound', '1', 'text', 'received'
        );
        """,
    )
    assert bad.returncode != 0
    assert "foreign key" in (bad.stderr + bad.stdout).lower()

    # Idempotent: upgrade to 0002 again should be no-op
    alembic("upgrade", "0002_m1_tenant_hygiene", db_name=DB_0002_EXISTING)
    assert (
        psql_scalar(
            DB_0002_EXISTING,
            "SELECT COUNT(*) FROM pg_indexes WHERE indexname="
            "'ix_whatsapp_messages_tenant_created';",
        )
        == "1"
    )

    # Downgrade removes 0002 objects only; messages survive; backfilled ids may remain
    alembic("downgrade", "0001_baseline", db_name=DB_0002_EXISTING)
    assert (
        psql_scalar(
            DB_0002_EXISTING,
            "SELECT version_num FROM alembic_version;",
        )
        == "0001_baseline"
    )
    assert (
        psql_scalar(
            DB_0002_EXISTING,
            "SELECT to_regclass('public.organizations') IS NULL;",
        )
        == "t"
    )
    assert (
        psql_scalar(
            DB_0002_EXISTING,
            "SELECT COUNT(*) FROM information_schema.columns "
            "WHERE table_name='tenants' AND column_name='organization_id';",
        )
        == "0"
    )
    assert (
        int(psql_scalar(DB_0002_EXISTING, "SELECT COUNT(*) FROM whatsapp_messages;"))
        == 2
    )
    # Composite indexes gone
    assert (
        psql_scalar(
            DB_0002_EXISTING,
            "SELECT COUNT(*) FROM pg_indexes WHERE indexname IN ("
            "'ix_whatsapp_messages_tenant_created',"
            "'ix_whatsapp_conversations_tenant_last_message'"
            ");",
        )
        == "0"
    )
    # Message FKs gone
    assert (
        psql_scalar(
            DB_0002_EXISTING,
            "SELECT COUNT(*) FROM information_schema.table_constraints "
            "WHERE table_name='whatsapp_messages' AND constraint_type='FOREIGN KEY';",
        )
        == "0"
    )
