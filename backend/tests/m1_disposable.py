"""Helpers for M1 disposable Postgres DBs on Docker :5433.

Never targets the normal development database `bizvoice`.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from app.db.disposable_guard import (
    ALLOWED_DISPOSABLE_DB_NAMES,
    FORBIDDEN_DB_NAME,
    assert_safe_to_destroy,
    validate_disposable_db_name,
)

BACKEND_ROOT = Path(__file__).resolve().parents[1]
PGHOST = os.environ.get("PGHOST", "127.0.0.1")
PGPORT = os.environ.get("PGPORT", "5433")
PGUSER = os.environ.get("PGUSER", "bizvoice")
PGPASSWORD = os.environ.get("PGPASSWORD", "bizvoice")

# Step 3 / 4 approved disposable names
DB_0002_FRESH = "bizvoice_m1_0002_fresh"
DB_0002_EXISTING = "bizvoice_m1_0002_existing"
DB_0004_SCOPE = "bizvoice_m1_0004_scope"
DB_0005_SEED = "bizvoice_m1_0005_seed"
DB_0003_AUTH = "bizvoice_m2_0003_auth"
DB_0002_LOGIN = "bizvoice_m2_0002_login"
DB_0003_AUTHZ = "bizvoice_m2_0003_authz"
DB_0004_KEYS = "bizvoice_m2_0004_keys"
DB_M2_DEV = "bizvoice_m2_dev"
DB_0004_RBAC = "bizvoice_m3_0004_rbac"
DB_M3_AGENTS = "bizvoice_m3_agents"
DB_M4_CONVERSATIONS = "bizvoice_m4_conversations"
DB_M5_INTEGRATIONS = "bizvoice_m5_integrations"
DB_M6_TOOLS = "bizvoice_m6_tools"
DB_M7_KNOWLEDGE = "bizvoice_m7_knowledge"
DB_M9_CRM = "bizvoice_m9_crm"
DB_M10_SALES = "bizvoice_m10_sales"
DB_M11_INBOX = "bizvoice_m11_inbox"
DB_M12_WEBCHAT = "bizvoice_m12_webchat"
DB_M13_SUPPORT = "bizvoice_m13_support"
DB_M14_CAMPAIGNS = "bizvoice_m14_campaigns"
DB_M15_WORKFLOWS = "bizvoice_m15_workflows"
DB_M16_ANALYTICS = "bizvoice_m16_analytics"
DB_M17_IID = "bizvoice_m17_iid"
DB_M18_ORGADMIN = "bizvoice_m18_orgadmin"
DB_M19_BILLING = "bizvoice_m19_billing"
DB_M20_WEBHOOKS = "bizvoice_m20_webhooks"
DB_M21_CONTACT_RECORD = "bizvoice_m21_contact_record"
DB_M22_CRM_TASKS = "bizvoice_m22_crm_tasks"
DB_M23_TASKS_FULL = "bizvoice_m23_tasks_full"
DB_M24_DEALS_FULL = "bizvoice_m24_deals_full"
DB_M25_CONTACTS_FULL = "bizvoice_m25_contacts_full"
DB_M26_COMPANIES_FULL = "bizvoice_m26_companies_full"


def async_url(db_name: str) -> str:
    validate_disposable_db_name(db_name, allow_live=False)
    return (
        f"postgresql+asyncpg://{PGUSER}:{PGPASSWORD}@{PGHOST}:{PGPORT}/{db_name}"
    )


def _pg_env() -> dict[str, str]:
    env = os.environ.copy()
    env["PGPASSWORD"] = PGPASSWORD
    return env


def _run(cmd: list[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        check=check,
        capture_output=True,
        text=True,
        env=_pg_env(),
        cwd=str(BACKEND_ROOT),
    )


def recreate_disposable_db(db_name: str) -> None:
    """Drop + create an allowlisted disposable DB. Refuses `bizvoice`."""
    assert_safe_to_destroy(db_name)
    if db_name == FORBIDDEN_DB_NAME:
        raise RuntimeError("refusing to recreate forbidden db")
    print(f"[m1-test] recreate disposable db: {db_name}", flush=True)
    _run(
        [
            "dropdb",
            "-h",
            PGHOST,
            "-p",
            PGPORT,
            "-U",
            PGUSER,
            "--if-exists",
            db_name,
        ]
    )
    _run(
        [
            "createdb",
            "-h",
            PGHOST,
            "-p",
            PGPORT,
            "-U",
            PGUSER,
            db_name,
        ]
    )


def alembic(*args: str, db_name: str) -> None:
    """Run alembic against an allowlisted disposable DB only."""
    validate_disposable_db_name(db_name, allow_live=False)
    env = _pg_env()
    env["ALEMBIC_DATABASE_URL"] = async_url(db_name)
    env.pop("ALEMBIC_ALLOW_LIVE", None)
    print(f"[m1-test] alembic {' '.join(args)} → {db_name}", flush=True)
    result = subprocess.run(
        [str(BACKEND_ROOT / ".venv" / "bin" / "alembic"), *args],
        cwd=str(BACKEND_ROOT),
        env=env,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        sys.stderr.write(result.stdout)
        sys.stderr.write(result.stderr)
        raise RuntimeError(
            f"alembic {args} failed on {db_name} (exit {result.returncode})"
        )
    # Surface validation print from env.py
    if result.stdout:
        print(result.stdout, end="" if result.stdout.endswith("\n") else "\n", flush=True)
    if result.stderr:
        print(result.stderr, end="" if result.stderr.endswith("\n") else "\n", flush=True)


def psql_scalar(db_name: str, sql: str) -> str:
    validate_disposable_db_name(db_name, allow_live=False)
    result = _run(
        [
            "psql",
            "-h",
            PGHOST,
            "-p",
            PGPORT,
            "-U",
            PGUSER,
            "-d",
            db_name,
            "-At",
            "-c",
            sql,
        ]
    )
    return result.stdout.strip()


def psql_ok(db_name: str, sql: str) -> subprocess.CompletedProcess[str]:
    """Run SQL; return CompletedProcess (check=False)."""
    validate_disposable_db_name(db_name, allow_live=False)
    return _run(
        [
            "psql",
            "-h",
            PGHOST,
            "-p",
            PGPORT,
            "-U",
            PGUSER,
            "-d",
            db_name,
            "-v",
            "ON_ERROR_STOP=1",
            "-c",
            sql,
        ],
        check=False,
    )


def live_bizvoice_untouched() -> None:
    """Sanity: disposable tests must not destroy or downgrade live ``bizvoice``.

    Pre-cutover: ``alembic_version`` absent.
    Post-cutover: revision stays at Alembic head and core tables remain.
    """
    has = _run(
        [
            "psql",
            "-h",
            PGHOST,
            "-p",
            PGPORT,
            "-U",
            PGUSER,
            "-d",
            FORBIDDEN_DB_NAME,
            "-At",
            "-c",
            "SELECT to_regclass('public.alembic_version') IS NOT NULL;",
        ]
    ).stdout.strip()
    if has == "f":
        return
    version = _run(
        [
            "psql",
            "-h",
            PGHOST,
            "-p",
            PGPORT,
            "-U",
            PGUSER,
            "-d",
            FORBIDDEN_DB_NAME,
            "-At",
            "-c",
            "SELECT version_num FROM alembic_version LIMIT 1;",
        ]
    ).stdout.strip()
    from app.db.session import expected_alembic_head

    head = expected_alembic_head()
    assert version in {
        head,
        "0003_m2_auth",
        "0004_m3_rbac",
        "0005_voice_calls",
        "0006_platform_expand",
        "0007_agent_studio",
        "0008_conversation_engine",
        "0009_integration_engine",
        "0010_tool_registry",
        "0011_knowledge_sources",
        "0012_m9_crm_foundation",
        "0013_m10_sales_engine",
        "0014_m11_unified_inbox",
        "0015_m12_website_chat",
        "0016_m13_support_handover",
        "0017_m14_campaign_engine",
        "0018_m15_workflow_builder",
        "0019_m16_analytics",
        "0020_m17_iid_tenant_config",
        "0021_m18_org_admin",
        "0022_m19_usage_billing",
        "0023_m20_developer_webhooks",
        "0024_create_lead_tool",
        "0025_lookup_caller_tool",
        "0026_agent_execution_mode",
        "0027_whatsapp_bot_completion",
        "0028_tenant_voice_engine",
        "0029_update_lead_tool",
        "0030_raya_style_prompt",
        "0031_receptionist_prompt",
        "0032_disable_rag_voice",
        "0033_iid_agent_rag",
        "0034_iid_bilingual_prompt",
        "0035_requirement_discovery",
        "0036_crm_hubspot_views",
        "0037_contact_record_hubspot",
        "0038_hubspot_task_statuses",
        "0039_hubspot_tasks_full",
        "0040_hubspot_deals_full",
        "0041_hubspot_contacts_full",
        "0042_hubspot_companies_full",
        "0043_company_create_fields",
        "0044_company_recommended",
        "0045_crm_events_email",
    }, (
        f"Live bizvoice revision drifted to {version!r}; "
        "disposable tests must not downgrade live"
    )
    users = _run(
        [
            "psql",
            "-h",
            PGHOST,
            "-p",
            PGPORT,
            "-U",
            PGUSER,
            "-d",
            FORBIDDEN_DB_NAME,
            "-At",
            "-c",
            "SELECT to_regclass('public.users') IS NOT NULL;",
        ]
    ).stdout.strip()
    assert users == "t", "Live bizvoice missing users table after cutover"


# Re-export allowlist for unit assertions
__all__ = [
    "ALLOWED_DISPOSABLE_DB_NAMES",
    "BACKEND_ROOT",
    "DB_0002_EXISTING",
    "DB_0002_FRESH",
    "DB_0004_SCOPE",
    "DB_0005_SEED",
    "DB_0003_AUTH",
    "DB_0002_LOGIN",
    "DB_0003_AUTHZ",
    "DB_0004_RBAC",
    "DB_M3_AGENTS",
    "DB_M4_CONVERSATIONS",
    "DB_M5_INTEGRATIONS",
    "DB_M6_TOOLS",
    "DB_M7_KNOWLEDGE",
    "DB_M9_CRM",
    "DB_M10_SALES",
    "DB_M11_INBOX",
    "DB_M12_WEBCHAT",
    "DB_M13_SUPPORT",
    "DB_M14_CAMPAIGNS",
    "DB_M15_WORKFLOWS",
    "DB_M16_ANALYTICS",
    "DB_M17_IID",
    "DB_M18_ORGADMIN",
    "DB_M19_BILLING",
    "DB_M20_WEBHOOKS",
    "DB_M21_CONTACT_RECORD",
    "DB_M22_CRM_TASKS",
    "DB_M23_TASKS_FULL",
    "DB_M24_DEALS_FULL",
    "DB_M25_CONTACTS_FULL",
    "DB_M26_COMPANIES_FULL",
    "FORBIDDEN_DB_NAME",
    "alembic",
    "async_url",
    "live_bizvoice_untouched",
    "psql_ok",
    "psql_scalar",
    "recreate_disposable_db",
]
