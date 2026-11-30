"""Unified Inbox: human assignee + inbox list indexes

Revision ID: 0014_m11_unified_inbox
Revises: 0013_m10_sales_engine
Create Date: 2026-11-24
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0014_m11_unified_inbox"
down_revision: Union[str, Sequence[str], None] = "0013_m10_sales_engine"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "conversations",
        sa.Column("assigned_user_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_conversations_assigned_user_id",
        "conversations",
        "users",
        ["assigned_user_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_conversations_tenant_status_activity",
        "conversations",
        ["tenant_id", "status", "last_activity_at"],
    )
    op.create_index(
        "ix_conversations_tenant_assigned_user",
        "conversations",
        ["tenant_id", "assigned_user_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_conversations_tenant_assigned_user", table_name="conversations"
    )
    op.drop_index(
        "ix_conversations_tenant_status_activity", table_name="conversations"
    )
    op.drop_constraint(
        "fk_conversations_assigned_user_id", "conversations", type_="foreignkey"
    )
    op.drop_column("conversations", "assigned_user_id")
