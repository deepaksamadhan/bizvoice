"""Campaign Engine: recipients + campaign run fields

Revision ID: 0017_m14_campaign_engine
Revises: 0016_m13_support_handover
Create Date: 2026-11-24
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0017_m14_campaign_engine"
down_revision: Union[str, Sequence[str], None] = "0016_m13_support_handover"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "campaigns",
        sa.Column("template_name", sa.String(length=255), nullable=True),
    )
    op.add_column(
        "campaigns",
        sa.Column("language_code", sa.String(length=16), nullable=True),
    )
    op.add_column(
        "campaigns",
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "campaigns",
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "campaigns",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_campaigns_tenant_status",
        "campaigns",
        ["tenant_id", "status"],
    )

    op.create_table(
        "campaign_recipients",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("campaign_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("contact_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("phone_e164", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("provider_message_id", sa.String(length=128), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"]),
        sa.ForeignKeyConstraint(
            ["campaign_id"], ["campaigns.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["contact_id"], ["contacts.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "campaign_id",
            "phone_e164",
            name="uq_campaign_recipients_campaign_phone",
        ),
    )
    op.create_index(
        "ix_campaign_recipients_campaign_status",
        "campaign_recipients",
        ["campaign_id", "status"],
    )
    op.create_index(
        "ix_campaign_recipients_tenant_id",
        "campaign_recipients",
        ["tenant_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_campaign_recipients_tenant_id", table_name="campaign_recipients"
    )
    op.drop_index(
        "ix_campaign_recipients_campaign_status",
        table_name="campaign_recipients",
    )
    op.drop_table("campaign_recipients")
    op.drop_index("ix_campaigns_tenant_status", table_name="campaigns")
    op.drop_column("campaigns", "updated_at")
    op.drop_column("campaigns", "completed_at")
    op.drop_column("campaigns", "started_at")
    op.drop_column("campaigns", "language_code")
    op.drop_column("campaigns", "template_name")
