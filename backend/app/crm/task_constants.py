"""Shared CRM task status / priority / type constants (HubSpot-aligned)."""

from __future__ import annotations

TASK_STATUSES = {
    "not_started",
    "in_progress",
    "waiting",
    "completed",
    "deferred",
}

# Incomplete / actionable — used for overdue, insights, catch-up "open" lists.
# Include legacy `open` until migration 0038 backfill runs on every environment.
OPEN_TASK_STATUSES = frozenset({"not_started", "in_progress", "waiting", "open"})

TASK_PRIORITIES = {"low", "medium", "high"}
TASK_TYPES = {"todo", "call", "email"}

BOARD_STATUSES = (
    "not_started",
    "in_progress",
    "waiting",
    "completed",
    "deferred",
)


def normalize_task_status(value: str | None) -> str | None:
    """Map legacy `open` → `not_started`; lowercase strip otherwise."""
    if value is None:
        return None
    v = value.strip().lower()
    if v == "open":
        return "not_started"
    return v


def is_open_task_status(status: str | None) -> bool:
    return normalize_task_status(status) in OPEN_TASK_STATUSES
