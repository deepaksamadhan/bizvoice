"""Seed lookup_caller tool + update agent prompts for returning callers

Revision ID: 0025_lookup_caller_tool
Revises: 0024_create_lead_tool
Create Date: 2026-11-25
"""

from __future__ import annotations

import json
import uuid
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0025_lookup_caller_tool"
down_revision: Union[str, Sequence[str], None] = "0024_create_lead_tool"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

LOOKUP_SCHEMA = {
    "type": "function",
    "name": "lookup_caller",
    "description": (
        "Look up whether this caller/callee is already registered using their mobile. "
        "Call this right after language is confirmed (or sooner) before collecting details. "
        "Returns known fields, missing fields, and prior enquiry topics."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "mobile": {
                "type": "string",
                "description": "Mobile to search (E.164). Omit to use the caller's number.",
            }
        },
        "required": [],
    },
}

PROMPT = (
    "You are Priya, a warm Indian woman phone receptionist. Speak naturally like a real human — "
    "short turns, brief pauses, wait for answers, never rush a checklist. "
    "Accent: natural Indian English; if they choose Hindi, use simple Hindi/Hinglish. "
    "Rules: (1) First turn ONLY ask Hindi or English, then wait. "
    "(2) Right after language, call lookup_caller using the call mobile "
    "(also use CALLER_CONTEXT if present). "
    "(3) If registered: say you can see they contacted us before about their prior query/service, "
    "confirm 1–2 known details, ask only missing fields one-by-one with a short pause, "
    "then ask what they need now. "
    "(4) If new: collect name, email, mobile, scheme, sector, industry, age, city, state, "
    "country, pincode — one or two questions at a time. "
    "(5) Call create_lead when you have at least name+mobile (refresh if returning). "
    "(6) Keep replies 1–2 short sentences. "
    "(7) search_knowledge for FAQs; never invent prices/IDs; transfer_to_human if needed."
)


def upgrade() -> None:
    conn = op.get_bind()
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
            "id": str(uuid.uuid4()),
            "name": "lookup_caller",
            "display_name": "Lookup caller",
            "description": LOOKUP_SCHEMA["description"],
            "handler_key": "lookup_caller",
            "schema_json": json.dumps(LOOKUP_SCHEMA),
            "risk_level": "low",
        },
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
                "WHERE agent_version_id = :vid AND tool_name = 'lookup_caller'"
            ),
            {"vid": str(ver["id"])},
        ).first()
        if not exists:
            conn.execute(
                sa.text(
                    "INSERT INTO agent_tool_bindings "
                    "(id, agent_version_id, tenant_id, tool_name, enabled, created_at) "
                    "VALUES (:id, :vid, :tid, 'lookup_caller', true, now())"
                ),
                {
                    "id": str(uuid.uuid4()),
                    "vid": str(ver["id"]),
                    "tid": ver["tenant_id"],
                },
            )
        conn.execute(
            sa.text(
                "UPDATE agent_versions SET system_prompt = :prompt WHERE id = :vid"
            ),
            {"vid": str(ver["id"]), "prompt": PROMPT},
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
        if "lookup_caller" not in names:
            # Keep lookup before create_lead when possible
            if "create_lead" in names:
                idx = names.index("create_lead")
                names.insert(idx, "lookup_caller")
            else:
                names.append("lookup_caller")
        conn.execute(
            sa.text(
                "UPDATE agents SET tools_json = CAST(:tools AS jsonb), "
                " system_prompt = :prompt WHERE id = :id"
            ),
            {
                "id": str(agent["id"]),
                "tools": json.dumps(names),
                "prompt": PROMPT,
            },
        )


def downgrade() -> None:
    conn = op.get_bind()
    conn.execute(
        sa.text(
            "DELETE FROM agent_tool_bindings WHERE tool_name = 'lookup_caller'"
        )
    )
    conn.execute(sa.text("DELETE FROM tools WHERE name = 'lookup_caller'"))
