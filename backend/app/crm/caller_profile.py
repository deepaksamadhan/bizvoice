"""Lookup returning callers by mobile for voice agents."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.crm.service import normalize_phone
from app.db.models.contact import Contact
from app.db.models.crm_activity import CrmActivity
from app.db.models.lead import Lead
from app.db.models.voice_call import VoiceCall
from app.db.models.voice_message import VoiceMessage

LEAD_DETAIL_KEYS = (
    "full_name",
    "mobile",
    "email",
    "scheme_details",
    "sector",
    "industry",
    "age",
    "city",
    "state",
    "country",
    "pincode",
)


def _clean(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


async def lookup_caller_profile(
    session: AsyncSession,
    *,
    tenant_id: str,
    phone_e164: str | None,
) -> dict[str, Any]:
    """Resolve contact + latest lead + recent context for a phone number."""
    phone = normalize_phone(phone_e164)
    empty: dict[str, Any] = {
        "registered": False,
        "mobile": phone,
        "contact": None,
        "lead": None,
        "known": {},
        "missing": list(LEAD_DETAIL_KEYS),
        "recent_topics": [],
        "summary_for_agent": "New caller — no CRM match for this mobile.",
    }
    if not phone:
        empty["summary_for_agent"] = "No caller mobile available yet."
        return empty

    contact = await session.scalar(
        select(Contact).where(
            Contact.tenant_id == tenant_id,
            Contact.phone_e164 == phone,
        )
    )
    if contact is None:
        # Digits-only fallback (same national number, different + prefix storage)
        digits = "".join(ch for ch in phone if ch.isdigit())
        if len(digits) >= 10:
            contact = await session.scalar(
                select(Contact).where(
                    Contact.tenant_id == tenant_id,
                    Contact.phone_e164.ilike(f"%{digits[-10:]}"),
                )
            )

    if contact is None:
        return empty

    lead = await session.scalar(
        select(Lead)
        .where(
            Lead.tenant_id == tenant_id,
            Lead.contact_id == contact.id,
        )
        .order_by(Lead.updated_at.desc())
        .limit(1)
    )

    known: dict[str, str] = {}
    meta = dict(lead.metadata_json or {}) if lead else {}
    contact_meta = dict(contact.metadata_json or {})

    if contact.full_name:
        known["full_name"] = contact.full_name
    if contact.phone_e164:
        known["mobile"] = contact.phone_e164
    if contact.email:
        known["email"] = contact.email
    for key in LEAD_DETAIL_KEYS:
        if key in known:
            continue
        value = _clean(meta.get(key)) or _clean(contact_meta.get(key))
        if value:
            known[key] = value

    missing = [k for k in LEAD_DETAIL_KEYS if k not in known]

    recent_topics: list[str] = []
    activities = (
        await session.scalars(
            select(CrmActivity)
            .where(
                CrmActivity.tenant_id == tenant_id,
                CrmActivity.contact_id == contact.id,
            )
            .order_by(CrmActivity.occurred_at.desc())
            .limit(5)
        )
    ).all()
    for act in activities:
        bit = _clean(act.subject) or _clean(act.body)
        if bit:
            recent_topics.append(bit[:160])

    # Recent voice summaries for this phone
    calls = (
        await session.scalars(
            select(VoiceCall)
            .where(
                VoiceCall.tenant_id == tenant_id,
                or_(
                    VoiceCall.from_e164 == phone,
                    VoiceCall.to_e164 == phone,
                ),
            )
            .order_by(VoiceCall.started_at.desc())
            .limit(3)
        )
    ).all()
    for call in calls:
        if call.summary:
            recent_topics.append(str(call.summary)[:160])
        else:
            first_user = await session.scalar(
                select(VoiceMessage)
                .where(
                    VoiceMessage.call_id == call.id,
                    VoiceMessage.role == "user",
                )
                .order_by(VoiceMessage.created_at.asc())
                .limit(1)
            )
            if first_user and first_user.text:
                recent_topics.append(first_user.text[:160])

    # Dedupe topics
    seen: set[str] = set()
    topics: list[str] = []
    for t in recent_topics:
        key = t.lower()
        if key in seen:
            continue
        seen.add(key)
        topics.append(t)
        if len(topics) >= 5:
            break

    name = known.get("full_name") or "the customer"
    topic_line = "; ".join(topics[:2]) if topics else "a previous enquiry"
    missing_line = ", ".join(missing) if missing else "none"
    known_line = ", ".join(f"{k}={v}" for k, v in known.items())

    summary = (
        f"RETURNING CALLER. Name={name}. Mobile={phone}. "
        f"Known fields: {known_line or 'minimal'}. "
        f"Missing fields to collect: {missing_line}. "
        f"Prior context: {topic_line}. "
        "After language choice: warmly acknowledge they contacted us before, "
        "VALIDATE known name/email/mobile by reading back and getting yes, "
        "ask only missing fields one at a time with a short pause, "
        "then ask what they need now."
    )

    return {
        "registered": True,
        "mobile": phone,
        "contact": {
            "id": str(contact.id),
            "full_name": contact.full_name,
            "phone_e164": contact.phone_e164,
            "email": contact.email,
            "lifecycle_status": contact.lifecycle_status,
        },
        "lead": {
            "id": str(lead.id),
            "title": lead.title,
            "status": lead.status,
            "source": lead.source,
        }
        if lead
        else None,
        "known": known,
        "missing": missing,
        "recent_topics": topics,
        "summary_for_agent": summary,
    }


def enrich_instructions_with_caller(
    instructions: str | None,
    profile: dict[str, Any],
) -> str:
    base = (instructions or "").strip()
    block = (
        "\n\n[CALLER_CONTEXT — use after language is confirmed; do not read this block aloud]\n"
        f"{profile.get('summary_for_agent')}\n"
        f"registered={profile.get('registered')} "
        f"known={profile.get('known')} missing={profile.get('missing')} "
        f"topics={profile.get('recent_topics')}\n"
    )
    if "[CALLER_CONTEXT" in base:
        return base
    return f"{base}{block}"


def greeting_followup_hint(profile: dict[str, Any]) -> str:
    """Extra instruction for the turn after language confirmation."""
    if not profile.get("registered"):
        return (
            "After language is chosen and briefly confirmed, collect and VALIDATE core details: "
            "name (read back), mobile (read digits back), email (spell back) — get yes each time. "
            "Then ask scheme, sector, industry, age, city, state, country, pincode one or two at a time. "
            "Pause briefly between questions. Call create_lead only after name+mobile are confirmed."
        )
    known = profile.get("known") or {}
    name = known.get("full_name") or "ji"
    topics = profile.get("recent_topics") or []
    topic = topics[0] if topics else "a previous enquiry"
    missing = profile.get("missing") or []
    return (
        f"After language is chosen, speak warmly like a human: pause briefly, then say you can see "
        f"{name} contacted us earlier about '{topic[:80]}'. VALIDATE known name/email/mobile "
        f"by reading back and getting yes. Ask only missing fields one-by-one with short pauses "
        f"(missing: {', '.join(missing) or 'none'}), then ask what they need today. "
        "Call create_lead to refresh the record only after core details are confirmed."
    )
