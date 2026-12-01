"""Company prospecting agent recommended flag

Revision ID: 0044_company_recommended
Revises: 0043_company_create_fields
Create Date: 2026-12-01
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0044_company_recommended"
down_revision: Union[str, Sequence[str], None] = "0043_company_create_fields"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "companies",
        sa.Column(
            "prospecting_recommended",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.create_index(
        "ix_companies_prospecting_recommended",
        "companies",
        ["prospecting_recommended"],
    )


def downgrade() -> None:
    op.drop_index("ix_companies_prospecting_recommended", table_name="companies")
    op.drop_column("companies", "prospecting_recommended")
