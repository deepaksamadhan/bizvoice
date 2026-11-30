"""baseline: current live BizVoice schema (pre-M1 hygiene)

Revision ID: 0001_baseline
Revises:
Create Date: 2026-11-23

Verified against live `bizvoice` schema snapshot.
Intentionally does NOT add foreign keys on whatsapp_messages
(account_id / conversation_id / tenant_id) — those are 0002.
No PostgreSQL extensions were present on live beyond plpgsql.
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_baseline"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "tenants",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("voice_enabled", sa.Boolean(), nullable=False),
        sa.Column("whatsapp_enabled", sa.Boolean(), nullable=False),
        sa.Column("system_prompt", sa.Text(), nullable=True),
        sa.Column("greeting", sa.Text(), nullable=True),
        sa.Column("transfer_target", sa.String(length=32), nullable=True),
        sa.Column("crm_webhook_url", sa.String(length=512), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="tenants_pkey"),
    )

    op.create_table(
        "whatsapp_accounts",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("phone_number_id", sa.String(length=64), nullable=False),
        sa.Column("business_account_id", sa.String(length=64), nullable=True),
        sa.Column("display_phone_number", sa.String(length=32), nullable=True),
        sa.Column("access_token", sa.Text(), nullable=True),
        sa.Column("verify_token", sa.String(length=255), nullable=True),
        sa.Column("app_secret", sa.String(length=255), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="whatsapp_accounts_tenant_id_fkey",
        ),
        sa.PrimaryKeyConstraint("id", name="whatsapp_accounts_pkey"),
    )
    op.create_index(
        "ix_whatsapp_accounts_tenant_id",
        "whatsapp_accounts",
        ["tenant_id"],
        unique=False,
    )
    op.create_index(
        "ix_whatsapp_accounts_phone_number_id",
        "whatsapp_accounts",
        ["phone_number_id"],
        unique=True,
    )

    op.create_table(
        "whatsapp_conversations",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("account_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("customer_phone", sa.String(length=32), nullable=False),
        sa.Column("contact_name", sa.String(length=255), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("last_message_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["whatsapp_accounts.id"],
            name="whatsapp_conversations_account_id_fkey",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="whatsapp_conversations_tenant_id_fkey",
        ),
        sa.PrimaryKeyConstraint("id", name="whatsapp_conversations_pkey"),
        sa.UniqueConstraint(
            "account_id",
            "customer_phone",
            name="uq_wa_conversation_account_customer",
        ),
    )
    op.create_index(
        "ix_whatsapp_conversations_tenant_id",
        "whatsapp_conversations",
        ["tenant_id"],
        unique=False,
    )
    op.create_index(
        "ix_whatsapp_conversations_account_id",
        "whatsapp_conversations",
        ["account_id"],
        unique=False,
    )
    op.create_index(
        "ix_whatsapp_conversations_customer_phone",
        "whatsapp_conversations",
        ["customer_phone"],
        unique=False,
    )

    # Live schema: NO foreign keys on whatsapp_messages (preserved for 0002)
    op.create_table(
        "whatsapp_messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("direction", sa.String(length=16), nullable=False),
        sa.Column("wa_message_id", sa.String(length=128), nullable=True),
        sa.Column("from_phone", sa.String(length=32), nullable=False),
        sa.Column("to_phone", sa.String(length=32), nullable=True),
        sa.Column("contact_name", sa.String(length=255), nullable=True),
        sa.Column("message_type", sa.String(length=32), nullable=False),
        sa.Column("body", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("phone_number_id", sa.String(length=64), nullable=True),
        sa.Column("reply_to_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("raw_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("account_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name="whatsapp_messages_pkey"),
        sa.UniqueConstraint("wa_message_id", name="whatsapp_messages_wa_message_id_key"),
    )
    op.create_index(
        "ix_whatsapp_messages_tenant_id",
        "whatsapp_messages",
        ["tenant_id"],
        unique=False,
    )
    op.create_index(
        "ix_whatsapp_messages_from_phone",
        "whatsapp_messages",
        ["from_phone"],
        unique=False,
    )
    op.create_index(
        "ix_whatsapp_messages_direction",
        "whatsapp_messages",
        ["direction"],
        unique=False,
    )
    op.create_index(
        "ix_whatsapp_messages_account_id",
        "whatsapp_messages",
        ["account_id"],
        unique=False,
    )
    op.create_index(
        "ix_whatsapp_messages_conversation_id",
        "whatsapp_messages",
        ["conversation_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_whatsapp_messages_conversation_id", table_name="whatsapp_messages")
    op.drop_index("ix_whatsapp_messages_account_id", table_name="whatsapp_messages")
    op.drop_index("ix_whatsapp_messages_direction", table_name="whatsapp_messages")
    op.drop_index("ix_whatsapp_messages_from_phone", table_name="whatsapp_messages")
    op.drop_index("ix_whatsapp_messages_tenant_id", table_name="whatsapp_messages")
    op.drop_table("whatsapp_messages")

    op.drop_index("ix_whatsapp_conversations_customer_phone", table_name="whatsapp_conversations")
    op.drop_index("ix_whatsapp_conversations_account_id", table_name="whatsapp_conversations")
    op.drop_index("ix_whatsapp_conversations_tenant_id", table_name="whatsapp_conversations")
    op.drop_table("whatsapp_conversations")

    op.drop_index("ix_whatsapp_accounts_phone_number_id", table_name="whatsapp_accounts")
    op.drop_index("ix_whatsapp_accounts_tenant_id", table_name="whatsapp_accounts")
    op.drop_table("whatsapp_accounts")

    op.drop_table("tenants")
