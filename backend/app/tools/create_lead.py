"""Realtime tool: create_lead — capture caller/callee details into native CRM."""

from __future__ import annotations

import logging
import re
import time
from typing import Any
from uuid import UUID

from sqlalchemy import select

from app.config import Settings, get_settings
from app.crm.service import append_activity, normalize_phone, resolve_or_create_contact
from app.db.models.lead import Lead
from app.db.models.voice_call import VoiceCall
from app.db.session import AsyncSessionLocal
from app.developer.webhooks import dispatch_event
from app.integrations.crm_client import notify_lead_created

logger = logging.getLogger(__name__)

_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
# Latin + common European accents + Devanagari (Hindi ASR names like दीपक शर्मा)
_NAME_RE = re.compile(
    r"^[A-Za-zÀ-ÖØ-öø-ÿ\u0900-\u097F.\'\-\s]{2,80}$"
)


def _valid_name(value: str | None) -> bool:
    if not value:
        return False
    if len(value) < 2 or len(value) > 80:
        return False
    # Allow Latin + Devanagari letters / spaces / name punctuation; reject digits
    if not _NAME_RE.match(value):
        return False
    if any(ch.isdigit() for ch in value):
        return False
    return any(ch.isalpha() or ("\u0900" <= ch <= "\u097F") for ch in value)


def _valid_email(value: str | None) -> bool:
    if not value:
        return False
    return bool(_EMAIL_RE.match(value)) and " " not in value


def _valid_mobile(value: str | None) -> bool:
    if not value:
        return False
    digits = "".join(ch for ch in value if ch.isdigit())
    # India mobiles often 10 digits or 12 with country code 91
    if len(digits) == 10 and digits[0] in "6789":
        return True
    if len(digits) == 12 and digits.startswith("91") and digits[2] in "6789":
        return True
    if len(digits) >= 10 and len(digits) <= 15:
        return True
    return False


TOOL_SCHEMA: dict[str, Any] = {
    "type": "function",
    "name": "create_lead",
    "description": (
        "IID registration: AFTER caller confirms name → mobile → email aloud, "
        "save Contact+Lead in BizVoice CRM (Voice / IID AI Agent source). "
        "Requires full_name + mobile; email preferred. "
        "Call lookup_caller first when possible. "
        "Optional: scheme_details, notes (business purpose). "
        "Later corrections/purpose → update_lead. Never claim success without ok."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "full_name": {
                "type": "string",
                "description": "Customer's full name (already confirmed aloud)",
            },
            "mobile": {
                "type": "string",
                "description": (
                    "Confirmed mobile in E.164 if possible (e.g. +9198…). "
                    "Must be a real phone number the caller verified."
                ),
            },
            "email": {
                "type": "string",
                "description": (
                    "Confirmed email address (valid format, read back aloud)"
                ),
            },
            "purpose": {
                "type": "string",
                "description": "Why the customer called / their requirement in their words",
            },
            "scheme_details": {
                "type": "string",
                "description": "Scheme / product / plan they are interested in",
            },
            "sector": {
                "type": "string",
                "description": "Business sector",
            },
            "industry": {
                "type": "string",
                "description": "Industry",
            },
            "age": {
                "type": "string",
                "description": "Age or age range",
            },
            "city": {"type": "string", "description": "City"},
            "state": {"type": "string", "description": "State / province"},
            "country": {"type": "string", "description": "Country"},
            "pincode": {
                "type": "string",
                "description": "Postal / PIN code",
            },
            "notes": {
                "type": "string",
                "description": "Any extra notes from the conversation",
            },
        },
        "required": ["full_name", "mobile"],
    },
}


def _clean(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


async def run_create_lead(
    *,
    tenant_id: str,
    arguments: dict[str, Any],
    call_row_id: UUID | None = None,
    provider_call_id: str | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    cfg = settings or get_settings()
    started = time.perf_counter()

    full_name = _clean(arguments.get("full_name"))
    mobile_raw = _clean(arguments.get("mobile"))
    mobile = normalize_phone(mobile_raw)
    email = _clean(arguments.get("email"))
    if email:
        email = email.lower()

    details = {
        "purpose": _clean(arguments.get("purpose")),
        "scheme_details": _clean(arguments.get("scheme_details")),
        "sector": _clean(arguments.get("sector")),
        "industry": _clean(arguments.get("industry")),
        "age": _clean(arguments.get("age")),
        "city": _clean(arguments.get("city")),
        "state": _clean(arguments.get("state")),
        "country": _clean(arguments.get("country")),
        "pincode": _clean(arguments.get("pincode")),
        "notes": _clean(arguments.get("notes")),
    }

    if not full_name:
        return {"ok": False, "error": "full_name is required"}
    if not _valid_name(full_name):
        return {
            "ok": False,
            "error": "full_name looks invalid — ask again and confirm aloud",
        }
    if not mobile:
        return {"ok": False, "error": "mobile is required"}
    if not _valid_mobile(mobile):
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

        direction = (call.direction if call else "inbound") or "inbound"
        source = f"voice_{direction}"

        contact = await resolve_or_create_contact(
            session,
            tenant_id=tenant_id,
            phone_e164=mobile,
            email=email,
            full_name=full_name,
            source=source,
        )
        if contact is None:
            return {"ok": False, "error": "Could not create contact"}

        contact_meta = dict(contact.metadata_json or {})
        for key, value in details.items():
            if value:
                contact_meta[key] = value
        contact.metadata_json = contact_meta or None
        if full_name:
            contact.full_name = full_name
        if email and not contact.email:
            contact.email = email

        lead_meta: dict[str, Any] = {
            "full_name": full_name,
            "mobile": mobile,
            "email": email,
            **{k: v for k, v in details.items() if v},
            "direction": direction,
            "voice_call_id": str(call.id) if call else None,
            "provider_call_id": (
                call.provider_call_id if call else provider_call_id
            ),
            "from_e164": call.from_e164 if call else None,
            "to_e164": call.to_e164 if call else None,
        }

        # Prefer updating an existing lead linked to this call.
        existing: Lead | None = None
        if call and isinstance(call.metadata_json, dict):
            prior = call.metadata_json.get("lead_id")
            if prior:
                try:
                    existing = await session.get(Lead, UUID(str(prior)))
                except Exception:
                    existing = None
                if existing is not None and existing.tenant_id != tenant_id:
                    existing = None

        if existing is None:
            existing = await session.scalar(
                select(Lead)
                .where(
                    Lead.tenant_id == tenant_id,
                    Lead.contact_id == contact.id,
                    Lead.status == "new",
                )
                .order_by(Lead.created_at.desc())
                .limit(1)
            )

        if existing is not None:
            lead = existing
            lead.title = full_name[:255]
            lead.contact_id = contact.id
            lead.source = source
            merged = dict(lead.metadata_json or {})
            merged.update({k: v for k, v in lead_meta.items() if v is not None})
            lead.metadata_json = merged
        else:
            lead = Lead(
                tenant_id=tenant_id,
                title=full_name[:255],
                contact_id=contact.id,
                status="new",
                source=source,
                metadata_json=lead_meta,
            )
            session.add(lead)
            await session.flush()

        if call is not None:
            meta = dict(call.metadata_json or {})
            meta["lead_id"] = str(lead.id)
            meta["contact_id"] = str(contact.id)
            call.metadata_json = meta

        await append_activity(
            session,
            tenant_id=tenant_id,
            contact_id=contact.id,
            activity_type="lead_created",
            subject=f"Lead captured ({direction})",
            body=(
                f"{full_name} · {mobile}"
                + (f" · {details['scheme_details']}" if details.get("scheme_details") else "")
            ),
            source_type="voice_call",
            source_id=str(call.id) if call else None,
            metadata={
                "lead_id": str(lead.id),
                "direction": direction,
                **{k: v for k, v in details.items() if v},
            },
        )
        await session.commit()
        await session.refresh(lead)
        await session.refresh(contact)

        payload = {
            "tenant_id": tenant_id,
            "lead_id": str(lead.id),
            "contact_id": str(contact.id),
            "title": lead.title,
            "status": lead.status,
            "source": lead.source,
            "direction": direction,
            "full_name": full_name,
            "mobile": mobile,
            "email": email,
            "scheme_details": details.get("scheme_details"),
            "sector": details.get("sector"),
            "industry": details.get("industry"),
            "age": details.get("age"),
            "city": details.get("city"),
            "state": details.get("state"),
            "country": details.get("country"),
            "pincode": details.get("pincode"),
            "notes": details.get("notes"),
            "voice_call_id": str(call.id) if call else None,
            "provider_call_id": call.provider_call_id if call else provider_call_id,
            "from_e164": call.from_e164 if call else None,
            "to_e164": call.to_e164 if call else None,
            "metadata": lead.metadata_json or {},
        }

        try:
            await dispatch_event(
                session,
                settings=cfg,
                tenant_id=tenant_id,
                event_type="lead.created",
                payload=payload,
            )
            await session.commit()
        except Exception:
            logger.exception("lead.created developer webhook failed lead=%s", lead.id)

    await notify_lead_created(cfg, tenant_id=tenant_id, payload=payload)

    latency_ms = int((time.perf_counter() - started) * 1000)
    logger.info(
        "tool=create_lead tenant=%s lead=%s latency_ms=%s",
        tenant_id,
        payload.get("lead_id"),
        latency_ms,
    )
    return {
        "ok": True,
        "lead_id": payload["lead_id"],
        "contact_id": payload["contact_id"],
        "message": "Lead saved. Thank the customer briefly and continue helping.",
    }
