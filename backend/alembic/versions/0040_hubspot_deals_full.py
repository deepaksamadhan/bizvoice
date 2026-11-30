"""HubSpot deals full: stage probability, deal fields, soft delete

Revision ID: 0040_hubspot_deals_full
Revises: 0039_hubspot_tasks_full
Create Date: 2026-11-30
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0040_hubspot_deals_full"
down_revision: Union[str, Sequence[str], None] = "0039_hubspot_tasks_full"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "pipeline_stages",
        sa.Column(
            "probability",
            sa.Numeric(5, 2),
            nullable=False,
            server_default="0",
        ),
    )
    op.add_column(
        "pipeline_stages",
        sa.Column("color", sa.String(32), nullable=True),
    )

    op.add_column(
        "deals",
        sa.Column("deal_type", sa.String(64), nullable=True),
    )
    op.add_column(
        "deals",
        sa.Column("priority", sa.String(16), nullable=True),
    )
    op.add_column(
        "deals",
        sa.Column("description", sa.Text(), nullable=True),
    )
    op.add_column(
        "deals",
        sa.Column("closed_lost_reason", sa.String(255), nullable=True),
    )
    op.add_column(
        "deals",
        sa.Column("closed_won_reason", sa.String(255), nullable=True),
    )
    op.add_column(
        "deals",
        sa.Column("soft_deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_deals_soft_deleted_at", "deals", ["soft_deleted_at"])

    # Backfill probabilities for existing stages.
    op.execute(
        """
        UPDATE pipeline_stages
        SET probability = CASE
            WHEN is_closed_won THEN 100
            WHEN is_closed_lost THEN 0
            WHEN position = 0 THEN 20
            WHEN position = 1 THEN 40
            WHEN position = 2 THEN 60
            WHEN position = 3 THEN 80
            ELSE 50
        END
        """
    )
    op.execute(
        """
        UPDATE pipelines
        SET name = 'Sales Pipeline'
        WHERE is_default IS TRUE AND name IN ('Default Sales', 'Default')
        """
    )


def downgrade() -> None:
    op.drop_index("ix_deals_soft_deleted_at", table_name="deals")
    op.drop_column("deals", "soft_deleted_at")
    op.drop_column("deals", "closed_won_reason")
    op.drop_column("deals", "closed_lost_reason")
    op.drop_column("deals", "description")
    op.drop_column("deals", "priority")
    op.drop_column("deals", "deal_type")
    op.drop_column("pipeline_stages", "color")
    op.drop_column("pipeline_stages", "probability")
