"""Outbound dial API."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import AuthContext, get_auth_context
from app.auth.rbac import require_permission
from app.config import Settings, get_settings
from app.deps import get_db
from app.voice.outbound import place_outbound_call, run_outbound_session

router = APIRouter(prefix="/v1/outbound", tags=["outbound"])


class OutboundCallRequest(BaseModel):
    to: str = Field(..., min_length=5, max_length=32)
    purpose: str | None = Field(default=None, max_length=128)
    metadata: dict[str, Any] | None = None


@router.post("/calls")
async def create_outbound_call(
    payload: OutboundCallRequest,
    background_tasks: BackgroundTasks,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    await require_permission(ctx, db, "voice.outbound")
    try:
        result = await place_outbound_call(
            settings,
            tenant_id=ctx.tenant_id,
            to_e164=payload.to,
            purpose=payload.purpose,
            metadata=payload.metadata,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        detail = str(exc)
        body = getattr(exc, "body", None)
        if body and str(body) not in detail:
            detail = f"{detail} | {body}"
        raise HTTPException(status_code=502, detail=f"Outbound dial failed: {detail}") from exc

    background_tasks.add_task(
        run_outbound_session,
        settings,
        provider_call_id=result["provider_ref"],
        call_row_id=result["call_row_id"],
        tenant_id=ctx.tenant_id,
        instructions=result.get("instructions"),
        greeting=result.get("greeting"),
        enabled_tools=result.get("enabled_tools"),
    )

    return {
        "id": result["id"],
        "status": result["status"],
        "provider_ref": result["provider_ref"],
    }
