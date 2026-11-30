"""Unit tests for disposable DB name guards (no Postgres required)."""

from __future__ import annotations

import pytest

from app.db.disposable_guard import (
    ALLOWED_DISPOSABLE_DB_NAMES,
    FORBIDDEN_DB_NAME,
    assert_safe_to_destroy,
    database_name_from_url,
    validate_alembic_target_url,
    validate_disposable_db_name,
)


def test_forbidden_name_is_bizvoice():
    assert FORBIDDEN_DB_NAME == "bizvoice"


def test_approved_0002_names_are_allowlisted():
    assert "bizvoice_m1_0002_fresh" in ALLOWED_DISPOSABLE_DB_NAMES
    assert "bizvoice_m1_0002_existing" in ALLOWED_DISPOSABLE_DB_NAMES
    assert "bizvoice_m1_0004_scope" in ALLOWED_DISPOSABLE_DB_NAMES
    assert "bizvoice_m1_0005_seed" in ALLOWED_DISPOSABLE_DB_NAMES
    assert "bizvoice_m2_0003_auth" in ALLOWED_DISPOSABLE_DB_NAMES
    assert "bizvoice_m2_0002_login" in ALLOWED_DISPOSABLE_DB_NAMES
    assert "bizvoice_m2_0003_authz" in ALLOWED_DISPOSABLE_DB_NAMES
    assert "bizvoice_m3_agents" in ALLOWED_DISPOSABLE_DB_NAMES
    assert "bizvoice_m4_conversations" in ALLOWED_DISPOSABLE_DB_NAMES
    assert "bizvoice_m5_integrations" in ALLOWED_DISPOSABLE_DB_NAMES
    assert "bizvoice_m6_tools" in ALLOWED_DISPOSABLE_DB_NAMES
    assert "bizvoice_m7_knowledge" in ALLOWED_DISPOSABLE_DB_NAMES
    assert "bizvoice_m9_crm" in ALLOWED_DISPOSABLE_DB_NAMES
    assert "bizvoice_m10_sales" in ALLOWED_DISPOSABLE_DB_NAMES
    assert "bizvoice_m11_inbox" in ALLOWED_DISPOSABLE_DB_NAMES
    assert "bizvoice_m12_webchat" in ALLOWED_DISPOSABLE_DB_NAMES
    assert "bizvoice_m13_support" in ALLOWED_DISPOSABLE_DB_NAMES
    assert "bizvoice_m14_campaigns" in ALLOWED_DISPOSABLE_DB_NAMES
    assert "bizvoice_m15_workflows" in ALLOWED_DISPOSABLE_DB_NAMES
    assert "bizvoice_m16_analytics" in ALLOWED_DISPOSABLE_DB_NAMES
    assert "bizvoice_m17_iid" in ALLOWED_DISPOSABLE_DB_NAMES
    assert "bizvoice_m18_orgadmin" in ALLOWED_DISPOSABLE_DB_NAMES
    assert "bizvoice_m19_billing" in ALLOWED_DISPOSABLE_DB_NAMES
    assert "bizvoice_m20_webhooks" in ALLOWED_DISPOSABLE_DB_NAMES
    assert "bizvoice_m23_tasks_full" in ALLOWED_DISPOSABLE_DB_NAMES
    assert "bizvoice_m24_deals_full" in ALLOWED_DISPOSABLE_DB_NAMES


def test_reject_bizvoice_without_allow_live():
    with pytest.raises(RuntimeError, match="normal development"):
        validate_disposable_db_name("bizvoice")


def test_allow_bizvoice_only_with_allow_live_flag():
    assert validate_disposable_db_name("bizvoice", allow_live=True) == "bizvoice"


def test_reject_unknown_db_name():
    with pytest.raises(RuntimeError, match="not in disposable allowlist"):
        validate_disposable_db_name("postgres")


def test_assert_safe_to_destroy_rejects_bizvoice():
    with pytest.raises(RuntimeError):
        assert_safe_to_destroy("bizvoice")


def test_database_name_from_url():
    url = "postgresql+asyncpg://bizvoice:bizvoice@127.0.0.1:5433/bizvoice_m1_0002_fresh"
    assert database_name_from_url(url) == "bizvoice_m1_0002_fresh"


def test_validate_alembic_target_url_prints_and_accepts(capsys):
    url = "postgresql+asyncpg://u:p@127.0.0.1:5433/bizvoice_m1_0002_fresh"
    assert validate_alembic_target_url(url) == "bizvoice_m1_0002_fresh"
    out = capsys.readouterr().out
    assert "bizvoice_m1_0002_fresh" in out


def test_validate_alembic_target_url_rejects_live():
    url = "postgresql+asyncpg://u:p@127.0.0.1:5433/bizvoice"
    with pytest.raises(RuntimeError, match="normal development"):
        validate_alembic_target_url(url, allow_live=False)
