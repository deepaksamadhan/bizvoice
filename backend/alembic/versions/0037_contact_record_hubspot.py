"""HubSpot-style contact record: owner, tasks, multi-company, attachments, insights

Revision ID: 0037_contact_record_hubspot
Revises: 0036_crm_hubspot_views
Create Date: 2026-11-27
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0037_contact_record_hubspot"
down_revision: Union[str, Sequence[str], None] = "0036_crm_hubspot_views"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _timestamps() -> list[sa.Column]:
    return [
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
    ]


def upgrade() -> None:
    op.add_column(
        "contacts",
        sa.Column(
            "owner_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column("contacts", sa.Column("city", sa.String(120), nullable=True))
    op.add_column("contacts", sa.Column("lead_status", sa.String(64), nullable=True))

    op.create_table(
        "crm_tasks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", sa.String(64), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column(
            "contact_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("contacts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("body", sa.Text(), nullable=True),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(16), nullable=False, server_default="open"),
        sa.Column("priority", sa.String(16), nullable=False, server_default="medium"),
        sa.Column("task_type", sa.String(16), nullable=False, server_default="todo"),
        sa.Column(
            "assignee_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        *_timestamps(),
    )
    op.create_index("ix_crm_tasks_tenant_contact", "crm_tasks", ["tenant_id", "contact_id"])
    op.create_index(
        "ix_crm_tasks_tenant_status_due", "crm_tasks", ["tenant_id", "status", "due_at"]
    )

    op.create_table(
        "contact_companies",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", sa.String(64), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column(
            "contact_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("contacts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "company_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("companies.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("label", sa.String(64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.UniqueConstraint("contact_id", "company_id", name="uq_contact_companies_pair"),
    )
    op.create_index(
        "ix_contact_companies_tenant_contact", "contact_companies", ["tenant_id", "contact_id"]
    )
    op.execute(
        """
        INSERT INTO contact_companies (id, tenant_id, contact_id, company_id, is_primary, created_at)
        SELECT gen_random_uuid(), c.tenant_id, c.id, c.company_id, true, now()
        FROM contacts c
        WHERE c.company_id IS NOT NULL
        ON CONFLICT DO NOTHING
        """
    )

    op.create_table(
        "crm_attachments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", sa.String(64), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column(
            "contact_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("contacts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "activity_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("crm_activities.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("content_type", sa.String(128), nullable=True),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("storage_key", sa.String(512), nullable=False),
        sa.Column(
            "uploaded_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_crm_attachments_tenant_contact", "crm_attachments", ["tenant_id", "contact_id"]
    )

    op.create_table(
        "crm_contact_insights",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", sa.String(64), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column(
            "contact_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("contacts.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("payload", postgresql.JSONB(), nullable=True),
        sa.Column("source_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("model", sa.String(64), nullable=True),
        sa.Column(
            "generated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.create_index("ix_crm_contact_insights_tenant", "crm_contact_insights", ["tenant_id"])


def downgrade() -> None:
    op.drop_index("ix_crm_contact_insights_tenant", table_name="crm_contact_insights")
    op.drop_table("crm_contact_insights")
    op.drop_index("ix_crm_attachments_tenant_contact", table_name="crm_attachments")
    op.drop_table("crm_attachments")
    op.drop_index("ix_contact_companies_tenant_contact", table_name="contact_companies")
    op.drop_table("contact_companies")
    op.drop_index("ix_crm_tasks_tenant_status_due", table_name="crm_tasks")
    op.drop_index("ix_crm_tasks_tenant_contact", table_name="crm_tasks")
    op.drop_table("crm_tasks")
    op.drop_column("contacts", "lead_status")
    op.drop_column("contacts", "city")
    op.drop_column("contacts", "owner_user_id")
