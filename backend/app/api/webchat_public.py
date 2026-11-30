"""Public website chat embed APIs (M12) — widget key + session token."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.deps import get_db
from app.security.rate_limit import enforce_rate_limit
from app.webchat.service import (
    authenticate_session,
    create_session,
    list_session_messages,
    origin_allowed,
    post_visitor_message,
    resolve_widget_by_key,
)

router = APIRouter(prefix="/v1/public/webchat", tags=["webchat-public"])


class SessionCreate(BaseModel):
    visitor_name: str | None = Field(default=None, max_length=255)
    visitor_email: str | None = Field(default=None, max_length=320)


class MessageCreate(BaseModel):
    body: str = Field(..., min_length=1)


def _msg_item(m) -> dict:
    return {
        "id": str(m.id),
        "direction": m.direction,
        "sender_role": m.sender_role,
        "body": m.body,
        "content_type": m.content_type,
        "created_at": m.created_at.isoformat() if m.created_at else None,
    }


@router.post("/sessions")
async def public_create_session(
    payload: SessionCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
    x_widget_key: str | None = Header(default=None, alias="X-Widget-Key"),
    origin: str | None = Header(default=None),
):
    enforce_rate_limit(
        request,
        bucket="webchat.public",
        limit=max(1, settings.rate_limit_webchat_per_minute),
        window_sec=60.0,
    )
    if not x_widget_key:
        raise HTTPException(status_code=401, detail="X-Widget-Key required")
    widget = await resolve_widget_by_key(db, settings, raw_key=x_widget_key)
    if not origin_allowed(widget, origin):
        raise HTTPException(status_code=403, detail="Origin not allowed")
    row, token, conv = await create_session(
        db,
        settings,
        widget=widget,
        visitor_name=payload.visitor_name,
        visitor_email=payload.visitor_email,
        metadata={"origin": origin},
    )
    await db.commit()
    return {
        "session_id": str(row.id),
        "session_token": token,
        "conversation_id": str(conv.id),
        "greeting": widget.greeting,
    }


@router.post("/sessions/{session_id}/messages")
async def public_post_message(
    session_id: UUID,
    payload: MessageCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
    x_webchat_session: str | None = Header(default=None, alias="X-Webchat-Session"),
):
    enforce_rate_limit(
        request,
        bucket="webchat.public",
        limit=max(1, settings.rate_limit_webchat_per_minute),
        window_sec=60.0,
    )
    if not x_webchat_session:
        raise HTTPException(status_code=401, detail="X-Webchat-Session required")
    _session, conv = await authenticate_session(
        db, settings, session_id=session_id, raw_token=x_webchat_session
    )
    msg = await post_visitor_message(db, conversation=conv, body=payload.body)
    await db.commit()
    return {"ok": True, "message": _msg_item(msg)}


@router.get("/sessions/{session_id}/messages")
async def public_list_messages(
    session_id: UUID,
    request: Request,
    since: datetime | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
    x_webchat_session: str | None = Header(default=None, alias="X-Webchat-Session"),
):
    enforce_rate_limit(
        request,
        bucket="webchat.public",
        limit=max(1, settings.rate_limit_webchat_per_minute * 2),
        window_sec=60.0,
    )
    if not x_webchat_session:
        raise HTTPException(status_code=401, detail="X-Webchat-Session required")
    _session, conv = await authenticate_session(
        db, settings, session_id=session_id, raw_token=x_webchat_session
    )
    rows = await list_session_messages(
        db, conversation=conv, since=since, limit=limit
    )
    await db.commit()
    return {"items": [_msg_item(m) for m in rows]}
