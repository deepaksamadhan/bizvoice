"""WhatsApp Cloud API routes (send messages) — M2.5 secure sending."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import AuthContext, get_auth_context
from app.auth.rbac import require_permission
from app.bizchat.conversations import get_or_create_conversation
from app.config import Settings, get_settings
from app.conversations.adapters import sync_whatsapp_message
from app.db.models import Tenant, WhatsAppAccount, WhatsAppMessage
from app.deps import get_db
from app.integrations.whatsapp_client import (
    WhatsAppAPIError,
    WhatsAppConfigError,
    list_message_templates,
    send_template_message,
    send_text_message,
)
from app.integrations.whatsapp_credentials import resolve_tenant_whatsapp_credentials
from app.integrations.whatsapp_redact import public_send_result, sanitize_meta_error_detail
from app.security.rate_limit import enforce_rate_limit

router = APIRouter(prefix="/v1/whatsapp", tags=["whatsapp"])


def _digits(value: str) -> str:
    return "".join(ch for ch in value if ch.isdigit())


async def _require_whatsapp_enabled(db: AsyncSession, tenant_id: str) -> Tenant:
    tenant = await db.get(Tenant, tenant_id)
    if tenant is None or tenant.status != "active":
        raise HTTPException(status_code=403, detail="Tenant access denied")
    if not tenant.whatsapp_enabled:
        raise HTTPException(status_code=403, detail="WhatsApp is disabled for this tenant")
    return tenant


class SendMessageRequest(BaseModel):
    """
    Unified send endpoint.
    type=template → uses template_name / language_code
    type=text → uses body (24h customer-care window)
    """

    type: Literal["template", "text"] = "template"
    to: str
    template_name: str = "hello_world"
    language_code: str = "en_US"
    components: list[dict[str, Any]] | None = None
    body: str | None = None


@router.get("/templates")
async def list_whatsapp_templates(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """List Meta message templates for the tenant's WhatsApp Business Account."""
    await require_permission(ctx, db, "whatsapp.read")
    await _require_whatsapp_enabled(db, ctx.tenant_id)
    creds = await resolve_tenant_whatsapp_credentials(
        db, tenant_id=ctx.tenant_id, settings=settings
    )
    account = await db.get(WhatsAppAccount, creds.account_id)
    waba = (
        (account.business_account_id if account else None)
        or settings.whatsapp_business_account_id
        or ""
    ).strip()
    if not waba:
        raise HTTPException(
            status_code=503,
            detail="WhatsApp business_account_id is not configured for this tenant",
        )
    try:
        raw = await list_message_templates(
            settings,
            business_account_id=waba,
            access_token=creds.access_token,
        )
    except WhatsAppConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except WhatsAppAPIError as exc:
        status = 502 if exc.status_code in {401, 403} else exc.status_code
        raise HTTPException(
            status_code=status, detail=sanitize_meta_error_detail(exc.body)
        ) from exc

    items = []
    for row in raw.get("data") or []:
        items.append(
            {
                "name": row.get("name"),
                "language": row.get("language"),
                "status": row.get("status"),
                "category": row.get("category"),
                "id": row.get("id"),
            }
        )
    return {"items": items, "whatsapp_business_account_id": waba}


@router.post("/messages")
async def send_whatsapp_message(
    payload: SendMessageRequest,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    enforce_rate_limit(
        request,
        bucket="whatsapp.send",
        limit=max(1, settings.rate_limit_whatsapp_per_minute),
        window_sec=60.0,
    )
    try:
        await require_permission(ctx, db, "whatsapp.send")
        await _require_whatsapp_enabled(db, ctx.tenant_id)
        creds = await resolve_tenant_whatsapp_credentials(
            db, tenant_id=ctx.tenant_id, settings=settings
        )
        if payload.type == "template":
            result = await send_template_message(
                settings,
                to=payload.to,
                template_name=payload.template_name,
                language_code=payload.language_code,
                components=payload.components,
                access_token=creds.access_token,
                phone_number_id=creds.phone_number_id,
            )
            body_text = f"[template:{payload.template_name}/{payload.language_code}]"
            message_type = "template"
        else:
            if not payload.body:
                raise HTTPException(
                    status_code=422, detail="body is required for type=text"
                )
            result = await send_text_message(
                settings,
                to=payload.to,
                body=payload.body,
                access_token=creds.access_token,
                phone_number_id=creds.phone_number_id,
            )
            body_text = payload.body
            message_type = "text"
    except WhatsAppConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except WhatsAppAPIError as exc:
        # Meta auth failures are 401; map to 502 so clients don't treat it as "logout".
        status = 502 if exc.status_code in {401, 403} else exc.status_code
        raise HTTPException(
            status_code=status, detail=sanitize_meta_error_detail(exc.body)
        ) from exc

    to_digits = _digits(payload.to)
    wa_message_id = (result.get("messages") or [{}])[0].get("id")
    account = await db.get(WhatsAppAccount, creds.account_id)
    from_phone = (
        (account.display_phone_number if account else None)
        or creds.phone_number_id
        or "unknown"
    )
    safe_result = public_send_result(result)

    conversation = await get_or_create_conversation(
        db,
        tenant_id=ctx.tenant_id,
        account_id=creds.account_id,
        customer_phone=to_digits,
        contact_name=None,
    )
    outbound = WhatsAppMessage(
        tenant_id=ctx.tenant_id,
        account_id=creds.account_id,
        conversation_id=conversation.id,
        direction="outbound",
        wa_message_id=wa_message_id,
        from_phone=_digits(from_phone) or from_phone,
        to_phone=to_digits,
        message_type=message_type,
        body=body_text,
        status="sent",
        phone_number_id=creds.phone_number_id,
        raw_payload={"prepared_by": "console_send", "result": safe_result},
    )
    db.add(outbound)
    await db.flush()
    await sync_whatsapp_message(
        db, wa_conversation=conversation, wa_message=outbound
    )
    await db.commit()
    await db.refresh(outbound)
    await db.refresh(conversation)

    return {
        "ok": True,
        "provider": "meta_whatsapp",
        "tenant_id": ctx.tenant_id,
        "whatsapp_account_id": str(creds.account_id),
        "credential_source": creds.source,
        "conversation_id": str(conversation.id),
        "message_id": str(outbound.id),
        "result": safe_result,
    }
