"""Agent Hub platform: installs, executions, attention, inbox

Revision ID: 0046_agent_hub_platform
Revises: 0045_crm_events_email
Create Date: 2026-12-01
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0046_agent_hub_platform"
down_revision: Union[str, Sequence[str], None] = "0045_crm_events_email"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "agents",
        sa.Column("description", sa.Text(), nullable=True),
    )
    op.add_column(
        "agents",
        sa.Column("category", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "agents",
        sa.Column("objective", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "agents",
        sa.Column(
            "agent_kind",
            sa.String(length=32),
            nullable=False,
            server_default="studio",
        ),
    )
    op.add_column(
        "agents",
        sa.Column(
            "hub_status",
            sa.String(length=32),
            nullable=False,
            server_default="draft",
        ),
    )
    op.create_index("ix_agents_category", "agents", ["category"])
    op.create_index("ix_agents_objective", "agents", ["objective"])
    op.create_index("ix_agents_agent_kind", "agents", ["agent_kind"])
    op.create_index("ix_agents_hub_status", "agents", ["hub_status"])

    op.create_table(
        "agent_hub_installs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("marketplace_id", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("agent_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("config_json", postgresql.JSONB(), nullable=True),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.ForeignKeyConstraint(["agent_id"], ["agents.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "tenant_id", "marketplace_id", name="uq_agent_hub_installs_tenant_mp"
        ),
    )
    op.create_index(
        "ix_agent_hub_installs_tenant_id", "agent_hub_installs", ["tenant_id"]
    )
    op.create_index(
        "ix_agent_hub_installs_marketplace_id",
        "agent_hub_installs",
        ["marketplace_id"],
    )
    op.create_index(
        "ix_agent_hub_installs_agent_id", "agent_hub_installs", ["agent_id"]
    )

    op.create_table(
        "agent_executions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("agent_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("marketplace_id", sa.String(length=64), nullable=True),
        sa.Column("workflow_run_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("trigger_type", sa.String(length=64), nullable=False),
        sa.Column("input_json", postgresql.JSONB(), nullable=True),
        sa.Column("output_json", postgresql.JSONB(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("model_provider", sa.String(length=64), nullable=True),
        sa.Column("model_name", sa.String(length=128), nullable=True),
        sa.Column("tokens_in", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("tokens_out", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cost_usd", sa.Float(), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"]),
        sa.ForeignKeyConstraint(["agent_id"], ["agents.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_agent_executions_tenant_id", "agent_executions", ["tenant_id"])
    op.create_index("ix_agent_executions_agent_id", "agent_executions", ["agent_id"])
    op.create_index(
        "ix_agent_executions_marketplace_id", "agent_executions", ["marketplace_id"]
    )
    op.create_index("ix_agent_executions_status", "agent_executions", ["status"])
    op.create_index("ix_agent_executions_created_at", "agent_executions", ["created_at"])
    op.create_index(
        "ix_agent_executions_workflow_run_id", "agent_executions", ["workflow_run_id"]
    )

    op.create_table(
        "agent_attention_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("kind", sa.String(length=64), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("recommended_action", sa.Text(), nullable=True),
        sa.Column("href", sa.String(length=512), nullable=True),
        sa.Column("source_type", sa.String(length=64), nullable=True),
        sa.Column("source_id", sa.String(length=64), nullable=True),
        sa.Column("agent_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("execution_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("workflow_run_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("assignee_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("meta_json", postgresql.JSONB(), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.ForeignKeyConstraint(["agent_id"], ["agents.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["execution_id"], ["agent_executions.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["assignee_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_agent_attention_items_tenant_id", "agent_attention_items", ["tenant_id"]
    )
    op.create_index("ix_agent_attention_items_kind", "agent_attention_items", ["kind"])
    op.create_index(
        "ix_agent_attention_items_severity", "agent_attention_items", ["severity"]
    )
    op.create_index(
        "ix_agent_attention_items_status", "agent_attention_items", ["status"]
    )
    op.create_index(
        "ix_agent_attention_items_source_id", "agent_attention_items", ["source_id"]
    )
    op.create_index(
        "ix_agent_attention_items_agent_id", "agent_attention_items", ["agent_id"]
    )
    op.create_index(
        "ix_agent_attention_items_execution_id",
        "agent_attention_items",
        ["execution_id"],
    )
    op.create_index(
        "ix_agent_attention_items_workflow_run_id",
        "agent_attention_items",
        ["workflow_run_id"],
    )
    op.create_index(
        "ix_agent_attention_items_created_at", "agent_attention_items", ["created_at"]
    )

    op.create_table(
        "agent_inbox_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("kind", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("body", sa.Text(), nullable=True),
        sa.Column("channel", sa.String(length=32), nullable=True),
        sa.Column("agent_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("execution_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("assignee_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("payload_json", postgresql.JSONB(), nullable=True),
        sa.Column("href", sa.String(length=512), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"]),
        sa.ForeignKeyConstraint(["agent_id"], ["agents.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["execution_id"], ["agent_executions.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["assignee_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_agent_inbox_items_tenant_id", "agent_inbox_items", ["tenant_id"])
    op.create_index("ix_agent_inbox_items_kind", "agent_inbox_items", ["kind"])
    op.create_index("ix_agent_inbox_items_status", "agent_inbox_items", ["status"])
    op.create_index("ix_agent_inbox_items_agent_id", "agent_inbox_items", ["agent_id"])
    op.create_index(
        "ix_agent_inbox_items_execution_id", "agent_inbox_items", ["execution_id"]
    )
    op.create_index(
        "ix_agent_inbox_items_conversation_id",
        "agent_inbox_items",
        ["conversation_id"],
    )
    op.create_index(
        "ix_agent_inbox_items_created_at", "agent_inbox_items", ["created_at"]
    )


def downgrade() -> None:
    op.drop_table("agent_inbox_items")
    op.drop_table("agent_attention_items")
    op.drop_table("agent_executions")
    op.drop_table("agent_hub_installs")
    op.drop_index("ix_agents_hub_status", table_name="agents")
    op.drop_index("ix_agents_agent_kind", table_name="agents")
    op.drop_index("ix_agents_objective", table_name="agents")
    op.drop_index("ix_agents_category", table_name="agents")
    op.drop_column("agents", "hub_status")
    op.drop_column("agents", "agent_kind")
    op.drop_column("agents", "objective")
    op.drop_column("agents", "category")
    op.drop_column("agents", "description")
