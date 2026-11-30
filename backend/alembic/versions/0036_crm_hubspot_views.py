"""CRM views, form defs, enrichment settings

Revision ID: 0036_crm_hubspot_views
Revises: 0035_requirement_discovery
Create Date: 2026-11-27
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0036_crm_hubspot_views"
down_revision: Union[str, Sequence[str], None] = "0035_requirement_discovery"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "crm_views",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", sa.String(64), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("object_type", sa.String(32), nullable=False),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("view_type", sa.String(16), nullable=False, server_default="table"),
        sa.Column("filters_json", postgresql.JSONB(), nullable=True),
        sa.Column("sort_json", postgresql.JSONB(), nullable=True),
        sa.Column("columns_json", postgresql.JSONB(), nullable=True),
        sa.Column("owner_user_id", sa.String(64), nullable=True),
        sa.Column("sharing", sa.String(32), nullable=False, server_default="private"),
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
    op.create_index("ix_crm_views_tenant_id", "crm_views", ["tenant_id"])

    op.create_table(
        "crm_form_defs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", sa.String(64), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("object_type", sa.String(32), nullable=False, server_default="contact"),
        sa.Column("fields_json", postgresql.JSONB(), nullable=True),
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
        sa.UniqueConstraint("tenant_id", "object_type", name="uq_crm_form_defs_tenant_object"),
    )
    op.create_index("ix_crm_form_defs_tenant_id", "crm_form_defs", ["tenant_id"])

    op.create_table(
        "tenant_crm_settings",
        sa.Column("tenant_id", sa.String(64), sa.ForeignKey("tenants.id"), primary_key=True),
        sa.Column(
            "contact_enrichment_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("settings_json", postgresql.JSONB(), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_table("tenant_crm_settings")
    op.drop_index("ix_crm_form_defs_tenant_id", table_name="crm_form_defs")
    op.drop_table("crm_form_defs")
    op.drop_index("ix_crm_views_tenant_id", table_name="crm_views")
    op.drop_table("crm_views")
