"""voice numbers/calls/messages + voice RBAC permissions

Revision ID: 0005_voice_calls
Revises: 0004_m3_rbac
Create Date: 2026-11-24
"""

from __future__ import annotations

import uuid
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005_voice_calls"
down_revision: Union[str, Sequence[str], None] = "0004_m3_rbac"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NEW_PERMISSIONS = (
    ("voice.read", "List voice calls and transcripts"),
    ("voice.write", "Manage voice numbers and call settings"),
)


def upgrade() -> None:
    op.create_table(
        "voice_numbers",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("e164", sa.String(length=32), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("direction", sa.String(length=16), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenants.id"], name="voice_numbers_tenant_id_fkey"
        ),
        sa.PrimaryKeyConstraint("id", name="voice_numbers_pkey"),
        sa.UniqueConstraint("e164", name="uq_voice_numbers_e164"),
    )
    op.create_index("ix_voice_numbers_tenant_id", "voice_numbers", ["tenant_id"])
    op.create_index("ix_voice_numbers_e164", "voice_numbers", ["e164"], unique=True)

    op.create_table(
        "voice_calls",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("provider_call_id", sa.String(length=128), nullable=False),
        sa.Column("direction", sa.String(length=16), nullable=False),
        sa.Column("from_e164", sa.String(length=32), nullable=True),
        sa.Column("to_e164", sa.String(length=32), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_sec", sa.Integer(), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("transfer_requested", sa.Boolean(), nullable=False),
        sa.Column("metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenants.id"], name="voice_calls_tenant_id_fkey"
        ),
        sa.PrimaryKeyConstraint("id", name="voice_calls_pkey"),
        sa.UniqueConstraint("provider_call_id", name="uq_voice_calls_provider_call_id"),
    )
    op.create_index("ix_voice_calls_tenant_id", "voice_calls", ["tenant_id"])
    op.create_index("ix_voice_calls_provider_call_id", "voice_calls", ["provider_call_id"])
    op.create_index("ix_voice_calls_status", "voice_calls", ["status"])
    op.create_index(
        "ix_voice_calls_tenant_started",
        "voice_calls",
        ["tenant_id", "started_at"],
    )

    op.create_table(
        "voice_messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("call_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["call_id"],
            ["voice_calls.id"],
            name="voice_messages_call_id_fkey",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenants.id"], name="voice_messages_tenant_id_fkey"
        ),
        sa.PrimaryKeyConstraint("id", name="voice_messages_pkey"),
    )
    op.create_index("ix_voice_messages_call_id", "voice_messages", ["call_id"])
    op.create_index("ix_voice_messages_tenant_id", "voice_messages", ["tenant_id"])

    # Seed new RBAC codes onto existing system roles.
    conn = op.get_bind()
    for code, desc in NEW_PERMISSIONS:
        conn.execute(
            sa.text(
                "INSERT INTO permissions (code, description) VALUES (:c, :d) "
                "ON CONFLICT (code) DO NOTHING"
            ),
            {"c": code, "d": desc},
        )

    roles = conn.execute(
        sa.text("SELECT id, name FROM roles WHERE is_system IS TRUE")
    ).mappings()
    for role in roles:
        codes = list(dict(NEW_PERMISSIONS).keys())
        if role["name"] == "member":
            codes = ["voice.read"]
        for code in codes:
            conn.execute(
                sa.text(
                    "INSERT INTO role_permissions (id, role_id, permission_code) "
                    "VALUES (:id, :rid, :code) "
                    "ON CONFLICT ON CONSTRAINT uq_role_permissions_role_code DO NOTHING"
                ),
                {"id": str(uuid.uuid4()), "rid": str(role["id"]), "code": code},
            )


def downgrade() -> None:
    op.drop_table("voice_messages")
    op.drop_index("ix_voice_calls_tenant_started", table_name="voice_calls")
    op.drop_table("voice_calls")
    op.drop_index("ix_voice_numbers_e164", table_name="voice_numbers")
    op.drop_table("voice_numbers")
    conn = op.get_bind()
    for code, _ in NEW_PERMISSIONS:
        conn.execute(
            sa.text("DELETE FROM role_permissions WHERE permission_code = :c"),
            {"c": code},
        )
        conn.execute(sa.text("DELETE FROM permissions WHERE code = :c"), {"c": code})
