"""HubSpot companies full: soft delete + owner + industry fields

Revision ID: 0042_hubspot_companies_full
Revises: 0041_hubspot_contacts_full
Create Date: 2026-12-01
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0042_hubspot_companies_full"
down_revision: Union[str, Sequence[str], None] = "0041_hubspot_contacts_full"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "companies",
        sa.Column("soft_deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_companies_soft_deleted_at", "companies", ["soft_deleted_at"])

    op.add_column(
        "companies",
        sa.Column(
            "owner_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index("ix_companies_owner_user_id", "companies", ["owner_user_id"])

    op.add_column(
        "companies",
        sa.Column("industry", sa.String(120), nullable=True),
    )
    op.add_column(
        "companies",
        sa.Column("city", sa.String(120), nullable=True),
    )
    op.add_column(
        "companies",
        sa.Column("country", sa.String(120), nullable=True),
    )
    op.add_column(
        "companies",
        sa.Column(
            "lifecycle_status",
            sa.String(32),
            nullable=False,
            server_default="lead",
        ),
    )


def downgrade() -> None:
    op.drop_column("companies", "lifecycle_status")
    op.drop_column("companies", "country")
    op.drop_column("companies", "city")
    op.drop_column("companies", "industry")
    op.drop_index("ix_companies_owner_user_id", table_name="companies")
    op.drop_column("companies", "owner_user_id")
    op.drop_index("ix_companies_soft_deleted_at", table_name="companies")
    op.drop_column("companies", "soft_deleted_at")
