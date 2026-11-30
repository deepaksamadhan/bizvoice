"""Code-registered tool catalog (handlers are never loaded from the DB)."""

from __future__ import annotations

from typing import Any, Awaitable, Callable

from app.tools.create_lead import TOOL_SCHEMA as CREATE_LEAD_SCHEMA
from app.tools.create_lead import run_create_lead
from app.tools.lookup_caller import TOOL_SCHEMA as LOOKUP_CALLER_SCHEMA
from app.tools.lookup_caller import run_lookup_caller
from app.tools.search_knowledge import TOOL_SCHEMA as SEARCH_KNOWLEDGE_SCHEMA
from app.tools.search_knowledge import run_search_knowledge
from app.tools.transfer_to_human import TOOL_SCHEMA as TRANSFER_TO_HUMAN_SCHEMA
from app.tools.transfer_to_human import run_transfer_to_human
from app.tools.update_lead import TOOL_SCHEMA as UPDATE_LEAD_SCHEMA
from app.tools.update_lead import run_update_lead

ToolHandler = Callable[..., Awaitable[dict[str, Any]]]

TOOL_DEFINITIONS: tuple[dict[str, Any], ...] = (
    {
        "name": "search_knowledge",
        "display_name": "Search knowledge",
        "description": SEARCH_KNOWLEDGE_SCHEMA["description"],
        "handler_key": "search_knowledge",
        "risk_level": "low",
        "schema_json": SEARCH_KNOWLEDGE_SCHEMA,
    },
    {
        "name": "lookup_caller",
        "display_name": "Lookup caller",
        "description": LOOKUP_CALLER_SCHEMA["description"],
        "handler_key": "lookup_caller",
        "risk_level": "low",
        "schema_json": LOOKUP_CALLER_SCHEMA,
    },
    {
        "name": "create_lead",
        "display_name": "Create lead",
        "description": CREATE_LEAD_SCHEMA["description"],
        "handler_key": "create_lead",
        "risk_level": "medium",
        "schema_json": CREATE_LEAD_SCHEMA,
    },
    {
        "name": "update_lead",
        "display_name": "Update lead",
        "description": UPDATE_LEAD_SCHEMA["description"],
        "handler_key": "update_lead",
        "risk_level": "medium",
        "schema_json": UPDATE_LEAD_SCHEMA,
    },
    {
        "name": "transfer_to_human",
        "display_name": "Transfer to human",
        "description": TRANSFER_TO_HUMAN_SCHEMA["description"],
        "handler_key": "transfer_to_human",
        "risk_level": "high",
        "schema_json": TRANSFER_TO_HUMAN_SCHEMA,
    },
)

HANDLER_REGISTRY: dict[str, ToolHandler] = {
    "search_knowledge": run_search_knowledge,
    "lookup_caller": run_lookup_caller,
    "create_lead": run_create_lead,
    "update_lead": run_update_lead,
    "transfer_to_human": run_transfer_to_human,
}

REGISTERED_TOOL_NAMES: tuple[str, ...] = tuple(t["name"] for t in TOOL_DEFINITIONS)

# Back-compat alias used by Realtime session wiring
REALTIME_TOOLS: list[dict[str, Any]] = [t["schema_json"] for t in TOOL_DEFINITIONS]


def schema_for_names(names: list[str] | set[str] | None) -> list[dict[str, Any]]:
    if names is None:
        return list(REALTIME_TOOLS)
    allow = {n for n in names if n}
    if not allow:
        return []
    return [t["schema_json"] for t in TOOL_DEFINITIONS if t["name"] in allow]


def required_params(tool_name: str) -> list[str]:
    for t in TOOL_DEFINITIONS:
        if t["name"] == tool_name:
            params = (t["schema_json"].get("parameters") or {}).get("required") or []
            return [str(p) for p in params]
    return []
