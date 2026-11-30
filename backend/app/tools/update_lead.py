"""Realtime tool: update_lead — patch existing lead/contact from voice instructions."""

from __future__ import annotations

import logging
import re
import time
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm.attributes import flag_modified

from app.config import Settings, get_settings
from app.crm.service import append_activity, normalize_phone
from app.db.models.contact import Contact
from app.db.models.lead import Lead
from app.db.models.voice_call import VoiceCall
from app.db.session import AsyncSessionLocal
from app.developer.webhooks import dispatch_event

logger = logging.getLogger(__name__)

_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
_NAME_RE = re.compile(r"^[A-Za-zÀ-ÖØ-öø-ÿ.\'\-\s]{2,80}$")

_DETAIL_KEYS = (
    "purpose",
    "scheme_details",
    "sector",
    "industry",
    "age",
    "city",
    "state",
    "country",
    "pincode",
    "notes",
)


def _clean(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _valid_name(value: str | None) -> bool:
    if not value:
        return False
    if len(value) < 2 or len(value) > 80:
        return False
    if not _NAME_RE.match(value):
        return False
    return any(ch.isalpha() for ch in value)


def _valid_email(value: str | None) -> bool:
    if not value:
        return False
    return bool(_EMAIL_RE.match(value)) and " " not in value


def _valid_mobile(value: str | None) -> bool:
    if not value:
        return False
    digits = "".join(ch for ch in value if ch.isdigit())
    if len(digits) == 10 and digits[0] in "6789":
        return True
    if len(digits) == 12 and digits.startswith("91") and digits[2] in "6789":
        return True
    if 10 <= len(digits) <= 15:
        return True
    return False


TOOL_SCHEMA: dict[str, Any] = {
    "type": "function",
    "name": "update_lead",
    "description": (
        "Update an existing lead/contact when the caller corrects or adds details "
        "(name, mobile, email, scheme, address, notes, etc.). "
        "Use after create_lead or when lookup_caller found a registered caller. "
        "Pass only fields that changed; omit unchanged ones."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "lead_id": {
                "type": "string",
                "description": "Existing lead UUID if known (from create_lead / lookup)",
            },
            "full_name": {
                "type": "string",
                "description": "Corrected full name",
            },
            "mobile": {
                "type": "string",
                "description": "Corrected mobile (E.164 preferred)",
            },
            "email": {
                "type": "string",
                "description": "Corrected email",
            },
            "purpose": {
                "type": "string",
                "description": "Why the customer called / their requirement in their words",
            },
            "scheme_details": {
                "type": "string",
                "description": "Scheme / product / plan",
            },
            "sector": {"type": "string", "description": "Business sector"},
            "industry": {"type": "string", "description": "Industry"},
            "age": {"type": "string", "description": "Age or age range"},
            "city": {"type": "string", "description": "City"},
            "state": {"type": "string", "description": "State / province"},
            "country": {"type": "string", "description": "Country"},
            "pincode": {"type": "string", "description": "Postal / PIN code"},
            "notes": {
                "type": "string",
                "description": "Extra notes or corrections from this turn",
            },
        },
        "required": [],
    },
}


async def run_update_lead(
    *,
    tenant_id: str,
    arguments: dict[str, Any],
    call_row_id: UUID | None = None,
    provider_call_id: str | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    cfg = settings or get_settings()
    started = time.perf_counter()

    lead_id_raw = _clean(arguments.get("lead_id"))
    full_name = _clean(arguments.get("full_name"))
    mobile_raw = _clean(arguments.get("mobile"))
    mobile = normalize_phone(mobile_raw) if mobile_raw else None
    email = _clean(arguments.get("email"))
    if email:
        email = email.lower()

    details = {k: _clean(arguments.get(k)) for k in _DETAIL_KEYS}
    has_any = bool(
        full_name
        or mobile
        or email
        or any(details.values())
    )
    if not has_any:
        return {
            "ok": False,
            "error": "Pass at least one field to update (name, mobile, email, or details)",
        }

    if full_name and not _valid_name(full_name):
        return {
            "ok": False,
            "error": "full_name looks invalid — ask again and confirm aloud",
        }
    if mobile and not _valid_mobile(mobile):
        return {
            "ok": False,
            "error": "mobile looks invalid — ask for a 10-digit Indian mobile and confirm",
        }
    if email and not _valid_email(email):
        return {
            "ok": False,
            "error": "email looks invalid — ask again and spell-check with the caller",
        }

    async with AsyncSessionLocal() as session:
        call: VoiceCall | None = None
        if call_row_id:
            call = await session.get(VoiceCall, call_row_id)
            if call is not None and call.tenant_id != tenant_id:
                call = None
        if call is None and provider_call_id:
            call = await session.scalar(
                select(VoiceCall).where(
                    VoiceCall.tenant_id == tenant_id,
                    VoiceCall.provider_call_id == provider_call_id,
                )
            )

        lead: Lead | None = None
        if lead_id_raw:
            try:
                lead = await session.get(Lead, UUID(lead_id_raw))
            except Exception:
                lead = None
            if lead is not None and lead.tenant_id != tenant_id:
                lead = None

        if lead is None and call and isinstance(call.metadata_json, dict):
            prior = call.metadata_json.get("lead_id")
            if prior:
                try:
                    lead = await session.get(Lead, UUID(str(prior)))
                except Exception:
                    lead = None
                if lead is not None and lead.tenant_id != tenant_id:
                    lead = None

        contact: Contact | None = None
        if lead and lead.contact_id:
            contact = await session.get(Contact, lead.contact_id)
            if contact is not None and contact.tenant_id != tenant_id:
                contact = None

        if lead is None and mobile:
            contact = await session.scalar(
                select(Contact)
                .where(
                    Contact.tenant_id == tenant_id,
                    Contact.phone_e164 == mobile,
                )
                .limit(1)
            )
            if contact is not None:
                lead = await session.scalar(
                    select(Lead)
                    .where(
                        Lead.tenant_id == tenant_id,
                        Lead.contact_id == contact.id,
                    )
                    .order_by(Lead.created_at.desc())
                    .limit(1)
                )

        if lead is None and call and isinstance(call.metadata_json, dict):
            cid = call.metadata_json.get("contact_id")
            if cid:
                try:
                    contact = await session.get(Contact, UUID(str(cid)))
                except Exception:
                    contact = None
                if contact is not None and contact.tenant_id != tenant_id:
                    contact = None
                if contact is not None:
                    lead = await session.scalar(
                        select(Lead)
                        .where(
                            Lead.tenant_id == tenant_id,
                            Lead.contact_id == contact.id,
                        )
                        .order_by(Lead.created_at.desc())
                        .limit(1)
                    )

        if lead is None:
            return {
                "ok": False,
                "error": (
                    "No existing lead found — call create_lead first, then update_lead "
                    "for corrections"
                ),
            }

        if contact is None and lead.contact_id:
            contact = await session.get(Contact, lead.contact_id)

        patch: dict[str, Any] = {}
        if full_name:
            patch["full_name"] = full_name
            lead.title = full_name[:255]
            if contact is not None:
                contact.full_name = full_name
        if mobile:
            patch["mobile"] = mobile
            if contact is not None:
                contact.phone_e164 = mobile
        if email:
            patch["email"] = email
            if contact is not None:
                contact.email = email
        for key, value in details.items():
            if value:
                patch[key] = value

        lead_meta = dict(lead.metadata_json or {})
        lead_meta.update(patch)
        lead.metadata_json = lead_meta
        flag_modified(lead, "metadata_json")

        if contact is not None:
            contact_meta = dict(contact.metadata_json or {})
            for key, value in details.items():
                if value:
                    contact_meta[key] = value
            contact.metadata_json = contact_meta or None
            flag_modified(contact, "metadata_json")

        if call is not None:
            meta = dict(call.metadata_json or {})
            meta["lead_id"] = str(lead.id)
            if contact is not None:
                meta["contact_id"] = str(contact.id)
            call.metadata_json = meta
            flag_modified(call, "metadata_json")

        if contact is not None:
            await append_activity(
                session,
                tenant_id=tenant_id,
                contact_id=contact.id,
                activity_type="lead_updated",
                subject="Lead updated on call",
                body=", ".join(f"{k}={v}" for k, v in patch.items()),
                source_type="voice_call",
                source_id=str(call.id) if call else None,
                metadata={"lead_id": str(lead.id), **patch},
            )
        await session.commit()
        await session.refresh(lead)

        payload = {
            "tenant_id": tenant_id,
            "lead_id": str(lead.id),
            "contact_id": str(contact.id) if contact else None,
            "updated_fields": list(patch.keys()),
            "patch": patch,
            "voice_call_id": str(call.id) if call else None,
            "provider_call_id": call.provider_call_id if call else provider_call_id,
            "metadata": lead.metadata_json or {},
        }

        try:
            await dispatch_event(
                session,
                settings=cfg,
                tenant_id=tenant_id,
                event_type="lead.updated",
                payload=payload,
            )
            await session.commit()
        except Exception:
            logger.exception("lead.updated developer webhook failed lead=%s", lead.id)

        elapsed_ms = int((time.perf_counter() - started) * 1000)
        logger.info(
            "update_lead ok lead=%s fields=%s ms=%s",
            lead.id,
            list(patch.keys()),
            elapsed_ms,
        )
        return {"ok": True, **payload}
