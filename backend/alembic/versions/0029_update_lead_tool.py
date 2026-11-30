"""Seed update_lead tool + bind to published voice agents

Revision ID: 0029_update_lead_tool
Revises: 0028_tenant_voice_engine
Create Date: 2026-11-26
"""

from __future__ import annotations

import json
import uuid
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0029_update_lead_tool"
down_revision: Union[str, Sequence[str], None] = "0028_tenant_voice_engine"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

UPDATE_SCHEMA = {
    "type": "function",
    "name": "update_lead",
    "description": (
        "Update an existing lead/contact when the caller corrects or adds details "
        "(name, mobile, email, scheme, address, notes, etc.). "
        "Use after create_lead or when lookup_caller found a registered caller. "
        "Pass only fields that changed; omit unchanged ones."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "lead_id": {
                "type": "string",
                "description": "Existing lead UUID if known (from create_lead / lookup)",
            },
            "full_name": {
                "type": "string",
                "description": "Corrected full name",
            },
            "mobile": {
                "type": "string",
                "description": "Corrected mobile (E.164 preferred)",
            },
            "email": {
                "type": "string",
                "description": "Corrected email",
            },
            "scheme_details": {
                "type": "string",
                "description": "Scheme / product / plan",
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
                "description": "Extra notes or corrections from this turn",
            },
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
    "(6) If the caller corrects or adds details later, call update_lead with only changed fields. "
    "(7) Keep replies 1–2 short sentences. "
    "(8) search_knowledge for FAQs; never invent prices/IDs; transfer_to_human if needed."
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
            "name": "update_lead",
            "display_name": "Update lead",
            "description": UPDATE_SCHEMA["description"],
            "handler_key": "update_lead",
            "schema_json": json.dumps(UPDATE_SCHEMA),
            "risk_level": "medium",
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
                "WHERE agent_version_id = :vid AND tool_name = 'update_lead'"
            ),
            {"vid": str(ver["id"])},
        ).first()
        if not exists:
            conn.execute(
                sa.text(
                    "INSERT INTO agent_tool_bindings "
                    "(id, agent_version_id, tenant_id, tool_name, enabled, created_at) "
                    "VALUES (:id, :vid, :tid, 'update_lead', true, now())"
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
        if "update_lead" not in names:
            if "create_lead" in names:
                idx = names.index("create_lead") + 1
                names.insert(idx, "update_lead")
            else:
                names.append("update_lead")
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
            "DELETE FROM agent_tool_bindings WHERE tool_name = 'update_lead'"
        )
    )
    conn.execute(sa.text("DELETE FROM tools WHERE name = 'update_lead'"))
