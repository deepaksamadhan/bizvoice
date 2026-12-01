"""Marketing Studio parity: campaign fields, folders, assets, insights, approvals, events

Revision ID: 0048_marketing_studio_parity
Revises: 0047_automation_overview_parity
Create Date: 2026-12-01
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0048_marketing_studio_parity"
down_revision: Union[str, Sequence[str], None] = "0047_automation_overview_parity"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "campaign_folders",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("parent_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["parent_id"], ["campaign_folders.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_campaign_folders_tenant_id", "campaign_folders", ["tenant_id"])

    op.add_column("campaigns", sa.Column("goal", sa.Text(), nullable=True))
    op.add_column(
        "campaigns",
        sa.Column("audience_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "campaigns",
        sa.Column("messaging_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column("campaigns", sa.Column("budget", sa.Numeric(14, 2), nullable=True))
    op.add_column("campaigns", sa.Column("spend", sa.Numeric(14, 2), nullable=True))
    op.add_column("campaigns", sa.Column("start_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("campaigns", sa.Column("end_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("campaigns", sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("campaigns", sa.Column("folder_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column(
        "campaigns",
        sa.Column("canvas_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "campaigns",
        sa.Column("brief_files", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column("campaigns", sa.Column("notes", sa.Text(), nullable=True))
    op.add_column("campaigns", sa.Column("color", sa.String(length=32), nullable=True))
    op.add_column("campaigns", sa.Column("create_path", sa.String(length=64), nullable=True))
    op.create_foreign_key(
        "fk_campaigns_owner_id_users",
        "campaigns",
        "users",
        ["owner_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_campaigns_folder_id_campaign_folders",
        "campaigns",
        "campaign_folders",
        ["folder_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_campaigns_folder_id", "campaigns", ["folder_id"])

    op.create_table(
        "campaign_assets",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("campaign_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("asset_type", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("publish_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("external_ref", sa.String(length=255), nullable=True),
        sa.Column(
            "content_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True
        ),
        sa.Column("board_stage", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["campaign_id"], ["campaigns.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_campaign_assets_tenant_id", "campaign_assets", ["tenant_id"])
    op.create_index("ix_campaign_assets_campaign_id", "campaign_assets", ["campaign_id"])
    op.create_index("ix_campaign_assets_asset_type", "campaign_assets", ["asset_type"])

    op.create_table(
        "campaign_insights",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("campaign_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("severity", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("body", sa.Text(), nullable=True),
        sa.Column("recommendation", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("meta_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["campaign_id"], ["campaigns.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_campaign_insights_tenant_id", "campaign_insights", ["tenant_id"])
    op.create_index(
        "ix_campaign_insights_campaign_id", "campaign_insights", ["campaign_id"]
    )

    op.create_table(
        "campaign_approvals",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("campaign_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("asset_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("requested_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("assigned_to", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["asset_id"], ["campaign_assets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["assigned_to"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["campaign_id"], ["campaigns.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["requested_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_campaign_approvals_tenant_id", "campaign_approvals", ["tenant_id"]
    )
    op.create_index(
        "ix_campaign_approvals_campaign_id", "campaign_approvals", ["campaign_id"]
    )
    op.create_index(
        "ix_campaign_approvals_asset_id", "campaign_approvals", ["asset_id"]
    )

    op.create_table(
        "campaign_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("campaign_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("asset_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("contact_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("deal_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("meta_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["asset_id"], ["campaign_assets.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["campaign_id"], ["campaigns.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["contact_id"], ["contacts.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["deal_id"], ["deals.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_campaign_events_tenant_id", "campaign_events", ["tenant_id"])
    op.create_index("ix_campaign_events_campaign_id", "campaign_events", ["campaign_id"])
    op.create_index("ix_campaign_events_asset_id", "campaign_events", ["asset_id"])
    op.create_index("ix_campaign_events_event_type", "campaign_events", ["event_type"])


def downgrade() -> None:
    op.drop_table("campaign_events")
    op.drop_table("campaign_approvals")
    op.drop_table("campaign_insights")
    op.drop_table("campaign_assets")
    op.drop_index("ix_campaigns_folder_id", table_name="campaigns")
    op.drop_constraint("fk_campaigns_folder_id_campaign_folders", "campaigns", type_="foreignkey")
    op.drop_constraint("fk_campaigns_owner_id_users", "campaigns", type_="foreignkey")
    for col in (
        "create_path",
        "color",
        "notes",
        "brief_files",
        "canvas_json",
        "folder_id",
        "owner_id",
        "end_at",
        "start_at",
        "spend",
        "budget",
        "messaging_json",
        "audience_json",
        "goal",
    ):
        op.drop_column("campaigns", col)
    op.drop_table("campaign_folders")
