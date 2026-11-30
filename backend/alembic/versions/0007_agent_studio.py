"""First-class agents: versions, channel links, tool bindings

Revision ID: 0007_agent_studio
Revises: 0006_platform_expand
Create Date: 2026-11-24
"""

from __future__ import annotations

import uuid
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007_agent_studio"
down_revision: Union[str, Sequence[str], None] = "0006_platform_expand"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "agent_versions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("agent_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("system_prompt", sa.Text(), nullable=True),
        sa.Column("greeting", sa.Text(), nullable=True),
        sa.Column("voice", sa.String(length=64), nullable=True),
        sa.Column("change_note", sa.String(length=512), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["agent_id"], ["agents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "agent_id", "version_number", name="uq_agent_versions_agent_number"
        ),
    )
    op.create_index("ix_agent_versions_agent_id", "agent_versions", ["agent_id"])
    op.create_index("ix_agent_versions_tenant_id", "agent_versions", ["tenant_id"])

    op.create_table(
        "agent_channel_links",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("agent_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("channel", sa.String(length=32), nullable=False),
        sa.Column("is_primary", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["agent_id"], ["agents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "agent_id", "channel", name="uq_agent_channel_links_agent_channel"
        ),
    )
    op.create_index(
        "ix_agent_channel_links_tenant_channel",
        "agent_channel_links",
        ["tenant_id", "channel"],
    )

    op.create_table(
        "agent_tool_bindings",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("agent_version_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("tool_name", sa.String(length=128), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["agent_version_id"], ["agent_versions.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "agent_version_id",
            "tool_name",
            name="uq_agent_tool_bindings_version_tool",
        ),
    )
    op.create_index(
        "ix_agent_tool_bindings_version_id",
        "agent_tool_bindings",
        ["agent_version_id"],
    )

    op.add_column(
        "agents",
        sa.Column("published_version_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_agents_published_version_id",
        "agents",
        "agent_versions",
        ["published_version_id"],
        ["id"],
        ondelete="SET NULL",
    )

    # Backfill: one published version + channel link + tool bindings per existing agent
    conn = op.get_bind()
    agents = conn.execute(
        sa.text(
            "SELECT id, tenant_id, channel, system_prompt, greeting, voice, tools_json "
            "FROM agents"
        )
    ).mappings()
    for agent in agents:
        vid = uuid.uuid4()
        aid = agent["id"] if isinstance(agent["id"], uuid.UUID) else uuid.UUID(str(agent["id"]))
        conn.execute(
            sa.text(
                "INSERT INTO agent_versions "
                "(id, agent_id, tenant_id, version_number, status, system_prompt, "
                " greeting, voice, change_note, published_at) "
                "VALUES (:id, :aid, :tid, 1, 'published', :sp, :gr, :vo, "
                " 'M3 backfill', now())"
            ),
            {
                "id": vid,
                "aid": aid,
                "tid": agent["tenant_id"],
                "sp": agent["system_prompt"],
                "gr": agent["greeting"],
                "vo": agent["voice"],
            },
        )
        conn.execute(
            sa.text(
                "UPDATE agents SET published_version_id = :vid WHERE id = :aid"
            ),
            {"vid": vid, "aid": aid},
        )
        channel = (agent["channel"] or "voice").strip() or "voice"
        conn.execute(
            sa.text(
                "INSERT INTO agent_channel_links "
                "(id, agent_id, tenant_id, channel, is_primary) "
                "VALUES (:id, :aid, :tid, :ch, true)"
            ),
            {
                "id": uuid.uuid4(),
                "aid": aid,
                "tid": agent["tenant_id"],
                "ch": channel,
            },
        )
        tools = agent["tools_json"]
        names: list[str] = []
        if isinstance(tools, list):
            for t in tools:
                if isinstance(t, str):
                    names.append(t)
                elif isinstance(t, dict) and t.get("name"):
                    names.append(str(t["name"]))
        if not names:
            names = ["search_knowledge", "transfer_to_human"]
        for name in names:
            conn.execute(
                sa.text(
                    "INSERT INTO agent_tool_bindings "
                    "(id, agent_version_id, tenant_id, tool_name, enabled) "
                    "VALUES (:id, :vid, :tid, :name, true)"
                ),
                {
                    "id": uuid.uuid4(),
                    "vid": vid,
                    "tid": agent["tenant_id"],
                    "name": name,
                },
            )


def downgrade() -> None:
    op.drop_constraint("fk_agents_published_version_id", "agents", type_="foreignkey")
    op.drop_column("agents", "published_version_id")
    op.drop_table("agent_tool_bindings")
    op.drop_table("agent_channel_links")
    op.drop_table("agent_versions")
