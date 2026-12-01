"""Hard guards for disposable Postgres targets used by Alembic / M1 tests.

Never drop, reset, truncate, or migrate the normal development database `bizvoice`.
"""

from __future__ import annotations

from urllib.parse import urlparse

# Exact name of the normal development / live DB — always rejected unless
# ALEMBIC_ALLOW_LIVE=1 is set for an explicitly approved ops step.
FORBIDDEN_DB_NAME = "bizvoice"

# Only these names may be created, dropped, truncated, or migrated by M1 tooling.
ALLOWED_DISPOSABLE_DB_NAMES: frozenset[str] = frozenset(
    {
        "bizvoice_m1_fresh",
        "bizvoice_m1_existing",
        "bizvoice_m1_restore",
        "bizvoice_m1_0002_fresh",
        "bizvoice_m1_0002_existing",
        "bizvoice_m1_0004_scope",
        "bizvoice_m1_0005_seed",
        "bizvoice_m2_0003_auth",
        "bizvoice_m2_0002_login",
        "bizvoice_m2_0003_authz",
        "bizvoice_m2_0004_keys",
        # Local uvicorn / manual M2 auth (never the live `bizvoice` DB)
        "bizvoice_m2_dev",
        "bizvoice_m3_0004_rbac",
        "bizvoice_m3_agents",
        "bizvoice_m4_conversations",
        "bizvoice_m5_integrations",
        "bizvoice_m6_tools",
        "bizvoice_m7_knowledge",
        "bizvoice_m9_crm",
        "bizvoice_m10_sales",
        "bizvoice_m11_inbox",
        "bizvoice_m12_webchat",
        "bizvoice_m13_support",
        "bizvoice_m14_campaigns",
        "bizvoice_m15_workflows",
        "bizvoice_m16_analytics",
        "bizvoice_m17_iid",
        "bizvoice_m18_orgadmin",
        "bizvoice_m19_billing",
        "bizvoice_m20_webhooks",
        "bizvoice_m21_contact_record",
        "bizvoice_m22_crm_tasks",
        "bizvoice_m23_tasks_full",
        "bizvoice_m24_deals_full",
        "bizvoice_m25_contacts_full",
        "bizvoice_m26_companies_full",
        "bizvoice_m27_crm_wf_email",
    }
)


def database_name_from_url(url: str) -> str:
    """Extract the database name from a SQLAlchemy / Postgres URL."""
    cleaned = (url or "").strip()
    if not cleaned:
        raise RuntimeError("Database URL is empty")
    # SQLAlchemy async URLs are fine for urlparse
    parsed = urlparse(cleaned)
    name = (parsed.path or "").lstrip("/")
    if not name:
        raise RuntimeError(f"Database URL has no database name: {cleaned!r}")
    # Ignore querystring fragments if somehow present in path
    return name.split("?")[0]


def validate_disposable_db_name(db_name: str, *, allow_live: bool = False) -> str:
    """Validate a database name for migration / destructive test ops.

    - Always reject empty names.
    - Reject `bizvoice` unless allow_live=True (ops override).
    - Otherwise require membership in ALLOWED_DISPOSABLE_DB_NAMES.
    """
    name = (db_name or "").strip()
    if not name:
        raise RuntimeError("Database name is empty")

    if name == FORBIDDEN_DB_NAME:
        if allow_live:
            return name
        raise RuntimeError(
            f"Refusing database name {name!r}: this is the normal development "
            "database. Use an allowlisted disposable name "
            f"(one of: {sorted(ALLOWED_DISPOSABLE_DB_NAMES)})."
        )

    if name not in ALLOWED_DISPOSABLE_DB_NAMES:
        raise RuntimeError(
            f"Refusing database name {name!r}: not in disposable allowlist "
            f"{sorted(ALLOWED_DISPOSABLE_DB_NAMES)}. "
            f"Never use {FORBIDDEN_DB_NAME!r}."
        )
    return name


def validate_alembic_target_url(url: str, *, allow_live: bool = False) -> str:
    """Validate URL for Alembic; print and return the database name."""
    db_name = database_name_from_url(url)
    validated = validate_disposable_db_name(db_name, allow_live=allow_live)
    print(f"[alembic] target database validated: {validated}", flush=True)
    print(f"[alembic] target url (redacted user/pass): …/{validated}", flush=True)
    return validated


def assert_safe_to_destroy(db_name: str) -> str:
    """Extra gate before dropdb / createdb / truncate in tests or scripts."""
    name = validate_disposable_db_name(db_name, allow_live=False)
    if name == FORBIDDEN_DB_NAME:
        raise RuntimeError("Refusing to destroy the normal development database")
    return name
