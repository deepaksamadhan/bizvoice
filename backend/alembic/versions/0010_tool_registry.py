"""Tool Registry: tools catalog + invocation audit logs

Revision ID: 0010_tool_registry
Revises: 0009_integration_engine
Create Date: 2026-11-24
"""

from __future__ import annotations

import json
import uuid
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0010_tool_registry"
down_revision: Union[str, Sequence[str], None] = "0009_integration_engine"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NEW_PERMISSIONS = (
    ("tools.read", "List registered tools and invocation logs"),
    ("tools.write", "Enable/disable registered tools"),
)

# Seed mirrors app.tools.catalog (keep in sync)
SEED_TOOLS = (
    {
        "name": "search_knowledge",
        "display_name": "Search knowledge",
        "description": (
            "Search the company FAQ and knowledge base for policies, processes, "
            "and common answers. Use for how/what/when questions about the business."
        ),
        "handler_key": "search_knowledge",
        "risk_level": "low",
        "schema_json": {
            "type": "function",
            "name": "search_knowledge",
            "description": (
                "Search the company FAQ and knowledge base for policies, processes, "
                "and common answers. Use for how/what/when questions about the business."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Natural language question or keywords",
                    }
                },
                "required": ["query"],
            },
        },
    },
    {
        "name": "transfer_to_human",
        "display_name": "Transfer to human",
        "description": (
            "Transfer the live call to a human agent when the caller asks for a person, "
            "or when you cannot answer confidently."
        ),
        "handler_key": "transfer_to_human",
        "risk_level": "high",
        "schema_json": {
            "type": "function",
            "name": "transfer_to_human",
            "description": (
                "Transfer the live call to a human agent when the caller asks for a person, "
                "or when you cannot answer confidently."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "reason": {
                        "type": "string",
                        "description": "Short reason for the transfer",
                    }
                },
                "required": ["reason"],
            },
        },
    },
)


def upgrade() -> None:
    op.create_table(
        "tools",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("display_name", sa.String(length=128), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("handler_key", sa.String(length=128), nullable=False),
        sa.Column("schema_json", postgresql.JSONB(), nullable=False),
        sa.Column("risk_level", sa.String(length=32), nullable=False),
        sa.Column("is_system", sa.Boolean(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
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
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name", name="uq_tools_name"),
    )

    op.create_table(
        "tool_invocations",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("tool_name", sa.String(length=128), nullable=False),
        sa.Column("handler_key", sa.String(length=128), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("agent_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("voice_call_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("arguments_summary", sa.Text(), nullable=True),
        sa.Column("result_summary", sa.Text(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"]),
        sa.ForeignKeyConstraint(["agent_id"], ["agents.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["conversation_id"], ["conversations.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["voice_call_id"], ["voice_calls.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_tool_invocations_tenant_created",
        "tool_invocations",
        ["tenant_id", "created_at"],
    )
    op.create_index(
        "ix_tool_invocations_tool_name",
        "tool_invocations",
        ["tool_name"],
    )

    conn = op.get_bind()
    for tool in SEED_TOOLS:
        conn.execute(
            sa.text(
                "INSERT INTO tools "
                "(id, name, display_name, description, handler_key, schema_json, "
                " risk_level, is_system, is_active) "
                "VALUES (:id, :name, :display_name, :description, :handler_key, "
                " CAST(:schema_json AS jsonb), :risk_level, true, true) "
                "ON CONFLICT (name) DO NOTHING"
            ),
            {
                "id": str(uuid.uuid4()),
                "name": tool["name"],
                "display_name": tool["display_name"],
                "description": tool["description"],
                "handler_key": tool["handler_key"],
                "schema_json": json.dumps(tool["schema_json"]),
                "risk_level": tool["risk_level"],
            },
        )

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
            codes = ["tools.read"]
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
    op.drop_table("tool_invocations")
    op.drop_table("tools")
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
