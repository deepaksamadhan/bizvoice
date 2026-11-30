"""Native CRM foundation: companies, activities, contact identity

Revision ID: 0012_m9_crm_foundation
Revises: 0011_knowledge_sources
Create Date: 2026-11-24
"""

from __future__ import annotations

import uuid
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0012_m9_crm_foundation"
down_revision: Union[str, Sequence[str], None] = "0011_knowledge_sources"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NEW_PERMISSIONS = (
    ("companies.read", "List companies"),
    ("companies.write", "Create and update companies"),
    ("activities.read", "List CRM activities / timeline"),
    ("activities.write", "Create CRM activities"),
)


def upgrade() -> None:
    op.create_table(
        "companies",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("domain", sa.String(length=255), nullable=True),
        sa.Column("phone", sa.String(length=32), nullable=True),
        sa.Column("metadata", postgresql.JSONB(), nullable=True),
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
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_companies_tenant_id", "companies", ["tenant_id"])
    op.create_index("ix_companies_tenant_name", "companies", ["tenant_id", "name"])

    op.add_column(
        "contacts",
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "contacts",
        sa.Column(
            "lifecycle_status",
            sa.String(length=32),
            nullable=False,
            server_default="lead",
        ),
    )
    op.add_column(
        "contacts",
        sa.Column("source", sa.String(length=64), nullable=True),
    )
    op.create_foreign_key(
        "fk_contacts_company_id",
        "contacts",
        "companies",
        ["company_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "uq_contacts_tenant_phone",
        "contacts",
        ["tenant_id", "phone_e164"],
        unique=True,
        postgresql_where=sa.text("phone_e164 IS NOT NULL"),
    )

    op.add_column(
        "calendar_events",
        sa.Column("contact_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_calendar_events_contact_id",
        "calendar_events",
        "contacts",
        ["contact_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.create_table(
        "crm_activities",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("contact_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("activity_type", sa.String(length=32), nullable=False),
        sa.Column("subject", sa.String(length=255), nullable=True),
        sa.Column("body", sa.Text(), nullable=True),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("source_type", sa.String(length=64), nullable=True),
        sa.Column("source_id", sa.String(length=64), nullable=True),
        sa.Column("metadata", postgresql.JSONB(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"]),
        sa.ForeignKeyConstraint(
            ["contact_id"], ["contacts.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["company_id"], ["companies.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_crm_activities_contact_occurred",
        "crm_activities",
        ["contact_id", "occurred_at"],
    )
    op.create_index(
        "ix_crm_activities_tenant_occurred",
        "crm_activities",
        ["tenant_id", "occurred_at"],
    )

    conn = op.get_bind()
    for code, desc in NEW_PERMISSIONS:
        conn.execute(
            sa.text(
                "INSERT INTO permissions (code, description) VALUES (:c, :d) "
                "ON CONFLICT (code) DO NOTHING"
            ),
            {"c": code, "d": desc},
        )
    roles = conn.execute(
        sa.text("SELECT id, name FROM roles WHERE is_system IS TRUE")
    ).mappings()
    for role in roles:
        codes = [c for c, _ in NEW_PERMISSIONS]
        if role["name"] == "member":
            codes = ["companies.read", "activities.read"]
        for code in codes:
            conn.execute(
                sa.text(
                    "INSERT INTO role_permissions (id, role_id, permission_code) "
                    "VALUES (:id, :rid, :code) "
                    "ON CONFLICT ON CONSTRAINT uq_role_permissions_role_code DO NOTHING"
                ),
                {"id": str(uuid.uuid4()), "rid": str(role["id"]), "code": code},
            )


def downgrade() -> None:
    op.drop_index("ix_crm_activities_tenant_occurred", table_name="crm_activities")
    op.drop_index("ix_crm_activities_contact_occurred", table_name="crm_activities")
    op.drop_table("crm_activities")

    op.drop_constraint(
        "fk_calendar_events_contact_id", "calendar_events", type_="foreignkey"
    )
    op.drop_column("calendar_events", "contact_id")

    op.drop_index(
        "uq_contacts_tenant_phone",
        table_name="contacts",
        postgresql_where=sa.text("phone_e164 IS NOT NULL"),
    )
    op.drop_constraint("fk_contacts_company_id", "contacts", type_="foreignkey")
    op.drop_column("contacts", "source")
    op.drop_column("contacts", "lifecycle_status")
    op.drop_column("contacts", "company_id")

    op.drop_index("ix_companies_tenant_name", table_name="companies")
    op.drop_index("ix_companies_tenant_id", table_name="companies")
    op.drop_table("companies")

    conn = op.get_bind()
    for code, _ in NEW_PERMISSIONS:
        conn.execute(
            sa.text("DELETE FROM role_permissions WHERE permission_code = :c"),
            {"c": code},
        )
        conn.execute(
            sa.text("DELETE FROM permissions WHERE code = :c"),
            {"c": code},
        )
