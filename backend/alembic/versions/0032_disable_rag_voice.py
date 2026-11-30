"""Disable RAG (search_knowledge) for voice agents; refresh receptionist prompt

Revision ID: 0032_disable_rag_voice
Revises: 0031_receptionist_prompt
Create Date: 2026-11-26
"""

from __future__ import annotations

import json
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from app.agents.receptionist_prompt import (
    RECEPTIONIST_GREETING,
    RECEPTIONIST_INSTRUCTIONS,
)

revision: str = "0032_disable_rag_voice"
down_revision: Union[str, Sequence[str], None] = "0031_receptionist_prompt"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()
    conn.execute(
        sa.text(
            "UPDATE agent_tool_bindings SET enabled = false "
            "WHERE tool_name = 'search_knowledge'"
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
    conn.execute(
        sa.text(
            "UPDATE tenants SET system_prompt = :prompt, greeting = :greeting "
            "WHERE system_prompt IS NOT NULL OR greeting IS NOT NULL"
        ),
        {
            "prompt": RECEPTIONIST_INSTRUCTIONS,
            "greeting": RECEPTIONIST_GREETING,
        },
    )

    # Strip search_knowledge from agents.tools_json lists.
    agents = conn.execute(
        sa.text(
            "SELECT id, tools_json FROM agents WHERE tools_json IS NOT NULL"
        )
    ).mappings().all()
    for agent in agents:
        tools = agent["tools_json"] or []
        names: list[str] = []
        if isinstance(tools, list):
            for item in tools:
                if isinstance(item, str) and item.strip():
                    if item.strip() != "search_knowledge":
                        names.append(item.strip())
                elif isinstance(item, dict) and item.get("name"):
                    name = str(item["name"])
                    if name != "search_knowledge":
                        names.append(name)
        else:
            continue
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
            "UPDATE agent_tool_bindings SET enabled = true "
            "WHERE tool_name = 'search_knowledge'"
        )
    )
