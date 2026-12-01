"""Tracked outbound email helpers (pixel + click redirects)."""

from __future__ import annotations

import hashlib
import hmac
import logging
import re
import secrets
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.crm.events import publish_crm_event
from app.crm.service import append_activity
from app.db.models.email_message import EmailMessage, EmailTrackingEvent

logger = logging.getLogger(__name__)

_HREF_RE = re.compile(r'href=["\'](https?://[^"\']+)["\']', re.IGNORECASE)
_TRACKING_PIXEL = (
    b"GIF89a\x01\x00\x01\x00\x80\x00\x00\xff\xff\xff\x00\x00\x00!\xf9\x04"
    b"\x01\x00\x00\x00\x00,\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;"
)


def new_tracking_token() -> str:
    return secrets.token_urlsafe(24)


def tracking_base_url(settings: Settings | None = None) -> str:
    cfg = settings or get_settings()
    base = (cfg.public_base_url or "").rstrip("/")
    if not base:
        base = f"http://127.0.0.1:{cfg.api_port}"
    return base


def is_safe_http_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
    except Exception:  # noqa: BLE001
        return False
    if parsed.scheme not in {"http", "https"}:
        return False
    if not parsed.netloc:
        return False
    # Block obvious open-redirect style javascript/data hosts
    host = parsed.hostname or ""
    if host.lower() in {"localhost"} and parsed.scheme != "https":
        return True
    return True


def _link_id(url: str) -> str:
    return hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]


def inject_tracking(
    *,
    body_html: str | None,
    tracking_token: str,
    settings: Settings | None = None,
) -> tuple[str | None, dict[str, str]]:
    """Rewrite links + append open pixel. Returns (html, link_map)."""
    if not body_html:
        return body_html, {}
    base = tracking_base_url(settings)
    link_map: dict[str, str] = {}

    def _rewrite(match: re.Match[str]) -> str:
        url = match.group(1)
        if not is_safe_http_url(url):
            return match.group(0)
        lid = _link_id(url)
        link_map[lid] = url
        tracked = f"{base}/v1/t/c/{tracking_token}/{lid}"
        quote = match.group(0)[5]
        return f"href={quote}{tracked}{quote}"

    rewritten = _HREF_RE.sub(_rewrite, body_html)
    pixel = (
        f'<img src="{base}/v1/t/o/{tracking_token}.gif" width="1" height="1" '
        f'alt="" style="display:none;width:1px;height:1px;border:0;" />'
    )
    if "</body>" in rewritten.lower():
        idx = rewritten.lower().rfind("</body>")
        rewritten = rewritten[:idx] + pixel + rewritten[idx:]
    else:
        rewritten = rewritten + pixel
    return rewritten, link_map


async def create_tracked_email(
    session: AsyncSession,
    *,
    tenant_id: str,
    to_addresses: str,
    subject: str,
    body_html: str | None = None,
    body_text: str | None = None,
    from_address: str | None = None,
    cc_addresses: str | None = None,
    contact_id: UUID | None = None,
    company_id: UUID | None = None,
    deal_id: UUID | None = None,
    created_by_user_id: UUID | None = None,
    provider: str = "log",
    status: str = "logged",
    metadata: dict[str, Any] | None = None,
    settings: Settings | None = None,
    publish_event: bool = True,
) -> EmailMessage:
    token = new_tracking_token()
    tracked_html, link_map = inject_tracking(
        body_html=body_html, tracking_token=token, settings=settings
    )
    meta = dict(metadata or {})
    if link_map:
        meta["tracked_links"] = link_map
    msg = EmailMessage(
        tenant_id=tenant_id,
        contact_id=contact_id,
        company_id=company_id,
        deal_id=deal_id,
        direction="outbound",
        provider=provider,
        from_address=from_address,
        to_addresses=to_addresses[:1024],
        cc_addresses=cc_addresses,
        subject=subject[:512],
        body_text=body_text,
        body_html=tracked_html,
        status=status,
        tracking_token=token,
        sent_at=datetime.now(timezone.utc) if status in {"sent", "logged"} else None,
        created_by_user_id=created_by_user_id,
        metadata_json=meta,
    )
    session.add(msg)
    await session.flush()

    if contact_id is not None:
        activity = await append_activity(
            session,
            tenant_id=tenant_id,
            contact_id=contact_id,
            company_id=company_id,
            activity_type="email",
            subject=f"Email sent: {subject[:200]}",
            body=body_text or None,
            source_type="email",
            source_id=str(msg.id),
            metadata={
                "email_id": str(msg.id),
                "to": to_addresses,
                "open_count": 0,
                "click_count": 0,
            },
        )
        msg.crm_activity_id = activity.id
        await session.flush()

    if publish_event:
        await publish_crm_event(
            session,
            tenant_id=tenant_id,
            event_type="email.sent",
            aggregate_type="email",
            aggregate_id=msg.id,
            payload={
                "email_id": str(msg.id),
                "contact_id": str(contact_id) if contact_id else None,
                "company_id": str(company_id) if company_id else None,
                "deal_id": str(deal_id) if deal_id else None,
                "subject": subject,
                "to": to_addresses,
            },
        )
    return msg


def _suspect_bot(user_agent: str | None) -> bool:
    ua = (user_agent or "").lower()
    needles = (
        "bot",
        "crawler",
        "spider",
        "preview",
        "slack",
        "facebookexternalhit",
        "security",
        "scanner",
        "proofpoint",
        "barracuda",
        "mime",
    )
    return any(n in ua for n in needles)


async def record_open(
    session: AsyncSession,
    *,
    token: str,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> EmailMessage | None:
    msg = await session.scalar(
        select(EmailMessage).where(EmailMessage.tracking_token == token)
    )
    if msg is None:
        return None
    now = datetime.now(timezone.utc)
    suspected = _suspect_bot(user_agent)
    event = EmailTrackingEvent(
        tenant_id=msg.tenant_id,
        email_message_id=msg.id,
        event_type="open",
        user_agent=(user_agent or "")[:512] or None,
        ip_address=(ip_address or "")[:64] or None,
        occurred_at=now,
        metadata_json={"estimated": True, "suspected_bot": suspected},
    )
    session.add(event)
    msg.open_count = int(msg.open_count or 0) + 1
    if msg.first_opened_at is None:
        msg.first_opened_at = now
    msg.last_opened_at = now
    await session.flush()

    if msg.contact_id is not None:
        await append_activity(
            session,
            tenant_id=msg.tenant_id,
            contact_id=msg.contact_id,
            company_id=msg.company_id,
            activity_type="email_open",
            subject=f"Email opened: {msg.subject[:180]}",
            body="Estimated open (tracking pixel). May include privacy proxies/scanners.",
            source_type="email",
            source_id=str(msg.id),
            metadata={
                "email_id": str(msg.id),
                "open_count": msg.open_count,
                "first_opened_at": msg.first_opened_at.isoformat()
                if msg.first_opened_at
                else None,
                "last_opened_at": msg.last_opened_at.isoformat()
                if msg.last_opened_at
                else None,
                "suspected_bot": suspected,
            },
        )

    await publish_crm_event(
        session,
        tenant_id=msg.tenant_id,
        event_type="email.opened",
        aggregate_type="email",
        aggregate_id=msg.id,
        payload={
            "email_id": str(msg.id),
            "contact_id": str(msg.contact_id) if msg.contact_id else None,
            "company_id": str(msg.company_id) if msg.company_id else None,
            "deal_id": str(msg.deal_id) if msg.deal_id else None,
            "open_count": msg.open_count,
            "suspected_bot": suspected,
        },
    )
    return msg


async def resolve_tracked_url(msg: EmailMessage, link_id: str) -> str | None:
    links = (msg.metadata_json or {}).get("tracked_links") or {}
    url = links.get(link_id)
    if not url or not is_safe_http_url(str(url)):
        return None
    return str(url)


async def record_click(
    session: AsyncSession,
    *,
    token: str,
    link_id: str,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> tuple[EmailMessage | None, str | None]:
    msg = await session.scalar(
        select(EmailMessage).where(EmailMessage.tracking_token == token)
    )
    if msg is None:
        return None, None
    dest = await resolve_tracked_url(msg, link_id)
    if not dest:
        return msg, None
    now = datetime.now(timezone.utc)
    suspected = _suspect_bot(user_agent)
    session.add(
        EmailTrackingEvent(
            tenant_id=msg.tenant_id,
            email_message_id=msg.id,
            event_type="click",
            url=dest,
            user_agent=(user_agent or "")[:512] or None,
            ip_address=(ip_address or "")[:64] or None,
            occurred_at=now,
            metadata_json={"link_id": link_id, "suspected_bot": suspected},
        )
    )
    msg.click_count = int(msg.click_count or 0) + 1
    await session.flush()

    if msg.contact_id is not None:
        await append_activity(
            session,
            tenant_id=msg.tenant_id,
            contact_id=msg.contact_id,
            company_id=msg.company_id,
            activity_type="email_click",
            subject=f"Email link clicked: {msg.subject[:160]}",
            body=dest,
            source_type="email",
            source_id=str(msg.id),
            metadata={
                "email_id": str(msg.id),
                "link_id": link_id,
                "url": dest,
                "click_count": msg.click_count,
                "suspected_bot": suspected,
            },
        )

    await publish_crm_event(
        session,
        tenant_id=msg.tenant_id,
        event_type="email.clicked",
        aggregate_type="email",
        aggregate_id=msg.id,
        payload={
            "email_id": str(msg.id),
            "contact_id": str(msg.contact_id) if msg.contact_id else None,
            "company_id": str(msg.company_id) if msg.company_id else None,
            "deal_id": str(msg.deal_id) if msg.deal_id else None,
            "link_id": link_id,
            "click_count": msg.click_count,
        },
    )
    return msg, dest


def tracking_pixel_bytes() -> bytes:
    return _TRACKING_PIXEL


def sign_optional(value: str, secret: str) -> str:
    return hmac.new(secret.encode(), value.encode(), hashlib.sha256).hexdigest()[:16]
