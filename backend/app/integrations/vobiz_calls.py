"""Vobiz REST Call API — outbound dial that hits our Answer URL (Stream cascade)."""

from __future__ import annotations

import logging
from typing import Any

import httpx

from app.config import Settings

logger = logging.getLogger(__name__)

VOBIZ_API = "https://api.vobiz.ai/api/v1"


def _auth_headers(settings: Settings) -> dict[str, str]:
    auth_id = (settings.vobiz_auth_id or "").strip()
    token = (settings.vobiz_auth_token or "").strip()
    if not auth_id or not token:
        raise ValueError("VOBIZ_AUTH_ID / VOBIZ_AUTH_TOKEN required for cascade outbound")
    return {
        "X-Auth-ID": auth_id,
        "X-Auth-Token": token,
        "Content-Type": "application/json",
    }


def _digits(raw: str | None) -> str:
    return "".join(ch for ch in str(raw or "") if ch.isdigit())


async def create_outbound_call(
    settings: Settings,
    *,
    to_e164: str,
    answer_url: str,
    hangup_url: str | None = None,
    from_e164: str | None = None,
    time_limit_sec: int = 600,
) -> dict[str, Any]:
    """
    POST /Account/{auth_id}/Call/ — Vobiz dials ``to`` and fetches ``answer_url`` XML.

    Returns ``{request_uuid, api_id, raw}``. ``request_uuid`` is the CallUUID.
    """
    headers = _auth_headers(settings)
    auth_id = headers["X-Auth-ID"]
    from_num = _digits(from_e164) or _digits(settings.vobiz_phone_number)
    to_num = _digits(to_e164)
    if not from_num:
        raise ValueError("VOBIZ_PHONE_NUMBER (from) required for cascade outbound")
    if not to_num:
        raise ValueError("Destination number required")
    if not (answer_url or "").strip():
        raise ValueError("answer_url required")

    body: dict[str, Any] = {
        "from": from_num,
        "to": to_num,
        "answer_url": answer_url.strip(),
        "answer_method": "POST",
        "time_limit": str(int(time_limit_sec)),
        # Give the callee time to pick up before carrier cancels.
        "ring_timeout": "45",
    }
    if hangup_url:
        body["hangup_url"] = hangup_url.strip()
        body["hangup_method"] = "POST"

    url = f"{VOBIZ_API}/Account/{auth_id}/Call/"
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(url, headers=headers, json=body)
        text = resp.text
        if resp.status_code >= 400:
            logger.error(
                "Vobiz Call failed status=%s body=%s", resp.status_code, text[:500]
            )
            raise RuntimeError(f"Vobiz Call API {resp.status_code}: {text[:300]}")
        try:
            payload = resp.json() if resp.content else {}
        except Exception:
            payload = {}
    if not isinstance(payload, dict):
        payload = {}
    request_uuid = str(
        payload.get("request_uuid") or payload.get("call_uuid") or ""
    ).strip()
    logger.info(
        "Vobiz Call fired request_uuid=%s from=%s to=%s",
        request_uuid,
        from_num,
        to_num,
    )
    return {
        "request_uuid": request_uuid,
        "api_id": payload.get("api_id"),
        "raw": payload,
        "from_e164": from_num,
        "to_e164": to_num,
    }
