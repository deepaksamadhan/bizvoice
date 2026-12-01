"""Automation overview parity: folders, soft-delete, dismissals

Revision ID: 0047_automation_overview_parity
Revises: 0046_agent_hub_platform
Create Date: 2026-12-01
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0047_automation_overview_parity"
down_revision: Union[str, Sequence[str], None] = "0046_agent_hub_platform"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "workflow_folders",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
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
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_workflow_folders_tenant_id", "workflow_folders", ["tenant_id"])

    op.add_column(
        "workflows",
        sa.Column("folder_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "workflows",
        sa.Column("created_in", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "workflows",
        sa.Column("soft_deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_workflows_folder_id",
        "workflows",
        "workflow_folders",
        ["folder_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_workflows_tenant_soft_deleted",
        "workflows",
        ["tenant_id", "soft_deleted_at"],
    )

    op.create_table(
        "automation_dismissals",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("recommendation_id", sa.String(length=128), nullable=False),
        sa.Column(
            "dismissed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "tenant_id",
            "recommendation_id",
            name="uq_automation_dismissals_tenant_rec",
        ),
    )
    op.create_index(
        "ix_automation_dismissals_tenant_id",
        "automation_dismissals",
        ["tenant_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_automation_dismissals_tenant_id", table_name="automation_dismissals"
    )
    op.drop_table("automation_dismissals")
    op.drop_index("ix_workflows_tenant_soft_deleted", table_name="workflows")
    op.drop_constraint("fk_workflows_folder_id", "workflows", type_="foreignkey")
    op.drop_column("workflows", "soft_deleted_at")
    op.drop_column("workflows", "created_in")
    op.drop_column("workflows", "folder_id")
    op.drop_index("ix_workflow_folders_tenant_id", table_name="workflow_folders")
    op.drop_table("workflow_folders")
