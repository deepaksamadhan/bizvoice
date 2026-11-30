"""Seed create_lead tool + bind to published voice agents

Revision ID: 0024_create_lead_tool
Revises: 0023_m20_developer_webhooks
Create Date: 2026-11-25
"""

from __future__ import annotations

import json
import uuid
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0024_create_lead_tool"
down_revision: Union[str, Sequence[str], None] = "0023_m20_developer_webhooks"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

CREATE_LEAD_SCHEMA = {
    "type": "function",
    "name": "create_lead",
    "description": (
        "Save a sales lead after the caller confirms language. Collect and submit "
        "their name, email, mobile, scheme interest, sector, industry, age, city, "
        "state, country, and pincode. Call once you have at least name and mobile."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "full_name": {
                "type": "string",
                "description": "Customer's full name",
            },
            "mobile": {
                "type": "string",
                "description": "Customer mobile in E.164 if possible (e.g. +9198…)",
            },
            "email": {
                "type": "string",
                "description": "Customer email address",
            },
            "scheme_details": {
                "type": "string",
                "description": "Scheme / product / plan they are interested in",
            },
            "sector": {"type": "string", "description": "Business sector"},
            "industry": {"type": "string", "description": "Industry"},
            "age": {"type": "string", "description": "Age or age range"},
            "city": {"type": "string", "description": "City"},
            "state": {"type": "string", "description": "State / province"},
            "country": {"type": "string", "description": "Country"},
            "pincode": {"type": "string", "description": "Postal / PIN code"},
            "notes": {
                "type": "string",
                "description": "Any extra notes from the conversation",
            },
        },
        "required": ["full_name", "mobile"],
    },
}

LEAD_CAPTURE_PROMPT = (
    "You are Priya, a friendly Indian woman phone receptionist. "
    "Speak with a natural Indian English accent. When the caller chooses Hindi, "
    "reply in simple Hindi (Hinglish OK). "
    "Rules: (1) First turn only ask language — Hindi or English — then wait. "
    "(2) Right after language is confirmed, collect lead details one or two at a time: "
    "full name, email, mobile number used for this call, scheme details, sector, "
    "industry, age, city, state, country, and pincode. "
    "(3) When you have at least name and mobile, call create_lead with everything collected. "
    "(4) Keep every answer very short (1–2 sentences). "
    "(5) Use search_knowledge for FAQs. Never invent prices, IDs, or legal promises. "
    "(6) If they ask for a person or you cannot help, call transfer_to_human."
)


def upgrade() -> None:
    conn = op.get_bind()
    tool_id = str(uuid.uuid4())
    conn.execute(
        sa.text(
            "INSERT INTO tools "
            "(id, name, display_name, description, handler_key, schema_json, "
            " risk_level, is_system, is_active) "
            "VALUES (:id, :name, :display_name, :description, :handler_key, "
            " CAST(:schema_json AS jsonb), :risk_level, true, true) "
            "ON CONFLICT (name) DO UPDATE SET "
            " display_name = EXCLUDED.display_name, "
            " description = EXCLUDED.description, "
            " handler_key = EXCLUDED.handler_key, "
            " schema_json = EXCLUDED.schema_json, "
            " risk_level = EXCLUDED.risk_level, "
            " is_active = true, "
            " updated_at = now()"
        ),
        {
            "id": tool_id,
            "name": "create_lead",
            "display_name": "Create lead",
            "description": CREATE_LEAD_SCHEMA["description"],
            "handler_key": "create_lead",
            "schema_json": json.dumps(CREATE_LEAD_SCHEMA),
            "risk_level": "medium",
        },
    )

    # Bind create_lead onto every published agent version that lacks it.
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
                "WHERE agent_version_id = :vid AND tool_name = 'create_lead'"
            ),
            {"vid": str(ver["id"])},
        ).first()
        if not exists:
            conn.execute(
                sa.text(
                    "INSERT INTO agent_tool_bindings "
                    "(id, agent_version_id, tenant_id, tool_name, enabled, created_at) "
                    "VALUES (:id, :vid, :tid, 'create_lead', true, now())"
                ),
                {
                    "id": str(uuid.uuid4()),
                    "vid": str(ver["id"]),
                    "tid": ver["tenant_id"],
                },
            )
        conn.execute(
            sa.text(
                "UPDATE agent_versions SET system_prompt = :prompt, "
                " greeting = COALESCE(greeting, :greeting) "
                "WHERE id = :vid"
            ),
            {
                "vid": str(ver["id"]),
                "prompt": LEAD_CAPTURE_PROMPT,
                "greeting": (
                    "Namaste! Prefer Hindi or English? / नमस्ते! हिंदी या English?"
                ),
            },
        )

    # Keep agent.tools_json in sync for published voice agents.
    agents = conn.execute(
        sa.text(
            "SELECT id, tools_json FROM agents "
            "WHERE published_version_id IS NOT NULL"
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
        if "create_lead" not in names:
            names.append("create_lead")
        conn.execute(
            sa.text(
                "UPDATE agents SET tools_json = CAST(:tools AS jsonb), "
                " system_prompt = :prompt "
                "WHERE id = :id"
            ),
            {
                "id": str(agent["id"]),
                "tools": json.dumps(names),
                "prompt": LEAD_CAPTURE_PROMPT,
            },
        )


def downgrade() -> None:
    conn = op.get_bind()
    conn.execute(
        sa.text(
            "DELETE FROM agent_tool_bindings WHERE tool_name = 'create_lead'"
        )
    )
    conn.execute(sa.text("DELETE FROM tools WHERE name = 'create_lead'"))
