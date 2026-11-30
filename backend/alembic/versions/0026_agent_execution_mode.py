"""Agent Foundation: execution_mode + config_json on agent_versions

Revision ID: 0026_agent_execution_mode
Revises: 0025_lookup_caller_tool
Create Date: 2026-11-25

Supports ai | flow | hybrid configuration without implementing the flow engine.
Existing rows default to execution_mode='ai'.
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0026_agent_execution_mode"
down_revision: Union[str, Sequence[str], None] = "0025_lookup_caller_tool"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "agent_versions",
        sa.Column(
            "execution_mode",
            sa.String(length=32),
            nullable=False,
            server_default="ai",
        ),
    )
    op.add_column(
        "agent_versions",
        sa.Column(
            "config_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
    )
    op.add_column(
        "agents",
        sa.Column(
            "execution_mode",
            sa.String(length=32),
            nullable=False,
            server_default="ai",
        ),
    )


def downgrade() -> None:
    op.drop_column("agents", "execution_mode")
    op.drop_column("agent_versions", "config_json")
    op.drop_column("agent_versions", "execution_mode")
