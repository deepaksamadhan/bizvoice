"""Channel-independent conversation engine (M4)."""

from app.conversations.service import (
    append_message,
    ensure_participant,
    get_by_external_ref,
    get_or_create_for_external,
    touch_activity,
)

__all__ = [
    "append_message",
    "ensure_participant",
    "get_by_external_ref",
    "get_or_create_for_external",
    "touch_activity",
]
