"""Redact secrets from WhatsApp / Meta error bodies and logs (M2.5)."""

from __future__ import annotations

import json
import re
from typing import Any

_BEARER_RE = re.compile(r"(Bearer\s+)([A-Za-z0-9._\-]{8,})", re.IGNORECASE)
_TOKEN_KV_RE = re.compile(
    r"(access_token|app_secret|token|authorization)([\"']?\s*[:=]\s*[\"']?)([^\"'\s,}&]+)",
    re.IGNORECASE,
)


def redact_secrets(text: str, *, max_len: int = 400) -> str:
    """Best-effort strip of tokens from Meta/error strings before log or client detail."""
    if not text:
        return ""
    out = _BEARER_RE.sub(r"\1[REDACTED]", text)
    out = _TOKEN_KV_RE.sub(r"\1\2[REDACTED]", out)
    return out[:max_len]


def sanitize_meta_error_detail(body: str, *, max_len: int = 400) -> str:
    """Parse Meta Graph error JSON into a safe operator-facing message."""
    try:
        payload = json.loads(body)
        err = payload.get("error") if isinstance(payload, dict) else None
        if not isinstance(err, dict):
            return redact_secrets(body, max_len=max_len)
        msg = str(err.get("message") or "WhatsApp API error")
        code = err.get("code")
        sub = err.get("error_subcode")
        if code == 190:
            return (
                "WhatsApp access token is invalid or expired "
                f"(Meta {code}/{sub}): {redact_secrets(msg, max_len=200)}. "
                "Update the tenant WhatsApp account token under Settings."
            )
        return redact_secrets(msg, max_len=max_len)
    except Exception:
        return redact_secrets(body, max_len=max_len)


def public_send_result(result: dict[str, Any] | None) -> dict[str, Any]:
    """Return only safe fields from a Graph send response."""
    if not isinstance(result, dict):
        return {}
    messages = []
    for row in result.get("messages") or []:
        if isinstance(row, dict) and row.get("id"):
            messages.append({"id": row.get("id")})
    out: dict[str, Any] = {"messaging_product": result.get("messaging_product") or "whatsapp"}
    if messages:
        out["messages"] = messages
    if result.get("contacts"):
        # contacts may include wa_id only — keep minimal
        contacts = []
        for c in result.get("contacts") or []:
            if isinstance(c, dict) and c.get("wa_id"):
                contacts.append({"wa_id": c.get("wa_id"), "input": c.get("input")})
        if contacts:
            out["contacts"] = contacts
    return out
