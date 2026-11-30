"""WhatsApp campaign recipients + run helpers."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.db.models.campaign import Campaign, CampaignRecipient
from app.db.models.contact import Contact

CAMPAIGN_STATUSES = frozenset(
    {"draft", "scheduled", "running", "paused", "completed", "cancelled"}
)
RECIPIENT_STATUSES = frozenset({"pending", "sent", "failed", "skipped"})
PHONE_RE = re.compile(r"^\+?[1-9]\d{7,14}$")


def normalize_phone(raw: str) -> str:
    digits = re.sub(r"[^\d+]", "", (raw or "").strip())
    if digits.startswith("00"):
        digits = "+" + digits[2:]
    if not digits.startswith("+") and digits.isdigit():
        digits = "+" + digits
    if not PHONE_RE.match(digits):
        raise HTTPException(status_code=400, detail=f"Invalid phone: {raw!r}")
    return digits


def default_stats() -> dict[str, int]:
    return {
        "total": 0,
        "pending": 0,
        "sent": 0,
        "failed": 0,
        "skipped": 0,
    }


async def refresh_stats(session: AsyncSession, campaign: Campaign) -> dict[str, int]:
    rows = (
        await session.execute(
            select(CampaignRecipient.status, func.count())
            .where(CampaignRecipient.campaign_id == campaign.id)
            .group_by(CampaignRecipient.status)
        )
    ).all()
    stats = default_stats()
    for status, count in rows:
        key = str(status)
        if key in stats:
            stats[key] = int(count)
        stats["total"] += int(count)
    campaign.stats = stats
    campaign.updated_at = datetime.now(timezone.utc)
    return stats


async def add_recipients(
    session: AsyncSession,
    *,
    campaign: Campaign,
    phones: list[str] | None = None,
    contact_ids: list[UUID] | None = None,
) -> list[CampaignRecipient]:
    if campaign.status not in {"draft", "scheduled", "paused"}:
        raise HTTPException(
            status_code=400,
            detail="Recipients can only be added while draft/scheduled/paused",
        )

    created: list[CampaignRecipient] = []
    seen: set[str] = set()

    existing = set(
        (
            await session.scalars(
                select(CampaignRecipient.phone_e164).where(
                    CampaignRecipient.campaign_id == campaign.id
                )
            )
        ).all()
    )

    async def _add(phone: str, contact_id: UUID | None) -> None:
        if phone in existing or phone in seen:
            return
        seen.add(phone)
        row = CampaignRecipient(
            tenant_id=campaign.tenant_id,
            campaign_id=campaign.id,
            contact_id=contact_id,
            phone_e164=phone,
            status="pending",
        )
        session.add(row)
        created.append(row)

    for raw in phones or []:
        await _add(normalize_phone(raw), None)

    for cid in contact_ids or []:
        contact = await session.get(Contact, cid)
        if contact is None or contact.tenant_id != campaign.tenant_id:
            raise HTTPException(status_code=400, detail=f"Invalid contact_id: {cid}")
        if not contact.phone_e164:
            raise HTTPException(
                status_code=400, detail=f"Contact {cid} has no phone_e164"
            )
        await _add(normalize_phone(contact.phone_e164), contact.id)

    await session.flush()
    await refresh_stats(session, campaign)
    return created


async def run_campaign(
    session: AsyncSession,
    *,
    settings: Settings,
    campaign: Campaign,
    dry_run: bool = False,
    limit: int = 500,
) -> dict[str, Any]:
    if campaign.channel != "whatsapp":
        raise HTTPException(
            status_code=400, detail="M14 run supports WhatsApp campaigns only"
        )
    if campaign.status in {"completed", "cancelled"}:
        raise HTTPException(
            status_code=400, detail=f"Cannot run campaign in status={campaign.status}"
        )
    if not (campaign.message_template or campaign.template_name):
        raise HTTPException(
            status_code=400,
            detail="Campaign needs message_template or template_name before run",
        )

    pending = (
        await session.scalars(
            select(CampaignRecipient)
            .where(
                CampaignRecipient.campaign_id == campaign.id,
                CampaignRecipient.status == "pending",
            )
            .order_by(CampaignRecipient.created_at.asc())
            .limit(limit)
        )
    ).all()

    now = datetime.now(timezone.utc)
    if campaign.started_at is None:
        campaign.started_at = now
    campaign.status = "running"
    campaign.updated_at = now

    creds = None
    if not dry_run:
        from app.integrations.whatsapp_client import (
            WhatsAppConfigError,
            send_template_message,
            send_text_message,
        )
        from app.integrations.whatsapp_credentials import (
            resolve_tenant_whatsapp_credentials,
        )

        try:
            creds = await resolve_tenant_whatsapp_credentials(
                session, tenant_id=campaign.tenant_id, settings=settings
            )
        except WhatsAppConfigError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    sent = failed = skipped = 0
    for row in pending:
        try:
            if dry_run:
                row.status = "sent"
                row.provider_message_id = "dry_run"
                row.sent_at = now
                row.error = None
                sent += 1
                continue

            assert creds is not None
            if campaign.template_name:
                result = await send_template_message(
                    settings,
                    to=row.phone_e164,
                    template_name=campaign.template_name,
                    language_code=campaign.language_code or "en_US",
                    access_token=creds.access_token,
                    phone_number_id=creds.phone_number_id,
                )
            else:
                result = await send_text_message(
                    settings,
                    to=row.phone_e164,
                    body=campaign.message_template or "",
                    access_token=creds.access_token,
                    phone_number_id=creds.phone_number_id,
                )
            mid = (result.get("messages") or [{}])[0].get("id")
            row.status = "sent"
            row.provider_message_id = mid
            row.sent_at = datetime.now(timezone.utc)
            row.error = None
            sent += 1
        except Exception as exc:  # noqa: BLE001 — per-recipient isolation
            row.status = "failed"
            row.error = str(exc)[:2000]
            failed += 1

    stats = await refresh_stats(session, campaign)
    if stats["pending"] == 0:
        campaign.status = "completed"
        campaign.completed_at = datetime.now(timezone.utc)
    if sent:
        from app.usage.service import emit_usage

        await emit_usage(
            session,
            tenant_id=campaign.tenant_id,
            event_type="campaign.message_sent",
            quantity=sent,
            unit="count",
            metadata={"campaign_id": str(campaign.id), "dry_run": dry_run},
        )
    await session.flush()
    return {
        "processed": len(pending),
        "sent": sent,
        "failed": failed,
        "skipped": skipped,
        "dry_run": dry_run,
        "campaign_status": campaign.status,
        "stats": stats,
    }


async def set_campaign_status(
    session: AsyncSession, *, campaign: Campaign, status: str
) -> Campaign:
    status_n = status.strip().lower()
    if status_n not in CAMPAIGN_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid campaign status")
    campaign.status = status_n
    campaign.updated_at = datetime.now(timezone.utc)
    if status_n == "cancelled":
        campaign.completed_at = datetime.now(timezone.utc)
    await session.flush()
    return campaign
