"""Voice call history APIs."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import AuthContext, get_auth_context, get_auth_context_for_path_tenant
from app.auth.rbac import require_permission
from app.config import Settings, get_settings
from app.db.models import VoiceCall, VoiceMessage, VoiceNumber
from app.deps import get_db
from app.integrations.vobiz_recordings import (
    attach_recording_to_call,
    fetch_recording_bytes,
)

router = APIRouter(tags=["voice"])

_LIVE_STATUSES = frozenset({"active", "ringing", "queued"})
# Process crashes / missed webhooks leave rows "active" forever and the UI polls forever.
_STALE_LIVE_AFTER = timedelta(minutes=15)


async def _expire_stale_live_calls(db: AsyncSession, tenant_id: str) -> None:
    cutoff = datetime.now(timezone.utc) - _STALE_LIVE_AFTER
    rows = (
        await db.scalars(
            select(VoiceCall).where(
                VoiceCall.tenant_id == tenant_id,
                VoiceCall.status.in_(_LIVE_STATUSES),
                VoiceCall.started_at < cutoff,
            )
        )
    ).all()
    if not rows:
        return
    now = datetime.now(timezone.utc)
    for call in rows:
        call.status = "failed"
        call.ended_at = now
        if call.started_at:
            started = call.started_at
            if started.tzinfo is None:
                started = started.replace(tzinfo=timezone.utc)
            call.duration_sec = max(0, int((now - started).total_seconds()))
    await db.commit()


def _call_item(c: VoiceCall, *, settings: Settings | None = None) -> dict:
    from app.voice.costing import build_call_cost

    meta = c.metadata_json or {}
    cost = meta.get("cost") if isinstance(meta.get("cost"), dict) else None
    if settings is not None:
        cost = build_call_cost(
            settings,
            metadata=meta,
            duration_sec=c.duration_sec,
            inbound_api=str(meta.get("openai_api") or "realtime"),
        )
    is_test = bool(meta.get("is_test")) or meta.get("call_kind") == "test"
    return {
        "id": str(c.id),
        "tenant_id": c.tenant_id,
        "provider_call_id": c.provider_call_id,
        "direction": c.direction,
        "from_e164": c.from_e164,
        "to_e164": c.to_e164,
        "status": c.status,
        "started_at": c.started_at.isoformat() if c.started_at else None,
        "ended_at": c.ended_at.isoformat() if c.ended_at else None,
        "duration_sec": c.duration_sec,
        "summary": c.summary,
        "transfer_requested": c.transfer_requested,
        "cost": cost,
        "is_test": is_test,
        "voice_engine": meta.get("voice_engine"),
    }


class VoiceNumberCreate(BaseModel):
    e164: str = Field(..., min_length=5, max_length=32)
    provider: str = "vobiz"
    direction: str = "inbound"
    is_active: bool = True


class VoiceNumberUpdate(BaseModel):
    e164: str | None = None
    provider: str | None = None
    direction: str | None = None
    is_active: bool | None = None


@router.get("/v1/calls")
async def list_calls(
    ctx: AuthContext = Depends(get_auth_context),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    await require_permission(ctx, db, "voice.read")
    await _expire_stale_live_calls(db, ctx.tenant_id)
    rows = (
        await db.scalars(
            select(VoiceCall)
            .where(VoiceCall.tenant_id == ctx.tenant_id)
            .order_by(VoiceCall.started_at.desc())
            .limit(limit)
        )
    ).all()
    return {"items": [_call_item(c, settings=settings) for c in rows]}


@router.get("/v1/calls/{call_id}")
async def get_call(
    call_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    await require_permission(ctx, db, "voice.read")
    await _expire_stale_live_calls(db, ctx.tenant_id)
    call = await db.get(VoiceCall, call_id)
    if call is None or call.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Call not found")
    messages = (
        await db.scalars(
            select(VoiceMessage)
            .where(
                VoiceMessage.call_id == call.id,
                VoiceMessage.tenant_id == ctx.tenant_id,
            )
            .order_by(VoiceMessage.created_at.asc())
        )
    ).all()
    rec = await attach_recording_to_call(db, settings, call)
    if rec:
        await db.commit()
        await db.refresh(call)
    meta = call.metadata_json or {}
    recording_url = (
        (rec or {}).get("recording_url")
        or meta.get("recording_url")
        or meta.get("recording")
        or meta.get("vobiz_recording_url")
    )
    item = _call_item(call, settings=settings)
    item["recording_url"] = recording_url
    item["recording_play_url"] = (
        f"/v1/calls/{call.id}/recording" if recording_url else None
    )
    return {
        "call": item,
        "messages": [
            {
                "id": str(m.id),
                "role": m.role,
                "text": m.text,
                "created_at": m.created_at.isoformat() if m.created_at else None,
            }
            for m in messages
        ],
    }


@router.get("/v1/calls/{call_id}/recording")
async def get_call_recording(
    call_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """Proxy authenticated Vobiz recording bytes for in-browser playback."""
    await require_permission(ctx, db, "voice.read")
    call = await db.get(VoiceCall, call_id)
    if call is None or call.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Call not found")
    rec = await attach_recording_to_call(db, settings, call)
    if rec:
        await db.commit()
    meta = call.metadata_json or {}
    recording_url = (
        (rec or {}).get("recording_url")
        or meta.get("recording_url")
        or meta.get("recording")
        or meta.get("vobiz_recording_url")
    )
    if not recording_url:
        raise HTTPException(status_code=404, detail="Recording not available yet")
    payload = await fetch_recording_bytes(settings, str(recording_url))
    if payload is None:
        raise HTTPException(status_code=502, detail="Could not download recording")
    content, content_type = payload
    return Response(
        content=content,
        media_type=content_type,
        headers={
            "Cache-Control": "private, max-age=300",
            "Content-Disposition": f'inline; filename="call-{call_id}.wav"',
        },
    )


@router.get("/v1/tenants/{tenant_id}/voice-numbers")
async def list_voice_numbers(
    tenant_id: str,
    ctx: AuthContext = Depends(get_auth_context_for_path_tenant),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "voice.read")
    rows = (
        await db.scalars(
            select(VoiceNumber)
            .where(VoiceNumber.tenant_id == ctx.tenant_id)
            .order_by(VoiceNumber.created_at.desc())
        )
    ).all()
    return {
        "items": [
            {
                "id": str(n.id),
                "tenant_id": n.tenant_id,
                "e164": n.e164,
                "provider": n.provider,
                "direction": n.direction,
                "is_active": n.is_active,
                "created_at": n.created_at.isoformat() if n.created_at else None,
            }
            for n in rows
        ]
    }


@router.post("/v1/tenants/{tenant_id}/voice-numbers")
async def create_voice_number(
    tenant_id: str,
    payload: VoiceNumberCreate,
    ctx: AuthContext = Depends(get_auth_context_for_path_tenant),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "voice.write")
    e164 = payload.e164.strip()
    existing = await db.scalar(select(VoiceNumber).where(VoiceNumber.e164 == e164))
    if existing:
        raise HTTPException(status_code=409, detail="e164 already registered")
    row = VoiceNumber(
        tenant_id=ctx.tenant_id,
        e164=e164,
        provider=payload.provider.strip() or "vobiz",
        direction=payload.direction.strip() or "inbound",
        is_active=payload.is_active,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return {"ok": True, "id": str(row.id), "e164": row.e164}


@router.patch("/v1/tenants/{tenant_id}/voice-numbers/{number_id}")
async def update_voice_number(
    tenant_id: str,
    number_id: UUID,
    payload: VoiceNumberUpdate,
    ctx: AuthContext = Depends(get_auth_context_for_path_tenant),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "voice.write")
    row = await db.get(VoiceNumber, number_id)
    if row is None or row.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Voice number not found")
    data = payload.model_dump(exclude_unset=True)
    if "e164" in data and data["e164"] is not None:
        data["e164"] = str(data["e164"]).strip()
    for key, value in data.items():
        setattr(row, key, value)
    await db.commit()
    await db.refresh(row)
    return {"ok": True, "id": str(row.id), "e164": row.e164, "is_active": row.is_active}


class TransferRequest(BaseModel):
    target: str | None = Field(default=None, max_length=64)
    reason: str = Field(default="manual transfer", max_length=500)


@router.post("/v1/calls/{call_id}/transfer")
async def transfer_call(
    call_id: UUID,
    payload: TransferRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    """REFER / warm transfer an active call to a human."""
    await require_permission(ctx, db, "voice.write")
    from app.config import get_settings
    from app.voice.transfer import transfer_call_to_human

    call = await db.get(VoiceCall, call_id)
    if call is None or call.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Call not found")
    if call.status not in {"active", "ringing", "queued"}:
        raise HTTPException(status_code=400, detail="Call is not active")

    result = await transfer_call_to_human(
        settings=get_settings(),
        provider_call_id=call.provider_call_id,
        call_row_id=call.id,
        tenant_id=ctx.tenant_id,
        reason=payload.reason,
        target=payload.target,
    )
    if not result.get("ok"):
        raise HTTPException(status_code=502, detail=result.get("error") or "Transfer failed")
    return result


@router.post("/v1/calls/{call_id}/hangup")
async def hangup_call(
    call_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    """Hang up an active Realtime or Live SIP call."""
    await require_permission(ctx, db, "voice.write")
    from app.config import get_settings
    from app.integrations.openai_client import hangup_realtime_call
    from app.voice.persist import complete_call

    call = await db.get(VoiceCall, call_id)
    if call is None or call.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Call not found")
    if call.status not in {"active", "ringing", "queued"}:
        raise HTTPException(status_code=400, detail="Call is not active")

    try:
        await hangup_realtime_call(get_settings(), call.provider_call_id)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Hangup failed: {exc}") from exc

    await complete_call(call_id=call.id, status="completed")
    return {"ok": True, "id": str(call.id), "status": "completed"}
