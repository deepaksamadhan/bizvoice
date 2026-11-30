"""Workflow Builder APIs (M15)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import AuthContext, get_auth_context
from app.auth.rbac import require_permission
from app.db.models.workflow import Workflow, WorkflowRun, WorkflowVersion
from app.deps import get_db
from app.workflows.service import (
    TRIGGER_TYPES,
    WORKFLOW_STATUSES,
    create_workflow,
    dispatch_trigger,
    publish_workflow,
    run_workflow_version,
    save_version,
)

router = APIRouter(prefix="/v1/workflows", tags=["workflows"])


class WorkflowCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    description: str | None = None
    trigger_type: str = Field(..., max_length=64)
    definition: dict | None = None


class WorkflowUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=255)
    description: str | None = None
    status: str | None = Field(default=None, max_length=32)


class VersionCreate(BaseModel):
    definition: dict


class ManualRun(BaseModel):
    payload: dict = Field(default_factory=dict)


def _wf_item(w: Workflow) -> dict:
    return {
        "id": str(w.id),
        "name": w.name,
        "description": w.description,
        "status": w.status,
        "trigger_type": w.trigger_type,
        "published_version_id": (
            str(w.published_version_id) if w.published_version_id else None
        ),
        "created_at": w.created_at.isoformat() if w.created_at else None,
        "updated_at": w.updated_at.isoformat() if w.updated_at else None,
    }


def _version_item(v: WorkflowVersion) -> dict:
    return {
        "id": str(v.id),
        "workflow_id": str(v.workflow_id),
        "version": v.version,
        "definition": v.definition,
        "created_at": v.created_at.isoformat() if v.created_at else None,
    }


def _run_item(r: WorkflowRun) -> dict:
    return {
        "id": str(r.id),
        "workflow_id": str(r.workflow_id),
        "workflow_version_id": str(r.workflow_version_id),
        "trigger_type": r.trigger_type,
        "status": r.status,
        "trigger_payload": r.trigger_payload,
        "result": r.result,
        "error": r.error,
        "started_at": r.started_at.isoformat() if r.started_at else None,
        "finished_at": r.finished_at.isoformat() if r.finished_at else None,
    }


async def _get_wf(db: AsyncSession, workflow_id: UUID, tenant_id: str) -> Workflow:
    row = await db.get(Workflow, workflow_id)
    if row is None or row.tenant_id != tenant_id:
        raise HTTPException(status_code=404, detail="Workflow not found")
    return row


@router.get("/meta")
async def workflow_meta(ctx: AuthContext = Depends(get_auth_context), db: AsyncSession = Depends(get_db)):
    await require_permission(ctx, db, "workflows.read")
    return {
        "trigger_types": sorted(TRIGGER_TYPES),
        "action_types": ["log", "ticket.add_note", "conversation.assign"],
    }


@router.get("")
async def list_workflows(
    ctx: AuthContext = Depends(get_auth_context),
    status: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "workflows.read")
    stmt = select(Workflow).where(Workflow.tenant_id == ctx.tenant_id)
    if status:
        stmt = stmt.where(Workflow.status == status.strip().lower())
    rows = (
        await db.scalars(stmt.order_by(Workflow.updated_at.desc()).limit(limit))
    ).all()
    return {"items": [_wf_item(w) for w in rows]}


@router.post("")
async def create_workflow_endpoint(
    payload: WorkflowCreate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "workflows.write")
    wf, version = await create_workflow(
        db,
        tenant_id=ctx.tenant_id,
        name=payload.name,
        trigger_type=payload.trigger_type,
        description=payload.description,
        definition=payload.definition,
    )
    await db.commit()
    await db.refresh(wf)
    await db.refresh(version)
    return {"workflow": _wf_item(wf), "version": _version_item(version)}


@router.get("/{workflow_id}")
async def get_workflow(
    workflow_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "workflows.read")
    return _wf_item(await _get_wf(db, workflow_id, ctx.tenant_id))


@router.patch("/{workflow_id}")
async def update_workflow(
    workflow_id: UUID,
    payload: WorkflowUpdate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "workflows.write")
    wf = await _get_wf(db, workflow_id, ctx.tenant_id)
    data = payload.model_dump(exclude_unset=True)
    if "status" in data and data["status"]:
        status = str(data["status"]).strip().lower()
        if status not in WORKFLOW_STATUSES:
            raise HTTPException(status_code=400, detail="Invalid workflow status")
        data["status"] = status
    for key, value in data.items():
        setattr(wf, key, value)
    await db.commit()
    await db.refresh(wf)
    return _wf_item(wf)


@router.post("/{workflow_id}/versions")
async def create_version(
    workflow_id: UUID,
    payload: VersionCreate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "workflows.write")
    wf = await _get_wf(db, workflow_id, ctx.tenant_id)
    version = await save_version(db, workflow=wf, definition=payload.definition)
    await db.commit()
    await db.refresh(version)
    return _version_item(version)


@router.get("/{workflow_id}/versions")
async def list_versions(
    workflow_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "workflows.read")
    await _get_wf(db, workflow_id, ctx.tenant_id)
    rows = (
        await db.scalars(
            select(WorkflowVersion)
            .where(WorkflowVersion.workflow_id == workflow_id)
            .order_by(WorkflowVersion.version.desc())
        )
    ).all()
    return {"items": [_version_item(v) for v in rows]}


@router.post("/{workflow_id}/publish")
async def publish(
    workflow_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    version_id: UUID | None = Query(default=None),
):
    await require_permission(ctx, db, "workflows.write")
    wf = await _get_wf(db, workflow_id, ctx.tenant_id)
    await publish_workflow(db, workflow=wf, version_id=version_id)
    await db.commit()
    await db.refresh(wf)
    return _wf_item(wf)


@router.post("/{workflow_id}/run")
async def manual_run(
    workflow_id: UUID,
    payload: ManualRun,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "workflows.write")
    wf = await _get_wf(db, workflow_id, ctx.tenant_id)
    if wf.published_version_id is None:
        raise HTTPException(status_code=400, detail="Publish a version before running")
    version = await db.get(WorkflowVersion, wf.published_version_id)
    if version is None:
        raise HTTPException(status_code=400, detail="Published version missing")
    run = await run_workflow_version(
        db,
        workflow=wf,
        version=version,
        trigger_type="manual",
        payload=payload.payload,
    )
    await db.commit()
    await db.refresh(run)
    return _run_item(run)


@router.get("/{workflow_id}/runs")
async def list_runs(
    workflow_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "workflows.read")
    await _get_wf(db, workflow_id, ctx.tenant_id)
    rows = (
        await db.scalars(
            select(WorkflowRun)
            .where(WorkflowRun.workflow_id == workflow_id)
            .order_by(WorkflowRun.started_at.desc())
            .limit(limit)
        )
    ).all()
    return {"items": [_run_item(r) for r in rows]}


@router.post("/dispatch-test")
async def dispatch_test(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    trigger_type: str = Query(...),
):
    """Dev helper: fire trigger for active workflows (manual payload)."""
    await require_permission(ctx, db, "workflows.write")
    runs = await dispatch_trigger(
        db,
        tenant_id=ctx.tenant_id,
        trigger_type=trigger_type,
        payload={"source": "dispatch-test"},
    )
    await db.commit()
    return {"items": [_run_item(r) for r in runs]}
