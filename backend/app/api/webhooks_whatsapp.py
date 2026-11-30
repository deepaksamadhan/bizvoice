"""
Meta WhatsApp Cloud API webhooks.

GET  /webhooks/whatsapp  — hub.verify_token challenge
POST /webhooks/whatsapp  — inbound messages + status events
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Header, HTTPException, Query, Request, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.agents.studio import resolve_channel_agent
from app.bizchat.conversations import (
    get_or_create_conversation,
    load_tenant,
    recent_history,
    resolve_inbound_whatsapp_account,
)
from app.bizchat.reply import prepare_bizchat_reply
from app.config import Settings, get_settings
from app.conversations.adapters import sync_whatsapp_message
from app.db.models import BusinessProfile, WhatsAppAccount, WhatsAppMessage
from app.db.session import AsyncSessionLocal
from app.integrations.crm_client import notify_whatsapp_message
from app.integrations.whatsapp_client import WhatsAppAPIError, send_text_message
from app.integrations.whatsapp_redact import redact_secrets
from app.security.credentials import CredentialsConfigError, unseal_secret

logger = logging.getLogger(__name__)
router = APIRouter(tags=["webhooks"])


def _dev_signature_skip_allowed(settings: Settings) -> bool:
    """Explicit skip is only honored in development/test envs."""
    if not settings.whatsapp_skip_signature_validation:
        return False
    env = (settings.app_env or "").strip().lower()
    if env in {"development", "dev", "test", "local"}:
        return True
    logger.error(
        "WHATSAPP_SKIP_SIGNATURE_VALIDATION ignored — app_env=%s is not development",
        settings.app_env,
    )
    return False


async def _collect_account_app_secrets(
    settings: Settings, phone_number_ids: set[str]
) -> list[str]:
    secrets: list[str] = []
    if not phone_number_ids:
        return secrets
    try:
        async with AsyncSessionLocal() as session:
            rows = (
                await session.scalars(
                    select(WhatsAppAccount).where(
                        WhatsAppAccount.phone_number_id.in_(list(phone_number_ids)),
                        WhatsAppAccount.is_active.is_(True),
                    )
                )
            ).all()
            for row in rows:
                if not row.app_secret:
                    continue
                try:
                    raw = (unseal_secret(row.app_secret, settings) or "").strip()
                except CredentialsConfigError:
                    continue
                if raw:
                    secrets.append(raw)
    except Exception:
        logger.exception("WhatsApp account app_secret lookup failed")
    return secrets


async def require_whatsapp_webhook_signature(
    settings: Settings, body: bytes, signature_header: str | None
) -> None:
    """Fail closed unless an explicit development skip is configured."""
    if _dev_signature_skip_allowed(settings):
        logger.warning(
            "WHATSAPP_SKIP_SIGNATURE_VALIDATION=true — webhook signature not verified"
        )
        return

    candidates: list[str] = []
    env_secret = (settings.whatsapp_app_secret or "").strip()
    if env_secret:
        candidates.append(env_secret)

    phone_ids: set[str] = set()
    try:
        payload = json.loads(body.decode("utf-8"))
        for item in _parse_inbound_messages(payload) + _parse_status_events(payload):
            pid = item.get("phone_number_id")
            if pid:
                phone_ids.add(str(pid))
        # status events may not include phone_number_id — also scan metadata
        if isinstance(payload, dict):
            for entry in payload.get("entry") or []:
                for change in entry.get("changes") or []:
                    meta = (change.get("value") or {}).get("metadata") or {}
                    if meta.get("phone_number_id"):
                        phone_ids.add(str(meta["phone_number_id"]))
    except Exception:
        phone_ids = set()

    candidates.extend(await _collect_account_app_secrets(settings, phone_ids))
    # de-dupe preserve order
    seen: set[str] = set()
    unique: list[str] = []
    for s in candidates:
        if s not in seen:
            seen.add(s)
            unique.append(s)

    if not unique:
        raise HTTPException(
            status_code=503,
            detail="WHATSAPP_APP_SECRET is not configured",
        )
    for secret in unique:
        if _verify_meta_signature(secret, body, signature_header):
            return
    raise HTTPException(status_code=403, detail="Invalid X-Hub-Signature-256")


def _extract_text_body(message: dict[str, Any]) -> str | None:
    msg_type = message.get("type") or "unknown"
    if msg_type == "text":
        return ((message.get("text") or {}).get("body") or "").strip() or None
    if msg_type == "button":
        return ((message.get("button") or {}).get("text") or "").strip() or None
    if msg_type == "interactive":
        interactive = message.get("interactive") or {}
        for key in ("button_reply", "list_reply"):
            reply = interactive.get(key) or {}
            if reply.get("title"):
                return str(reply["title"]).strip()
    return f"[{msg_type} message]"


def _parse_inbound_messages(payload: dict[str, Any]) -> list[dict[str, Any]]:
    parsed: list[dict[str, Any]] = []
    if payload.get("object") != "whatsapp_business_account":
        return parsed

    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            if change.get("field") != "messages":
                continue
            value = change.get("value") or {}
            metadata = value.get("metadata") or {}
            contacts = {c.get("wa_id"): c for c in (value.get("contacts") or []) if c.get("wa_id")}

            for message in value.get("messages") or []:
                from_phone = str(message.get("from") or "")
                contact = contacts.get(from_phone) or {}
                profile = contact.get("profile") or {}
                parsed.append(
                    {
                        "wa_message_id": message.get("id"),
                        "from_phone": from_phone,
                        "to_phone": metadata.get("display_phone_number"),
                        "phone_number_id": metadata.get("phone_number_id"),
                        "contact_name": profile.get("name"),
                        "message_type": message.get("type") or "unknown",
                        "body": _extract_text_body(message),
                        "raw": message,
                    }
                )
    return parsed


def _parse_status_events(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Meta delivery/read/failed status webhooks (same field=messages)."""
    parsed: list[dict[str, Any]] = []
    if payload.get("object") != "whatsapp_business_account":
        return parsed
    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            if change.get("field") != "messages":
                continue
            value = change.get("value") or {}
            for status in value.get("statuses") or []:
                parsed.append(
                    {
                        "wa_message_id": status.get("id"),
                        "status": status.get("status"),
                        "recipient_id": status.get("recipient_id"),
                        "timestamp": status.get("timestamp"),
                        "errors": status.get("errors"),
                        "raw": status,
                    }
                )
    return parsed


async def _apply_status_update(item: dict[str, Any]) -> None:
    wa_id = item.get("wa_message_id")
    status = (item.get("status") or "").strip().lower()
    if not wa_id or not status:
        return
    # Map Meta statuses onto our message.status column.
    allowed = {"sent", "delivered", "read", "failed"}
    if status not in allowed:
        return
    async with AsyncSessionLocal() as session:
        row = await session.scalar(
            select(WhatsAppMessage).where(WhatsAppMessage.wa_message_id == wa_id)
        )
        if row is None:
            return
        # Don't regress: read > delivered > sent; failed always wins.
        rank = {"sent": 1, "delivered": 2, "read": 3, "failed": 4}
        current = (row.status or "").lower()
        if current in rank and rank[current] > rank[status] and status != "failed":
            return
        row.status = status
        payload = dict(row.raw_payload or {})
        payload["last_status_webhook"] = item.get("raw")
        if item.get("errors"):
            payload["status_errors"] = item.get("errors")
        row.raw_payload = payload
        await session.commit()
        logger.info("WhatsApp status updated wa_message_id=%s status=%s", wa_id, status)


def _verify_meta_signature(app_secret: str, body: bytes, signature_header: str | None) -> bool:
    if not signature_header or not signature_header.startswith("sha256="):
        return False
    expected = signature_header.removeprefix("sha256=")
    digest = hmac.new(app_secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(digest, expected)


async def _verify_token_accepted(settings: Settings, token: str) -> bool:
    expected = (settings.whatsapp_verify_token or "").strip()
    if expected and token == expected:
        return True
    try:
        async with AsyncSessionLocal() as session:
            rows = (
                await session.scalars(
                    select(WhatsAppAccount).where(
                        WhatsAppAccount.is_active.is_(True),
                        WhatsAppAccount.verify_token.is_not(None),
                    )
                )
            ).all()
            for row in rows:
                try:
                    raw = (unseal_secret(row.verify_token, settings) or "").strip()
                except CredentialsConfigError:
                    continue
                if raw and raw == token:
                    return True
    except Exception:
        logger.exception("WhatsApp verify token account lookup failed")
    return False


@router.get("/webhooks/whatsapp")
async def whatsapp_verify(
    hub_mode: str | None = Query(default=None, alias="hub.mode"),
    hub_verify_token: str | None = Query(default=None, alias="hub.verify_token"),
    hub_challenge: str | None = Query(default=None, alias="hub.challenge"),
):
    settings = get_settings()
    if hub_mode == "subscribe" and hub_verify_token and hub_challenge:
        env_set = bool((settings.whatsapp_verify_token or "").strip())
        ok = await _verify_token_accepted(settings, hub_verify_token)
        if ok:
            return Response(content=hub_challenge, media_type="text/plain")
        if not env_set:
            # Still allow account-only tokens; if none matched, 403 below
            any_acct = None
            try:
                async with AsyncSessionLocal() as session:
                    any_acct = await session.scalar(
                        select(WhatsAppAccount.id).where(
                            WhatsAppAccount.verify_token.is_not(None)
                        )
                    )
            except Exception:
                logger.exception("WhatsApp verify account existence check failed")
            if any_acct is None:
                raise HTTPException(
                    status_code=503, detail="WHATSAPP_VERIFY_TOKEN is not configured"
                )
        raise HTTPException(status_code=403, detail="Invalid verify token")
    raise HTTPException(status_code=400, detail="Invalid verification request")


async def _process_inbound_message(item: dict[str, Any], settings: Settings) -> None:
    """Persist inbound → conversation → BizChat reply → optional send → CRM notify."""
    wa_id = item.get("wa_message_id")
    from_phone = item.get("from_phone") or ""
    body = item.get("body")
    phone_number_id = item.get("phone_number_id")

    access_token: str | None = None
    send_phone_number_id: str | None = phone_number_id
    reply_text = ""
    outbound_id = None
    tenant_id = settings.default_tenant_id
    conversation_id = None
    crm_webhook_url = None
    tenant_auto_reply: bool | None = None

    async with AsyncSessionLocal() as session:
        if wa_id:
            existing = await session.scalar(
                select(WhatsAppMessage).where(WhatsAppMessage.wa_message_id == wa_id)
            )
            if existing:
                logger.info("Duplicate WhatsApp message skipped wa_message_id=%s", wa_id)
                return

        account = await resolve_inbound_whatsapp_account(session, phone_number_id=phone_number_id)
        if account is None:
            # Fail closed: never attribute unknown phone_number_id to default tenant.
            logger.warning(
                "No WhatsAppAccount for phone_number_id=%s — drop inbound message",
                phone_number_id,
            )
            return

        tenant_id = account.tenant_id
        try:
            access_token = (unseal_secret(account.access_token, settings) or "").strip() or None
        except CredentialsConfigError:
            logger.error(
                "Cannot decrypt WhatsApp access_token for tenant=%s — skip auto-reply creds",
                tenant_id,
            )
            access_token = None
        send_phone_number_id = account.phone_number_id

        tenant = await load_tenant(session, tenant_id)
        if tenant and not tenant.whatsapp_enabled:
            logger.warning("WhatsApp disabled for tenant=%s — drop message", tenant_id)
            return
        if tenant:
            crm_webhook_url = tenant.crm_webhook_url

        conversation = await get_or_create_conversation(
            session,
            tenant_id=tenant_id,
            account_id=account.id,
            customer_phone=from_phone,
            contact_name=item.get("contact_name"),
        )
        conversation_id = conversation.id

        inbound = WhatsAppMessage(
            tenant_id=tenant_id,
            account_id=account.id,
            conversation_id=conversation.id,
            direction="inbound",
            wa_message_id=wa_id,
            from_phone=from_phone,
            to_phone=item.get("to_phone"),
            contact_name=item.get("contact_name"),
            message_type=item.get("message_type") or "unknown",
            body=body,
            status="received",
            phone_number_id=phone_number_id,
            raw_payload=item.get("raw"),
        )
        session.add(inbound)
        try:
            await session.flush()
            await sync_whatsapp_message(
                session, wa_conversation=conversation, wa_message=inbound
            )
            await session.commit()
            await session.refresh(inbound)
        except IntegrityError:
            await session.rollback()
            logger.info("Integrity conflict on wa_message_id=%s — treat as duplicate", wa_id)
            return

        inbound_id = inbound.id
        history: list[dict[str, str]] = []
        if conversation:
            history = await recent_history(session, tenant_id=tenant_id, conversation_id=conversation.id, limit=10)

        # Prefer per-number agent, then published WhatsApp channel agent, then tenant fallback
        agent, version, tools = await resolve_channel_agent(
            session,
            tenant_id,
            "whatsapp",
            preferred_agent_id=account.agent_id,
        )
        system_prompt = None
        greeting = None
        execution_mode = "ai"
        config_json = None
        locale = None
        if version and (version.system_prompt or "").strip():
            system_prompt = version.system_prompt
        elif agent and (agent.system_prompt or "").strip():
            system_prompt = agent.system_prompt
        elif tenant:
            system_prompt = tenant.system_prompt

        if version and (version.greeting or "").strip():
            greeting = version.greeting
        elif agent and (agent.greeting or "").strip():
            greeting = agent.greeting
        elif tenant and (tenant.greeting or "").strip():
            greeting = tenant.greeting

        if version:
            execution_mode = version.execution_mode or "ai"
            config_json = version.config_json if isinstance(version.config_json, dict) else None
            locale = version.locale
        elif agent:
            execution_mode = getattr(agent, "execution_mode", None) or "ai"
            locale = getattr(agent, "locale", None)

        profile_row = await session.get(BusinessProfile, tenant_id)
        business_profile = None
        if profile_row is not None:
            business_profile = {
                "display_name": profile_row.display_name,
                "legal_name": profile_row.legal_name,
                "website": profile_row.website,
                "support_email": profile_row.support_email,
                "support_phone": profile_row.support_phone,
                "address": profile_row.address,
                "timezone": profile_row.timezone,
                "hours_json": profile_row.hours_json,
            }

        # Capture tenant auto-reply override before session closes
        tenant_auto_reply = (
            tenant.whatsapp_auto_reply if tenant is not None else None
        )

        reply_text = await prepare_bizchat_reply(
            settings,
            from_phone=from_phone,
            message_text=body or "",
            contact_name=item.get("contact_name"),
            system_prompt=system_prompt,
            greeting=greeting,
            history=history,
            execution_mode=execution_mode,
            config_json=config_json,
            tool_names=tools,
            tenant_id=tenant_id,
            agent_id=agent.id if agent else None,
            conversation_id=conversation.id if conversation else None,
            business_profile=business_profile,
            locale=locale,
            db=session,
        )

        outbound = WhatsAppMessage(
            tenant_id=tenant_id,
            account_id=account.id,
            conversation_id=conversation.id,
            direction="outbound",
            wa_message_id=None,
            from_phone=item.get("to_phone") or send_phone_number_id,
            to_phone=from_phone,
            contact_name=item.get("contact_name"),
            message_type="text",
            body=reply_text,
            status="prepared",
            phone_number_id=send_phone_number_id,
            reply_to_id=inbound_id,
            raw_payload={"prepared_by": "bizchat"},
        )
        session.add(outbound)
        await session.flush()
        await sync_whatsapp_message(
            session, wa_conversation=conversation, wa_message=outbound
        )
        await session.commit()
        await session.refresh(outbound)
        outbound_id = outbound.id
        logger.info(
            "BizChat reply prepared tenant=%s conversation=%s outbound_id=%s",
            tenant_id,
            conversation_id,
            outbound_id,
        )

    await notify_whatsapp_message(
        settings,
        tenant_id=tenant_id,
        customer_phone=from_phone,
        direction="inbound",
        body=body,
        conversation_id=str(conversation_id) if conversation_id else None,
        crm_webhook_url=crm_webhook_url,
    )

    auto_reply = (
        settings.whatsapp_auto_reply
        if tenant_auto_reply is None
        else bool(tenant_auto_reply)
    )
    if auto_reply and from_phone and reply_text and outbound_id:
        if not access_token:
            logger.warning(
                "BizChat auto-reply skipped — account has no access_token tenant=%s",
                tenant_id,
            )
        else:
            try:
                result = await send_text_message(
                    settings,
                    to=from_phone,
                    body=reply_text,
                    access_token=access_token,
                    phone_number_id=send_phone_number_id,
                )
                sent_id = (result.get("messages") or [{}])[0].get("id")
                async with AsyncSessionLocal() as session:
                    row = await session.get(WhatsAppMessage, outbound_id)
                    if row:
                        row.status = "sent"
                        row.wa_message_id = sent_id
                        await session.commit()
                logger.info("BizChat auto-reply sent to=%s wa_message_id=%s", from_phone, sent_id)
                await notify_whatsapp_message(
                    settings,
                    tenant_id=tenant_id,
                    customer_phone=from_phone,
                    direction="outbound",
                    body=reply_text,
                    conversation_id=str(conversation_id) if conversation_id else None,
                    crm_webhook_url=crm_webhook_url,
                )
            except WhatsAppAPIError as exc:
                logger.error(
                    "BizChat auto-reply failed to=%s status=%s body=%s",
                    from_phone,
                    exc.status_code,
                    redact_secrets(exc.body, max_len=200),
                )
                async with AsyncSessionLocal() as session:
                    row = await session.get(WhatsAppMessage, outbound_id)
                    if row:
                        row.status = "failed"
                        row.raw_payload = {
                            "prepared_by": "bizchat",
                            "error": redact_secrets(exc.body, max_len=300),
                        }
                        await session.commit()
            except Exception:
                logger.exception("BizChat auto-reply unexpected error to=%s", from_phone)


@router.post("/webhooks/whatsapp")
async def whatsapp_inbound(
    request: Request,
    background_tasks: BackgroundTasks,
    x_hub_signature_256: str | None = Header(default=None, alias="X-Hub-Signature-256"),
):
    settings = get_settings()
    body = await request.body()
    await require_whatsapp_webhook_signature(settings, body, x_hub_signature_256)

    try:
        payload = json.loads(body.decode("utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid JSON payload") from exc

    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="Webhook payload must be a JSON object")

    inbound_items = _parse_inbound_messages(payload)
    for item in inbound_items:
        background_tasks.add_task(_process_inbound_message, item, settings)

    status_items = _parse_status_events(payload)
    for item in status_items:
        background_tasks.add_task(_apply_status_update, item)

    return {
        "ok": True,
        "inbound_count": len(inbound_items),
        "status_count": len(status_items),
    }
