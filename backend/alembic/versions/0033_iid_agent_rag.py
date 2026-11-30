"""IID agent prompt + re-enable search_knowledge for voice

Revision ID: 0033_iid_agent_rag
Revises: 0032_disable_rag_voice
Create Date: 2026-11-26
"""

from __future__ import annotations

import json
import uuid
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from app.agents.receptionist_prompt import (
    RECEPTIONIST_GREETING,
    RECEPTIONIST_INSTRUCTIONS,
)

revision: str = "0033_iid_agent_rag"
down_revision: Union[str, Sequence[str], None] = "0032_disable_rag_voice"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()

    # Brand default tenant as IID.
    conn.execute(
        sa.text(
            "UPDATE tenants SET name = 'Institute for Industrial Development (IID)', "
            " system_prompt = :prompt, greeting = :greeting "
            "WHERE id = 't_local'"
        ),
        {
            "prompt": RECEPTIONIST_INSTRUCTIONS,
            "greeting": RECEPTIONIST_GREETING,
        },
    )
    conn.execute(
        sa.text(
            "UPDATE organizations SET name = 'Institute for Industrial Development (IID)' "
            "WHERE id = 'org_local'"
        )
    )

    conn.execute(
        sa.text(
            "UPDATE agent_versions SET system_prompt = :prompt "
            "WHERE status = 'published'"
        ),
        {"prompt": RECEPTIONIST_INSTRUCTIONS},
    )
    conn.execute(
        sa.text(
            "UPDATE agents SET system_prompt = :prompt, greeting = :greeting "
            "WHERE published_version_id IS NOT NULL OR is_default = true"
        ),
        {
            "prompt": RECEPTIONIST_INSTRUCTIONS,
            "greeting": RECEPTIONIST_GREETING,
        },
    )

    # Re-enable search_knowledge bindings; add if missing on published versions.
    conn.execute(
        sa.text(
            "UPDATE agent_tool_bindings SET enabled = true "
            "WHERE tool_name = 'search_knowledge'"
        )
    )
    versions = conn.execute(
        sa.text(
            "SELECT av.id AS id, a.tenant_id AS tenant_id "
            "FROM agent_versions av "
            "JOIN agents a ON a.id = av.agent_id "
            "WHERE av.status = 'published'"
        )
    ).mappings().all()
    for ver in versions:
        exists = conn.execute(
            sa.text(
                "SELECT 1 FROM agent_tool_bindings "
                "WHERE agent_version_id = :vid AND tool_name = 'search_knowledge'"
            ),
            {"vid": str(ver["id"])},
        ).first()
        if not exists:
            conn.execute(
                sa.text(
                    "INSERT INTO agent_tool_bindings "
                    "(id, agent_version_id, tenant_id, tool_name, enabled, created_at) "
                    "VALUES (:id, :vid, :tid, 'search_knowledge', true, now())"
                ),
                {
                    "id": str(uuid.uuid4()),
                    "vid": str(ver["id"]),
                    "tid": ver["tenant_id"],
                },
            )

    agents = conn.execute(
        sa.text(
            "SELECT id, tools_json FROM agents WHERE published_version_id IS NOT NULL"
        )
    ).mappings().all()
    for agent in agents:
        tools = agent["tools_json"] or []
        names: list[str] = []
        if isinstance(tools, list):
            for item in tools:
                if isinstance(item, str) and item.strip():
                    names.append(item.strip())
                elif isinstance(item, dict) and item.get("name"):
                    names.append(str(item["name"]))
        if "search_knowledge" not in names:
            names.append("search_knowledge")
        conn.execute(
            sa.text(
                "UPDATE agents SET tools_json = CAST(:tools AS jsonb) WHERE id = :id"
            ),
            {"id": str(agent["id"]), "tools": json.dumps(names)},
        )


def downgrade() -> None:
    conn = op.get_bind()
    conn.execute(
        sa.text(
            "UPDATE agent_tool_bindings SET enabled = false "
            "WHERE tool_name = 'search_knowledge'"
        )
    )
