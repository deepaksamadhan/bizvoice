"""HubSpot task statuses: widen column, backfill open→not_started

Revision ID: 0038_hubspot_task_statuses
Revises: 0037_contact_record_hubspot
Create Date: 2026-11-30
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0038_hubspot_task_statuses"
down_revision: Union[str, Sequence[str], None] = "0037_contact_record_hubspot"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column(
        "crm_tasks",
        "status",
        existing_type=sa.String(length=16),
        type_=sa.String(length=32),
        existing_nullable=False,
        server_default="not_started",
    )
    op.execute(
        sa.text(
            "UPDATE crm_tasks SET status = 'not_started' WHERE status = 'open'"
        )
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            "UPDATE crm_tasks SET status = 'open' "
            "WHERE status IN ('not_started', 'in_progress', 'waiting', 'deferred')"
        )
    )
    op.alter_column(
        "crm_tasks",
        "status",
        existing_type=sa.String(length=32),
        type_=sa.String(length=16),
        existing_nullable=False,
        server_default="open",
    )
