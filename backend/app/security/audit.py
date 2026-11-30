"""Structured security audit events (M2.6). DB audit_logs table is a later milestone."""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger("bizvoice.audit")


def audit_event(
    kind: str,
    *,
    tenant_id: str | None = None,
    actor: str | None = None,
    detail: dict[str, Any] | None = None,
) -> None:
    """Emit a redaction-safe audit line (no secrets in detail)."""
    payload = {
        "kind": kind,
        "tenant_id": tenant_id,
        "actor": actor,
        "detail": detail or {},
    }
    logger.info("audit %s", payload)
