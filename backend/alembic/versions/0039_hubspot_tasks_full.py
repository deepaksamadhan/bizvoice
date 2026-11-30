"""HubSpot tasks full: associations, queues, soft delete, recurrence

Revision ID: 0039_hubspot_tasks_full
Revises: 0038_hubspot_task_statuses
Create Date: 2026-11-30
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0039_hubspot_tasks_full"
down_revision: Union[str, Sequence[str], None] = "0038_hubspot_task_statuses"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "crm_task_queues",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", sa.String(64), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("access_type", sa.String(16), nullable=False, server_default="private"),
        sa.Column(
            "created_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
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
    )
    op.create_index("ix_crm_task_queues_tenant_id", "crm_task_queues", ["tenant_id"])

    op.create_table(
        "crm_task_queue_members",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "queue_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("crm_task_queues.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.UniqueConstraint("queue_id", "user_id", name="uq_crm_task_queue_members"),
    )

    op.add_column(
        "crm_tasks",
        sa.Column(
            "queue_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("crm_task_queues.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "crm_tasks",
        sa.Column("reminder_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "crm_tasks",
        sa.Column("repeat_interval", sa.Integer(), nullable=True),
    )
    op.add_column(
        "crm_tasks",
        sa.Column("repeat_unit", sa.String(16), nullable=True),
    )
    op.add_column(
        "crm_tasks",
        sa.Column(
            "repeat_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.add_column(
        "crm_tasks",
        sa.Column("soft_deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "crm_tasks",
        sa.Column("import_batch_id", sa.String(64), nullable=True),
    )

    # Drop NOT NULL on contact_id (keep FK)
    op.alter_column(
        "crm_tasks",
        "contact_id",
        existing_type=postgresql.UUID(as_uuid=True),
        nullable=True,
    )

    op.create_table(
        "crm_task_associations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "task_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("crm_tasks.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("tenant_id", sa.String(64), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("object_type", sa.String(32), nullable=False),
        sa.Column("object_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.UniqueConstraint(
            "task_id",
            "object_type",
            "object_id",
            name="uq_crm_task_associations_task_obj",
        ),
    )
    op.create_index(
        "ix_crm_task_associations_tenant_obj",
        "crm_task_associations",
        ["tenant_id", "object_type", "object_id"],
    )

    # Backfill associations from contact_id
    op.execute(
        sa.text(
            """
            INSERT INTO crm_task_associations (id, task_id, tenant_id, object_type, object_id, created_at)
            SELECT gen_random_uuid(), id, tenant_id, 'contact', contact_id, now()
            FROM crm_tasks
            WHERE contact_id IS NOT NULL
            ON CONFLICT DO NOTHING
            """
        )
    )
    op.create_index("ix_crm_tasks_soft_deleted_at", "crm_tasks", ["soft_deleted_at"])
    op.create_index("ix_crm_tasks_queue_id", "crm_tasks", ["queue_id"])


def downgrade() -> None:
    op.drop_index("ix_crm_tasks_queue_id", table_name="crm_tasks")
    op.drop_index("ix_crm_tasks_soft_deleted_at", table_name="crm_tasks")
    op.drop_table("crm_task_associations")
    op.drop_column("crm_tasks", "import_batch_id")
    op.drop_column("crm_tasks", "soft_deleted_at")
    op.drop_column("crm_tasks", "repeat_active")
    op.drop_column("crm_tasks", "repeat_unit")
    op.drop_column("crm_tasks", "repeat_interval")
    op.drop_column("crm_tasks", "reminder_at")
    op.drop_column("crm_tasks", "queue_id")
    # Re-require contact_id only if no nulls — set orphans to fail safe
    op.execute(sa.text("DELETE FROM crm_tasks WHERE contact_id IS NULL"))
    op.alter_column(
        "crm_tasks",
        "contact_id",
        existing_type=postgresql.UUID(as_uuid=True),
        nullable=False,
    )
    op.drop_table("crm_task_queue_members")
    op.drop_index("ix_crm_task_queues_tenant_id", table_name="crm_task_queues")
    op.drop_table("crm_task_queues")
