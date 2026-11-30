"""Tool Registry APIs (M6)."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import AuthContext, get_auth_context
from app.auth.rbac import require_permission
from app.db.models.tool import Tool, ToolInvocation
from app.deps import get_db
from app.tools.catalog import HANDLER_REGISTRY, REGISTERED_TOOL_NAMES

router = APIRouter(prefix="/v1/tools", tags=["tools"])


class ToolUpdate(BaseModel):
    is_active: bool | None = None
    display_name: str | None = Field(default=None, max_length=128)
    description: str | None = None


def _tool_item(t: Tool) -> dict:
    return {
        "id": str(t.id),
        "name": t.name,
        "display_name": t.display_name,
        "description": t.description,
        "handler_key": t.handler_key,
        "schema_json": t.schema_json,
        "risk_level": t.risk_level,
        "is_system": t.is_system,
        "is_active": t.is_active,
        "handler_registered": t.handler_key in HANDLER_REGISTRY,
        "created_at": t.created_at.isoformat() if t.created_at else None,
        "updated_at": t.updated_at.isoformat() if t.updated_at else None,
    }


def _invocation_item(row: ToolInvocation) -> dict:
    return {
        "id": str(row.id),
        "tool_name": row.tool_name,
        "handler_key": row.handler_key,
        "status": row.status,
        "agent_id": str(row.agent_id) if row.agent_id else None,
        "conversation_id": str(row.conversation_id) if row.conversation_id else None,
        "voice_call_id": str(row.voice_call_id) if row.voice_call_id else None,
        "arguments_summary": row.arguments_summary,
        "result_summary": row.result_summary,
        "error": row.error,
        "duration_ms": row.duration_ms,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


@router.get("")
async def list_tools(
    ctx: AuthContext = Depends(get_auth_context),
    active_only: bool = Query(default=False),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "tools.read")
    stmt = select(Tool).order_by(Tool.name.asc())
    if active_only:
        stmt = stmt.where(Tool.is_active.is_(True))
    rows = (await db.scalars(stmt)).all()
    return {
        "items": [_tool_item(t) for t in rows],
        "code_catalog": list(REGISTERED_TOOL_NAMES),
    }


@router.get("/invocations")
async def list_invocations(
    ctx: AuthContext = Depends(get_auth_context),
    tool_name: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "tools.read")
    stmt = (
        select(ToolInvocation)
        .where(ToolInvocation.tenant_id == ctx.tenant_id)
        .order_by(ToolInvocation.created_at.desc())
        .limit(limit)
    )
    if tool_name:
        stmt = stmt.where(ToolInvocation.tool_name == tool_name.strip())
    rows = (await db.scalars(stmt)).all()
    return {"items": [_invocation_item(r) for r in rows]}


@router.get("/{tool_name}")
async def get_tool(
    tool_name: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "tools.read")
    row = await db.scalar(select(Tool).where(Tool.name == tool_name))
    if row is None:
        raise HTTPException(status_code=404, detail="Tool not found")
    return _tool_item(row)


@router.patch("/{tool_name}")
async def update_tool(
    tool_name: str,
    payload: ToolUpdate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "tools.write")
    row = await db.scalar(select(Tool).where(Tool.name == tool_name))
    if row is None:
        raise HTTPException(status_code=404, detail="Tool not found")
    data = payload.model_dump(exclude_unset=True)
    for key, value in data.items():
        setattr(row, key, value)
    row.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(row)
    return _tool_item(row)
