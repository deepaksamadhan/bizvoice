"""Conversation resolve + history helpers (tenant-scoped).

M1 tenant filters are not a substitute for M2 authentication / authorization.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Tenant, WhatsAppAccount, WhatsAppConversation, WhatsAppMessage
from app.db.tenant_scope import (
    TenantRequiredError,
    apply_tenant_filter,
    get_for_tenant,
    require_tenant_id,
)


class AmbiguousWhatsAppAccountError(RuntimeError):
    """Raised when inbound phone_number_id matches more than one active account."""


async def resolve_inbound_whatsapp_account(
    session: AsyncSession,
    *,
    phone_number_id: str | None,
) -> WhatsAppAccount | None:
    """Inbound webhook routing only: discover account (and thus tenant) by phone_number_id.

    Uniqueness assumption: ``whatsapp_accounts.phone_number_id`` has a UNIQUE
    index (0001_baseline / ORM). This function still fail-closes if more than
    one *active* row matches (defense in depth).

    Do not use this for normal tenant-scoped reads — use ``resolve_account``.
    """
    if not phone_number_id:
        return None
    rows = (
        await session.scalars(
            select(WhatsAppAccount)
            .where(
                WhatsAppAccount.phone_number_id == phone_number_id,
                WhatsAppAccount.is_active.is_(True),
            )
            .limit(2)
        )
    ).all()
    if len(rows) > 1:
        raise AmbiguousWhatsAppAccountError(
            f"Multiple active WhatsApp accounts for phone_number_id={phone_number_id!r}; "
            "refusing inbound routing (expected unique phone_number_id)."
        )
    return rows[0] if rows else None


async def resolve_account(
    session: AsyncSession,
    *,
    phone_number_id: str | None,
    tenant_id: str,
) -> WhatsAppAccount | None:
    """Resolve an active WhatsApp account within a tenant (fail closed)."""
    tid = require_tenant_id(tenant_id)
    if not phone_number_id:
        return None
    stmt = apply_tenant_filter(
        select(WhatsAppAccount).where(
            WhatsAppAccount.phone_number_id == phone_number_id,
            WhatsAppAccount.is_active.is_(True),
        ),
        WhatsAppAccount,
        tid,
    )
    return await session.scalar(stmt)


async def get_or_create_conversation(
    session: AsyncSession,
    *,
    tenant_id: str,
    account_id,
    customer_phone: str,
    contact_name: str | None,
) -> WhatsAppConversation:
    tid = require_tenant_id(tenant_id)
    stmt = apply_tenant_filter(
        select(WhatsAppConversation).where(
            WhatsAppConversation.account_id == account_id,
            WhatsAppConversation.customer_phone == customer_phone,
        ),
        WhatsAppConversation,
        tid,
    )
    row = await session.scalar(stmt)
    if row:
        if contact_name and contact_name != row.contact_name:
            row.contact_name = contact_name
        row.last_message_at = datetime.now(timezone.utc)
        row.status = "open"
        return row

    row = WhatsAppConversation(
        tenant_id=tid,
        account_id=account_id,
        customer_phone=customer_phone,
        contact_name=contact_name,
        status="open",
        last_message_at=datetime.now(timezone.utc),
    )
    session.add(row)
    await session.flush()
    return row


async def recent_history(
    session: AsyncSession,
    *,
    tenant_id: str,
    conversation_id,
    limit: int = 10,
) -> list[dict[str, str]]:
    tid = require_tenant_id(tenant_id)
    conversation = await get_for_tenant(
        session, WhatsAppConversation, conversation_id, tid
    )
    if conversation is None:
        return []

    stmt = apply_tenant_filter(
        select(WhatsAppMessage)
        .where(WhatsAppMessage.conversation_id == conversation_id)
        .order_by(WhatsAppMessage.created_at.desc())
        .limit(limit),
        WhatsAppMessage,
        tid,
    )
    rows = (await session.scalars(stmt)).all()
    history: list[dict[str, str]] = []
    for row in reversed(rows):
        if not row.body:
            continue
        role = "user" if row.direction == "inbound" else "assistant"
        history.append({"role": role, "content": row.body})
    return history


async def load_tenant(session: AsyncSession, tenant_id: str) -> Tenant | None:
    tid = require_tenant_id(tenant_id)
    return await session.get(Tenant, tid)


__all__ = [
    "AmbiguousWhatsAppAccountError",
    "TenantRequiredError",
    "get_or_create_conversation",
    "load_tenant",
    "recent_history",
    "resolve_account",
    "resolve_inbound_whatsapp_account",
]
