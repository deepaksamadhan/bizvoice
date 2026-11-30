"""Meta WhatsApp Cloud API (Graph) client."""

from __future__ import annotations

import logging
from typing import Any

import httpx

from app.config import Settings
from app.integrations.whatsapp_redact import redact_secrets

logger = logging.getLogger(__name__)

GRAPH_HOST = "https://graph.facebook.com"


class WhatsAppConfigError(RuntimeError):
    """Missing WhatsApp credentials in settings."""


class WhatsAppAPIError(RuntimeError):
    """Graph API returned an error response."""

    def __init__(self, status_code: int, body: str) -> None:
        self.status_code = status_code
        self.body = body
        super().__init__(f"WhatsApp API error status={status_code} body={body[:500]}")


def _require_whatsapp(settings: Settings) -> None:
    if not settings.whatsapp_access_token:
        raise WhatsAppConfigError("WHATSAPP_ACCESS_TOKEN is not set in backend/.env")
    if not settings.whatsapp_phone_number_id:
        raise WhatsAppConfigError("WHATSAPP_PHONE_NUMBER_ID is not set in backend/.env")


def _messages_url(settings: Settings, phone_number_id: str | None = None) -> str:
    version = settings.whatsapp_graph_version.strip("/") or "v25.0"
    phone_id = phone_number_id or settings.whatsapp_phone_number_id
    if not phone_id:
        raise WhatsAppConfigError("WhatsApp phone_number_id is missing")
    return f"{GRAPH_HOST}/{version}/{phone_id}/messages"


def _auth_headers(settings: Settings, access_token: str | None = None) -> dict[str, str]:
    token = access_token or settings.whatsapp_access_token
    if not token:
        raise WhatsAppConfigError("WHATSAPP_ACCESS_TOKEN is not set")
    return {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }


async def send_template_message(
    settings: Settings,
    *,
    to: str,
    template_name: str,
    language_code: str = "en_US",
    components: list[dict[str, Any]] | None = None,
    access_token: str | None = None,
    phone_number_id: str | None = None,
) -> dict[str, Any]:
    """
    Send a WhatsApp template message.
    Equivalent to Graph POST /{phone-number-id}/messages with type=template.
    """
    if not (access_token or settings.whatsapp_access_token):
        _require_whatsapp(settings)
    if not (phone_number_id or settings.whatsapp_phone_number_id):
        _require_whatsapp(settings)
    to_digits = "".join(ch for ch in to if ch.isdigit())
    if not to_digits:
        raise ValueError("Recipient 'to' must contain digits (E.164 without + is fine)")

    template: dict[str, Any] = {
        "name": template_name,
        "language": {"code": language_code},
    }
    if components:
        template["components"] = components

    payload = {
        "messaging_product": "whatsapp",
        "to": to_digits,
        "type": "template",
        "template": template,
    }

    url = _messages_url(settings, phone_number_id)
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(
            url, headers=_auth_headers(settings, access_token), json=payload
        )

    if response.status_code >= 400:
        safe = redact_secrets(response.text, max_len=300)
        logger.error(
            "WhatsApp template send failed to=%s template=%s status=%s body=%s",
            to_digits,
            template_name,
            response.status_code,
            safe,
        )
        raise WhatsAppAPIError(response.status_code, safe)

    data = response.json() if response.content else {}
    logger.info(
        "WhatsApp template sent to=%s template=%s message_id=%s",
        to_digits,
        template_name,
        (data.get("messages") or [{}])[0].get("id"),
    )
    return data


async def send_text_message(
    settings: Settings,
    *,
    to: str,
    body: str,
    access_token: str | None = None,
    phone_number_id: str | None = None,
) -> dict[str, Any]:
    """Send a plain text WhatsApp message (within 24h session window)."""
    if not (access_token or settings.whatsapp_access_token):
        _require_whatsapp(settings)
    if not (phone_number_id or settings.whatsapp_phone_number_id):
        _require_whatsapp(settings)
    to_digits = "".join(ch for ch in to if ch.isdigit())
    if not to_digits:
        raise ValueError("Recipient 'to' must contain digits")
    if not body.strip():
        raise ValueError("Message body cannot be empty")

    payload = {
        "messaging_product": "whatsapp",
        "to": to_digits,
        "type": "text",
        "text": {"preview_url": False, "body": body},
    }

    url = _messages_url(settings, phone_number_id)
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(
            url, headers=_auth_headers(settings, access_token), json=payload
        )

    if response.status_code >= 400:
        safe = redact_secrets(response.text, max_len=300)
        logger.error(
            "WhatsApp text send failed to=%s status=%s body=%s",
            to_digits,
            response.status_code,
            safe,
        )
        raise WhatsAppAPIError(response.status_code, safe)

    data = response.json() if response.content else {}
    logger.info(
        "WhatsApp text sent to=%s message_id=%s",
        to_digits,
        (data.get("messages") or [{}])[0].get("id"),
    )
    return data


async def list_message_templates(
    settings: Settings,
    *,
    business_account_id: str,
    access_token: str | None = None,
) -> dict[str, Any]:
    """List message templates for a WhatsApp Business Account."""
    waba = (business_account_id or "").strip()
    if not waba:
        raise WhatsAppConfigError("WhatsApp business_account_id is missing")
    token = access_token or settings.whatsapp_access_token
    if not token:
        raise WhatsAppConfigError("WHATSAPP_ACCESS_TOKEN is not set")

    version = settings.whatsapp_graph_version.strip("/") or "v25.0"
    url = f"{GRAPH_HOST}/{version}/{waba}/message_templates"
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.get(
            url,
            headers=_auth_headers(settings, token),
            params={"limit": 100},
        )
    if response.status_code >= 400:
        safe = redact_secrets(response.text, max_len=300)
        logger.error(
            "WhatsApp list templates failed waba=%s status=%s body=%s",
            waba,
            response.status_code,
            safe,
        )
        raise WhatsAppAPIError(response.status_code, safe)
    return response.json() if response.content else {"data": []}
