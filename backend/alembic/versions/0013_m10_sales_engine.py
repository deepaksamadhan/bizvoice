"""CRM Sales Engine: pipelines, stages, leads, deals

Revision ID: 0013_m10_sales_engine
Revises: 0012_m9_crm_foundation
Create Date: 2026-11-24
"""

from __future__ import annotations

import uuid
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0013_m10_sales_engine"
down_revision: Union[str, Sequence[str], None] = "0012_m9_crm_foundation"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NEW_PERMISSIONS = (
    ("pipelines.read", "List sales pipelines and stages"),
    ("pipelines.write", "Manage sales pipelines and stages"),
    ("leads.read", "List leads"),
    ("leads.write", "Create and update leads"),
    ("deals.read", "List deals"),
    ("deals.write", "Create and update deals"),
)

DEFAULT_STAGES = (
    ("New", 0, False, False),
    ("Qualified", 1, False, False),
    ("Proposal", 2, False, False),
    ("Won", 3, True, False),
    ("Lost", 4, False, True),
)


def upgrade() -> None:
    op.create_table(
        "pipelines",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.text("false")),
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
    op.create_index("ix_pipelines_tenant_id", "pipelines", ["tenant_id"])

    op.create_table(
        "pipeline_stages",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("pipeline_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column(
            "is_closed_won", sa.Boolean(), nullable=False, server_default=sa.text("false")
        ),
        sa.Column(
            "is_closed_lost", sa.Boolean(), nullable=False, server_default=sa.text("false")
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"]),
        sa.ForeignKeyConstraint(
            ["pipeline_id"], ["pipelines.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_pipeline_stages_pipeline_position",
        "pipeline_stages",
        ["pipeline_id", "position"],
    )

    op.create_table(
        "leads",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("contact_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("source", sa.String(length=64), nullable=True),
        sa.Column("owner_user_id", postgresql.UUID(as_uuid=True), nullable=True),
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
        sa.ForeignKeyConstraint(
            ["contact_id"], ["contacts.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["company_id"], ["companies.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["owner_user_id"], ["users.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_leads_tenant_status", "leads", ["tenant_id", "status"])

    op.create_table(
        "deals",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("pipeline_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("stage_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("contact_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("lead_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("amount", sa.Numeric(14, 2), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=False, server_default="USD"),
        sa.Column("expected_close_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("owner_user_id", postgresql.UUID(as_uuid=True), nullable=True),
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
        sa.ForeignKeyConstraint(
            ["pipeline_id"], ["pipelines.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["stage_id"], ["pipeline_stages.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["contact_id"], ["contacts.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["company_id"], ["companies.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["lead_id"], ["leads.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["owner_user_id"], ["users.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_deals_tenant_pipeline_stage",
        "deals",
        ["tenant_id", "pipeline_id", "stage_id"],
    )
    op.create_index("ix_deals_tenant_status", "deals", ["tenant_id", "status"])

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
            codes = ["pipelines.read", "leads.read", "deals.read"]
        for code in codes:
            conn.execute(
                sa.text(
                    "INSERT INTO role_permissions (id, role_id, permission_code) "
                    "VALUES (:id, :rid, :code) "
                    "ON CONFLICT ON CONSTRAINT uq_role_permissions_role_code DO NOTHING"
                ),
                {"id": str(uuid.uuid4()), "rid": str(role["id"]), "code": code},
            )

    # Default pipeline + stages for each existing tenant
    tenants = conn.execute(sa.text("SELECT id FROM tenants")).scalars().all()
    for tenant_id in tenants:
        pipeline_id = str(uuid.uuid4())
        conn.execute(
            sa.text(
                "INSERT INTO pipelines (id, tenant_id, name, is_default) "
                "VALUES (:id, :tid, :name, true)"
            ),
            {"id": pipeline_id, "tid": tenant_id, "name": "Default Sales"},
        )
        for name, position, won, lost in DEFAULT_STAGES:
            conn.execute(
                sa.text(
                    "INSERT INTO pipeline_stages "
                    "(id, tenant_id, pipeline_id, name, position, "
                    " is_closed_won, is_closed_lost) "
                    "VALUES (:id, :tid, :pid, :name, :pos, :won, :lost)"
                ),
                {
                    "id": str(uuid.uuid4()),
                    "tid": tenant_id,
                    "pid": pipeline_id,
                    "name": name,
                    "pos": position,
                    "won": won,
                    "lost": lost,
                },
            )


def downgrade() -> None:
    op.drop_index("ix_deals_tenant_status", table_name="deals")
    op.drop_index("ix_deals_tenant_pipeline_stage", table_name="deals")
    op.drop_table("deals")
    op.drop_index("ix_leads_tenant_status", table_name="leads")
    op.drop_table("leads")
    op.drop_index(
        "ix_pipeline_stages_pipeline_position", table_name="pipeline_stages"
    )
    op.drop_table("pipeline_stages")
    op.drop_index("ix_pipelines_tenant_id", table_name="pipelines")
    op.drop_table("pipelines")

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
