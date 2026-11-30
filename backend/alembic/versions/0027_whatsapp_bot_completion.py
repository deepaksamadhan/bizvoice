"""WhatsApp bot completion: auto-reply, per-number agent, locale

Revision ID: 0027_whatsapp_bot_completion
Revises: 0026_agent_execution_mode
Create Date: 2026-11-25
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0027_whatsapp_bot_completion"
down_revision: Union[str, Sequence[str], None] = "0026_agent_execution_mode"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "tenants",
        sa.Column("whatsapp_auto_reply", sa.Boolean(), nullable=True),
    )
    op.add_column(
        "whatsapp_accounts",
        sa.Column(
            "agent_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("agents.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index(
        "ix_whatsapp_accounts_agent_id",
        "whatsapp_accounts",
        ["agent_id"],
    )
    op.add_column(
        "agent_versions",
        sa.Column("locale", sa.String(length=16), nullable=True),
    )
    op.add_column(
        "agents",
        sa.Column("locale", sa.String(length=16), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("agents", "locale")
    op.drop_column("agent_versions", "locale")
    op.drop_index("ix_whatsapp_accounts_agent_id", table_name="whatsapp_accounts")
    op.drop_column("whatsapp_accounts", "agent_id")
    op.drop_column("tenants", "whatsapp_auto_reply")
