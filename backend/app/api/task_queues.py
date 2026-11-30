"""Task queues CRUD (HubSpot Manage queues)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import AuthContext, get_auth_context
from app.auth.rbac import require_permission
from app.db.models.crm_task_queue import CrmTaskQueue, CrmTaskQueueMember
from app.db.models.membership import Membership
from app.db.models.user import User
from app.deps import get_db

router = APIRouter(prefix="/v1/task-queues", tags=["task-queues"])

ACCESS_TYPES = frozenset({"private", "shared"})


class QueueCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    access_type: str = Field(default="private", max_length=16)
    member_user_ids: list[UUID] = Field(default_factory=list)


class QueueUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    access_type: str | None = Field(default=None, max_length=16)
    member_user_ids: list[UUID] | None = None


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt else None


async def _ensure_members(
    db: AsyncSession, tenant_id: str, user_ids: list[UUID]
) -> None:
    for uid in user_ids:
        member = await db.scalar(
            select(Membership).where(
                Membership.tenant_id == tenant_id, Membership.user_id == uid
            )
        )
        if member is None:
            raise HTTPException(
                status_code=400, detail=f"User {uid} is not a tenant member"
            )


async def _set_members(
    db: AsyncSession, queue_id: UUID, user_ids: list[UUID]
) -> None:
    existing = (
        await db.scalars(
            select(CrmTaskQueueMember).where(CrmTaskQueueMember.queue_id == queue_id)
        )
    ).all()
    for row in existing:
        await db.delete(row)
    await db.flush()
    for uid in user_ids:
        db.add(
            CrmTaskQueueMember(
                id=uuid.uuid4(), queue_id=queue_id, user_id=uid
            )
        )
    await db.flush()


async def _queue_item(db: AsyncSession, q: CrmTaskQueue) -> dict:
    creator = await db.get(User, q.created_by_user_id) if q.created_by_user_id else None
    members = (
        await db.scalars(
            select(CrmTaskQueueMember).where(CrmTaskQueueMember.queue_id == q.id)
        )
    ).all()
    return {
        "id": str(q.id),
        "name": q.name,
        "access_type": q.access_type,
        "created_by_user_id": str(q.created_by_user_id) if q.created_by_user_id else None,
        "created_by_name": (creator.full_name or creator.email) if creator else None,
        "member_user_ids": [str(m.user_id) for m in members],
        "created_at": _iso(q.created_at),
        "updated_at": _iso(q.updated_at),
    }


@router.get("")
async def list_queues(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    q: str | None = Query(default=None),
    created_by_user_id: UUID | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
):
    await require_permission(ctx, db, "activities.read")
    stmt = select(CrmTaskQueue).where(CrmTaskQueue.tenant_id == ctx.tenant_id)
    if q and q.strip():
        stmt = stmt.where(CrmTaskQueue.name.ilike(f"%{q.strip()}%"))
    if created_by_user_id:
        stmt = stmt.where(CrmTaskQueue.created_by_user_id == created_by_user_id)
    rows = (
        await db.scalars(
            stmt.order_by(CrmTaskQueue.name.asc()).offset(offset).limit(limit)
        )
    ).all()
    return {
        "items": [await _queue_item(db, row) for row in rows],
        "count": len(rows),
        "offset": offset,
        "limit": limit,
    }


@router.post("")
async def create_queue(
    payload: QueueCreate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "activities.write")
    access = payload.access_type.strip().lower()
    if access not in ACCESS_TYPES:
        raise HTTPException(
            status_code=422, detail=f"access_type must be one of {sorted(ACCESS_TYPES)}"
        )
    await _ensure_members(db, ctx.tenant_id, payload.member_user_ids)
    row = CrmTaskQueue(
        id=uuid.uuid4(),
        tenant_id=ctx.tenant_id,
        name=payload.name.strip(),
        access_type=access,
        created_by_user_id=ctx.user_id,
    )
    db.add(row)
    await db.flush()
    if access == "shared" and payload.member_user_ids:
        await _set_members(db, row.id, payload.member_user_ids)
    await db.commit()
    await db.refresh(row)
    return await _queue_item(db, row)


@router.get("/{queue_id}")
async def get_queue(
    queue_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "activities.read")
    row = await db.get(CrmTaskQueue, queue_id)
    if row is None or row.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Queue not found")
    return await _queue_item(db, row)


@router.patch("/{queue_id}")
async def update_queue(
    queue_id: UUID,
    payload: QueueUpdate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "activities.write")
    row = await db.get(CrmTaskQueue, queue_id)
    if row is None or row.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Queue not found")
    data = payload.model_dump(exclude_unset=True)
    if data.get("name"):
        row.name = data["name"].strip()
    if data.get("access_type"):
        access = data["access_type"].strip().lower()
        if access not in ACCESS_TYPES:
            raise HTTPException(
                status_code=422,
                detail=f"access_type must be one of {sorted(ACCESS_TYPES)}",
            )
        row.access_type = access
    if "member_user_ids" in data and data["member_user_ids"] is not None:
        await _ensure_members(db, ctx.tenant_id, data["member_user_ids"])
        await _set_members(db, row.id, data["member_user_ids"])
    row.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(row)
    return await _queue_item(db, row)


@router.delete("/{queue_id}")
async def delete_queue(
    queue_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "activities.write")
    row = await db.get(CrmTaskQueue, queue_id)
    if row is None or row.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Queue not found")
    await db.delete(row)
    await db.commit()
    return {"ok": True}
