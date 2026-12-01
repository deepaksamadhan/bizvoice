"""Company create form fields: type, state, postal, employees

Revision ID: 0043_company_create_fields
Revises: 0042_hubspot_companies_full
Create Date: 2026-12-01
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0043_company_create_fields"
down_revision: Union[str, Sequence[str], None] = "0042_hubspot_companies_full"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "companies",
        sa.Column("company_type", sa.String(64), nullable=True),
    )
    op.add_column(
        "companies",
        sa.Column("state", sa.String(120), nullable=True),
    )
    op.add_column(
        "companies",
        sa.Column("postal_code", sa.String(32), nullable=True),
    )
    op.add_column(
        "companies",
        sa.Column("number_of_employees", sa.String(64), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("companies", "number_of_employees")
    op.drop_column("companies", "postal_code")
    op.drop_column("companies", "state")
    op.drop_column("companies", "company_type")
