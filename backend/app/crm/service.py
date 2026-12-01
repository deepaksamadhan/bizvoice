"""Native CRM helpers: contact identity resolution and timeline activities."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.contact import Contact
from app.db.models.conversation import Conversation, ConversationMessage
from app.db.models.crm_activity import CrmActivity
from app.db.models.voice_call import VoiceCall


def normalize_phone(phone: str | None) -> str | None:
    if not phone:
        return None
    cleaned = "".join(ch for ch in phone.strip() if ch.isdigit() or ch == "+")
    if not cleaned:
        return None
    digits = "".join(ch for ch in cleaned if ch.isdigit())
    # Bare 10-digit Indian mobile (starts 6–9) → +91…
    if (
        not cleaned.startswith("+")
        and len(digits) == 10
        and digits[0] in "6789"
    ):
        cleaned = f"+91{digits}"
    elif not cleaned.startswith("+") and cleaned.isdigit():
        cleaned = f"+{cleaned}"
    return cleaned[:32]


def phones_match(a: str | None, b: str | None) -> bool:
    """True when two phone values refer to the same number (E.164 / national / short DID)."""
    da = "".join(ch for ch in str(a or "") if ch.isdigit())
    db = "".join(ch for ch in str(b or "") if ch.isdigit())
    if not da or not db:
        return False
    if da == db:
        return True
    if min(len(da), len(db)) < 8:
        return da.endswith(db) or db.endswith(da)
    return da[-10:] == db[-10:]


async def resolve_or_create_contact(
    session: AsyncSession,
    *,
    tenant_id: str,
    phone_e164: str | None = None,
    email: str | None = None,
    full_name: str | None = None,
    source: str | None = None,
) -> Contact | None:
    """Find contact by phone (preferred) or email; create when phone present."""
    phone = normalize_phone(phone_e164)
    email_norm = (email or "").strip().lower() or None

    if phone:
        existing = await session.scalar(
            select(Contact).where(
                Contact.tenant_id == tenant_id,
                Contact.phone_e164 == phone,
            )
        )
        if existing is not None:
            changed = False
            if full_name and not existing.full_name:
                existing.full_name = full_name
                changed = True
            if email_norm and not existing.email:
                existing.email = email_norm
                changed = True
            if changed:
                existing.updated_at = datetime.now(timezone.utc)
                await session.flush()
            return existing

    if email_norm and not phone:
        existing = await session.scalar(
            select(Contact).where(
                Contact.tenant_id == tenant_id,
                Contact.email == email_norm,
            )
        )
        if existing is not None:
            return existing

    if not phone and not email_norm:
        return None

    row = Contact(
        tenant_id=tenant_id,
        phone_e164=phone,
        email=email_norm,
        full_name=full_name,
        lifecycle_status="lead",
        source=source,
    )
    session.add(row)
    await session.flush()
    return row


async def link_conversation_contact(
    session: AsyncSession,
    *,
    conversation: Conversation,
    phone_e164: str | None,
    display_name: str | None = None,
    source: str | None = None,
) -> Contact | None:
    """Resolve contact and set conversation.contact_id when missing."""
    if conversation.contact_id is not None:
        return await session.get(Contact, conversation.contact_id)

    contact = await resolve_or_create_contact(
        session,
        tenant_id=conversation.tenant_id,
        phone_e164=phone_e164,
        full_name=display_name,
        source=source,
    )
    if contact is None:
        return None
    conversation.contact_id = contact.id
    await session.flush()
    return contact


async def append_activity(
    session: AsyncSession,
    *,
    tenant_id: str,
    contact_id: UUID,
    activity_type: str,
    subject: str | None = None,
    body: str | None = None,
    company_id: UUID | None = None,
    occurred_at: datetime | None = None,
    source_type: str | None = None,
    source_id: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> CrmActivity:
    row = CrmActivity(
        tenant_id=tenant_id,
        contact_id=contact_id,
        company_id=company_id,
        activity_type=activity_type,
        subject=subject,
        body=body,
        occurred_at=occurred_at or datetime.now(timezone.utc),
        source_type=source_type,
        source_id=source_id,
        metadata_json=metadata,
    )
    session.add(row)
    await session.flush()
    return row


TIMELINE_CATEGORIES = ("note", "email", "call", "task", "meeting", "message", "system")


def timeline_category(activity_type: str | None) -> str:
    """Map a stored activity_type onto a HubSpot-style timeline tab."""
    t = (activity_type or "").strip().lower()
    if t in {"note", "email", "call", "task", "meeting", "message"}:
        return t
    if t in {"email_open", "email_click", "email_sent", "email_revisit"}:
        return "email"
    if t in {"document_view", "document_open"}:
        return "message"
    if t in {"workflow", "workflow_executed"}:
        return "system"
    return "system"


async def linked_voice_calls(
    session: AsyncSession,
    *,
    tenant_id: str,
    contact: Contact,
    scan_limit: int = 200,
) -> list[VoiceCall]:
    """Voice calls for a contact: metadata.contact_id match or phone match."""
    contact_id_str = str(contact.id)
    phone = normalize_phone(contact.phone_e164)
    rows = (
        await session.scalars(
            select(VoiceCall)
            .where(VoiceCall.tenant_id == tenant_id)
            .order_by(VoiceCall.started_at.desc())
            .limit(scan_limit)
        )
    ).all()
    linked: list[VoiceCall] = []
    for call in rows:
        cmeta = call.metadata_json or {}
        if str(cmeta.get("contact_id") or "") == contact_id_str:
            linked.append(call)
        elif phone and (
            phones_match(phone, call.from_e164) or phones_match(phone, call.to_e164)
        ):
            linked.append(call)
    return linked


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt else None


def _activity_entry(a: CrmActivity) -> dict[str, Any]:
    return {
        "kind": "activity",
        "id": str(a.id),
        "activity_type": a.activity_type,
        "category": timeline_category(a.activity_type),
        "subject": a.subject,
        "body": a.body,
        "occurred_at": _iso(a.occurred_at),
        "source_type": a.source_type,
        "source_id": a.source_id,
        "metadata": a.metadata_json or {},
        "editable": a.source_type == "manual",
    }


def _voice_call_entry(call: VoiceCall) -> dict[str, Any]:
    cmeta = call.metadata_json or {}
    recording_url = (
        cmeta.get("recording_url")
        or cmeta.get("recording")
        or cmeta.get("vobiz_recording_url")
    )
    direction = call.direction or "call"
    return {
        "kind": "voice_call",
        "id": str(call.id),
        "activity_type": "call",
        "category": "call",
        "subject": f"{direction.title()} call · {call.status}",
        "body": call.summary,
        "occurred_at": _iso(call.started_at),
        "source_type": "voice_call",
        "source_id": str(call.id),
        "metadata": {
            "direction": call.direction,
            "status": call.status,
            "from_e164": call.from_e164,
            "to_e164": call.to_e164,
            "duration_sec": call.duration_sec,
            "recording_play_url": (
                f"/v1/calls/{call.id}/recording" if recording_url else None
            ),
        },
        "editable": False,
    }


async def contact_timeline_page(
    session: AsyncSession,
    *,
    tenant_id: str,
    contact_id: UUID,
    types: set[str] | None = None,
    before: datetime | None = None,
    limit: int = 50,
) -> dict[str, Any]:
    """HubSpot-style timeline: activities + voice calls + messages, newest first.

    ``types`` filters on timeline categories; ``before`` pages backwards.
    """
    contact = await session.get(Contact, contact_id)
    if contact is None or contact.tenant_id != tenant_id:
        return {"items": [], "next_before": None, "counts": {}, "total": 0}

    wanted = {t for t in (types or set()) if t in TIMELINE_CATEGORIES} or set(
        TIMELINE_CATEGORIES
    )
    fetch = limit + 1

    act_stmt = select(CrmActivity).where(
        CrmActivity.tenant_id == tenant_id,
        CrmActivity.contact_id == contact_id,
    )
    if before is not None:
        act_stmt = act_stmt.where(CrmActivity.occurred_at < before)
    activities = (
        await session.scalars(act_stmt.order_by(CrmActivity.occurred_at.desc()).limit(fetch * 3))
    ).all()

    calls = await linked_voice_calls(session, tenant_id=tenant_id, contact=contact)
    call_ids = {str(c.id) for c in calls}

    items: list[dict[str, Any]] = []
    for a in activities:
        if a.source_type == "voice_call" and a.source_id in call_ids:
            continue
        entry = _activity_entry(a)
        if entry["category"] in wanted:
            items.append(entry)

    if "call" in wanted:
        for c in calls:
            if before is not None and c.started_at and c.started_at >= before:
                continue
            items.append(_voice_call_entry(c))

    if "message" in wanted:
        conv_ids = (
            await session.scalars(
                select(Conversation.id).where(
                    Conversation.tenant_id == tenant_id,
                    Conversation.contact_id == contact_id,
                )
            )
        ).all()
        if conv_ids:
            msg_stmt = select(ConversationMessage).where(
                ConversationMessage.tenant_id == tenant_id,
                ConversationMessage.conversation_id.in_(list(conv_ids)),
            )
            if before is not None:
                msg_stmt = msg_stmt.where(ConversationMessage.created_at < before)
            messages = (
                await session.scalars(
                    msg_stmt.order_by(ConversationMessage.created_at.desc()).limit(fetch)
                )
            ).all()
            for m in messages:
                items.append(
                    {
                        "kind": "message",
                        "id": str(m.id),
                        "activity_type": "message",
                        "category": "message",
                        "subject": f"{m.direction} · {m.sender_role}",
                        "body": m.body,
                        "occurred_at": _iso(m.created_at),
                        "source_type": "conversation_message",
                        "source_id": str(m.conversation_id),
                        "metadata": {},
                        "editable": False,
                    }
                )

    items.sort(key=lambda x: x.get("occurred_at") or "", reverse=True)
    page = items[:limit]
    next_before = page[-1]["occurred_at"] if len(items) > limit and page else None

    count_rows = (
        await session.execute(
            select(CrmActivity.activity_type, func.count())
            .where(
                CrmActivity.tenant_id == tenant_id,
                CrmActivity.contact_id == contact_id,
            )
            .group_by(CrmActivity.activity_type)
        )
    ).all()
    counts: dict[str, int] = {c: 0 for c in TIMELINE_CATEGORIES}
    for activity_type, n in count_rows:
        counts[timeline_category(activity_type)] += int(n)
    linked_activity_calls = sum(
        1 for a in activities if a.source_type == "voice_call" and a.source_id in call_ids
    )
    counts["call"] += len(calls) - linked_activity_calls
    counts["call"] = max(counts["call"], 0)
    return {
        "items": page,
        "next_before": next_before,
        "counts": counts,
        "total": sum(counts.values()),
    }


async def contact_timeline(
    session: AsyncSession,
    *,
    tenant_id: str,
    contact_id: UUID,
    limit: int = 50,
) -> list[dict[str, Any]]:
    """Merge CRM activities + voice calls + recent platform messages for a contact."""
    page = await contact_timeline_page(
        session, tenant_id=tenant_id, contact_id=contact_id, limit=limit
    )
    return page["items"]


async def last_contacted_at(
    session: AsyncSession, *, tenant_id: str, contact: Contact
) -> datetime | None:
    """Newest call / email / meeting touchpoint for a contact."""
    latest_activity = await session.scalar(
        select(func.max(CrmActivity.occurred_at)).where(
            CrmActivity.tenant_id == tenant_id,
            CrmActivity.contact_id == contact.id,
            CrmActivity.activity_type.in_(["call", "email", "meeting"]),
        )
    )
    calls = await linked_voice_calls(
        session, tenant_id=tenant_id, contact=contact, scan_limit=100
    )
    latest_call = max((c.started_at for c in calls if c.started_at), default=None)
    candidates = [d for d in (latest_activity, latest_call) if d is not None]
    return max(candidates) if candidates else None
