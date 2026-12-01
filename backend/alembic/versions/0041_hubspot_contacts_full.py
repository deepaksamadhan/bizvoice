"""HubSpot contacts full: soft delete + job_title

Revision ID: 0041_hubspot_contacts_full
Revises: 0040_hubspot_deals_full
Create Date: 2026-11-30
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0041_hubspot_contacts_full"
down_revision: Union[str, Sequence[str], None] = "0040_hubspot_deals_full"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "contacts",
        sa.Column("soft_deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_contacts_soft_deleted_at", "contacts", ["soft_deleted_at"])
    op.add_column(
        "contacts",
        sa.Column("job_title", sa.String(120), nullable=True),
    )
    op.create_index("ix_contacts_owner_user_id", "contacts", ["owner_user_id"])


def downgrade() -> None:
    op.drop_index("ix_contacts_owner_user_id", table_name="contacts")
    op.drop_column("contacts", "job_title")
    op.drop_index("ix_contacts_soft_deleted_at", table_name="contacts")
    op.drop_column("contacts", "soft_deleted_at")
