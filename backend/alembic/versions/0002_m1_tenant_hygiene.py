"""m1 tenant hygiene: organizations, backfill, FKs, indexes

Revision ID: 0002_m1_tenant_hygiene
Revises: 0001_baseline
Create Date: 2026-11-23

- Create organizations + nullable tenants.organization_id
- Idempotent seed org_local → link t_local
- Tenant-safe WhatsApp account_id backfill
- Fail closed on orphan FK candidates
- Add FKs on whatsapp_messages + composite indexes
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0002_m1_tenant_hygiene"
down_revision: Union[str, Sequence[str], None] = "0001_baseline"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

ORG_LOCAL_ID = "org_local"
TENANT_LOCAL_ID = "t_local"


def _count(conn, sql: str, **params) -> int:
    return int(conn.execute(sa.text(sql), params).scalar() or 0)


def _raise_orphans(conn, label: str, sql: str, **params) -> None:
    n = _count(conn, sql, **params)
    if n:
        raise RuntimeError(
            f"Orphan check failed for {label}: count={n}. "
            "Refusing to add foreign keys."
        )


def _index_exists(conn, name: str) -> bool:
    return bool(
        conn.execute(
            sa.text(
                "SELECT 1 FROM pg_indexes WHERE schemaname='public' AND indexname=:n"
            ),
            {"n": name},
        ).scalar()
    )


def _table_exists(conn, name: str) -> bool:
    return bool(
        conn.execute(
            sa.text("SELECT to_regclass(:n) IS NOT NULL"),
            {"n": f"public.{name}"},
        ).scalar()
    )


def _column_exists(conn, table: str, column: str) -> bool:
    return bool(
        conn.execute(
            sa.text(
                "SELECT 1 FROM information_schema.columns "
                "WHERE table_schema='public' AND table_name=:t AND column_name=:c"
            ),
            {"t": table, "c": column},
        ).scalar()
    )


def _fk_exists(conn, name: str) -> bool:
    return bool(
        conn.execute(
            sa.text(
                "SELECT 1 FROM pg_constraint WHERE conname=:n AND contype='f'"
            ),
            {"n": name},
        ).scalar()
    )


def upgrade() -> None:
    bind = op.get_bind()

    # Live DBs may already have an empty organizations table from pre-Alembic create_all.
    if not _table_exists(bind, "organizations"):
        op.create_table(
            "organizations",
            sa.Column("id", sa.String(length=64), nullable=False),
            sa.Column("name", sa.String(length=255), nullable=False),
            sa.Column("status", sa.String(length=32), nullable=False),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
                nullable=False,
            ),
            sa.PrimaryKeyConstraint("id", name="organizations_pkey"),
        )

    if not _column_exists(bind, "tenants", "organization_id"):
        op.add_column(
            "tenants",
            sa.Column("organization_id", sa.String(length=64), nullable=True),
        )
    if not _index_exists(bind, "ix_tenants_organization_id"):
        op.create_index(
            "ix_tenants_organization_id",
            "tenants",
            ["organization_id"],
            unique=False,
        )

    # Idempotent seed / link (explicit casts avoid asyncpg ambiguous $n types)
    bind.execute(
        sa.text(
            """
            INSERT INTO organizations (id, name, status)
            VALUES (
              CAST(:id AS VARCHAR(64)),
              CAST(:name AS VARCHAR(255)),
              CAST(:status AS VARCHAR(32))
            )
            ON CONFLICT (id) DO NOTHING
            """
        ),
        {"id": ORG_LOCAL_ID, "name": "Local Dev Organization", "status": "active"},
    )
    bind.execute(
        sa.text(
            """
            UPDATE tenants
            SET organization_id = CAST(:org_id AS VARCHAR(64))
            WHERE id = CAST(:tenant_id AS VARCHAR(64))
              AND (organization_id IS NULL OR organization_id = '')
            """
        ),
        {"org_id": ORG_LOCAL_ID, "tenant_id": TENANT_LOCAL_ID},
    )


    # Pre-FK orphan checks (fail closed)
    _raise_orphans(
        bind,
        "whatsapp_messages.tenant_id",
        """
        SELECT COUNT(*) FROM whatsapp_messages m
        LEFT JOIN tenants t ON t.id = m.tenant_id
        WHERE t.id IS NULL
        """,
    )
    _raise_orphans(
        bind,
        "whatsapp_messages.account_id",
        """
        SELECT COUNT(*) FROM whatsapp_messages m
        LEFT JOIN whatsapp_accounts a ON a.id = m.account_id
        WHERE m.account_id IS NOT NULL AND a.id IS NULL
        """,
    )
    _raise_orphans(
        bind,
        "whatsapp_messages.conversation_id",
        """
        SELECT COUNT(*) FROM whatsapp_messages m
        LEFT JOIN whatsapp_conversations c ON c.id = m.conversation_id
        WHERE m.conversation_id IS NOT NULL AND c.id IS NULL
        """,
    )
    _raise_orphans(
        bind,
        "tenants.organization_id",
        """
        SELECT COUNT(*) FROM tenants t
        LEFT JOIN organizations o ON o.id = t.organization_id
        WHERE t.organization_id IS NOT NULL AND o.id IS NULL
        """,
    )

    # Tenant-safe account backfill (unmatched stay NULL)
    bind.execute(
        sa.text(
            """
            UPDATE whatsapp_messages AS m
            SET account_id = a.id
            FROM whatsapp_accounts AS a
            WHERE m.account_id IS NULL
              AND m.phone_number_id IS NOT NULL
              AND m.phone_number_id = a.phone_number_id
              AND m.tenant_id = a.tenant_id
            """
        )
    )

    # Re-check account orphans after backfill
    _raise_orphans(
        bind,
        "whatsapp_messages.account_id (post-backfill)",
        """
        SELECT COUNT(*) FROM whatsapp_messages m
        LEFT JOIN whatsapp_accounts a ON a.id = m.account_id
        WHERE m.account_id IS NOT NULL AND a.id IS NULL
        """,
    )

    if not _fk_exists(bind, "tenants_organization_id_fkey"):
        op.create_foreign_key(
            "tenants_organization_id_fkey",
            "tenants",
            "organizations",
            ["organization_id"],
            ["id"],
        )
    if not _fk_exists(bind, "whatsapp_messages_tenant_id_fkey"):
        op.create_foreign_key(
            "whatsapp_messages_tenant_id_fkey",
            "whatsapp_messages",
            "tenants",
            ["tenant_id"],
            ["id"],
        )
    if not _fk_exists(bind, "whatsapp_messages_account_id_fkey"):
        op.create_foreign_key(
            "whatsapp_messages_account_id_fkey",
            "whatsapp_messages",
            "whatsapp_accounts",
            ["account_id"],
            ["id"],
        )
    if not _fk_exists(bind, "whatsapp_messages_conversation_id_fkey"):
        op.create_foreign_key(
            "whatsapp_messages_conversation_id_fkey",
            "whatsapp_messages",
            "whatsapp_conversations",
            ["conversation_id"],
            ["id"],
        )

    if not _index_exists(bind, "ix_whatsapp_messages_tenant_created"):
        op.create_index(
            "ix_whatsapp_messages_tenant_created",
            "whatsapp_messages",
            ["tenant_id", "created_at"],
            unique=False,
        )
    if not _index_exists(bind, "ix_whatsapp_conversations_tenant_last_message"):
        op.create_index(
            "ix_whatsapp_conversations_tenant_last_message",
            "whatsapp_conversations",
            ["tenant_id", "last_message_at"],
            unique=False,
        )


def downgrade() -> None:
    bind = op.get_bind()

    if _index_exists(bind, "ix_whatsapp_conversations_tenant_last_message"):
        op.drop_index(
            "ix_whatsapp_conversations_tenant_last_message",
            table_name="whatsapp_conversations",
        )
    if _index_exists(bind, "ix_whatsapp_messages_tenant_created"):
        op.drop_index(
            "ix_whatsapp_messages_tenant_created",
            table_name="whatsapp_messages",
        )

    op.drop_constraint(
        "whatsapp_messages_conversation_id_fkey",
        "whatsapp_messages",
        type_="foreignkey",
    )
    op.drop_constraint(
        "whatsapp_messages_account_id_fkey",
        "whatsapp_messages",
        type_="foreignkey",
    )
    op.drop_constraint(
        "whatsapp_messages_tenant_id_fkey",
        "whatsapp_messages",
        type_="foreignkey",
    )
    op.drop_constraint(
        "tenants_organization_id_fkey",
        "tenants",
        type_="foreignkey",
    )

    # Preserve message rows / account_id values; only undo org link column
    bind.execute(
        sa.text(
            "UPDATE tenants SET organization_id = NULL "
            "WHERE organization_id = CAST(:org_id AS VARCHAR(64))"
        ),
        {"org_id": ORG_LOCAL_ID},
    )
    op.drop_index("ix_tenants_organization_id", table_name="tenants")
    op.drop_column("tenants", "organization_id")
    op.drop_table("organizations")
