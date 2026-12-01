"""Workflow Builder APIs (M15) + Automation index parity."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import AuthContext, get_auth_context
from app.auth.rbac import require_permission
from app.db.models.workflow import Workflow, WorkflowFolder, WorkflowRun, WorkflowVersion
from app.deps import get_db
from app.workflows.service import (
    TRIGGER_TYPES,
    WORKFLOW_STATUSES,
    clone_workflow,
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
    created_in: str | None = "workflows"
    folder_id: UUID | None = None


class WorkflowUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=255)
    description: str | None = None
    status: str | None = Field(default=None, max_length=32)
    trigger_type: str | None = Field(default=None, max_length=64)
    folder_id: UUID | None = None
    created_in: str | None = None


class FolderCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)


class FolderRename(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)


class CloneBody(BaseModel):
    name: str | None = Field(default=None, max_length=255)


class VersionCreate(BaseModel):
    definition: dict


class ManualRun(BaseModel):
    payload: dict = Field(default_factory=dict)


class AssistRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    workflow_name: str | None = None
    trigger_type: str | None = None
    trigger_configured: bool = False
    actions: list[str] = Field(default_factory=list)


def _wf_item(w: Workflow) -> dict:
    return {
        "id": str(w.id),
        "name": w.name,
        "description": w.description,
        "status": w.status,
        "trigger_type": w.trigger_type,
        "object_type": (w.trigger_type or "").split(".", 1)[0] or "other",
        "folder_id": str(w.folder_id) if getattr(w, "folder_id", None) else None,
        "created_in": getattr(w, "created_in", None) or "workflows",
        "soft_deleted_at": (
            w.soft_deleted_at.isoformat()
            if getattr(w, "soft_deleted_at", None)
            else None
        ),
        "published_version_id": (
            str(w.published_version_id) if w.published_version_id else None
        ),
        "created_at": w.created_at.isoformat() if w.created_at else None,
        "updated_at": w.updated_at.isoformat() if w.updated_at else None,
    }


def _folder_item(f: WorkflowFolder) -> dict:
    return {
        "id": str(f.id),
        "name": f.name,
        "created_at": f.created_at.isoformat() if f.created_at else None,
        "updated_at": f.updated_at.isoformat() if f.updated_at else None,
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
    from app.workflows.service import ACTION_TYPES

    return {
        "trigger_types": sorted(TRIGGER_TYPES),
        "action_types": sorted(ACTION_TYPES),
    }


@router.post("/assist")
async def workflow_assist(
    body: AssistRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    """Lightweight flow-building assistant (deterministic suggestions)."""
    await require_permission(ctx, db, "workflows.read")
    q = body.message.strip().lower()
    suggestions: list[dict] = []
    reply = (
        "I can summarize this workflow, help you pick a trigger, "
        "or add actions like Create task, Send email, Delay, and If/else."
    )

    if "summarize" in q:
        if not body.trigger_configured:
            reply = (
                f'"{body.workflow_name or "This workflow"}" is still a blank draft. '
                "Choose a trigger, then add actions with the + buttons."
            )
        else:
            steps = (
                "\n".join(f"{i + 1}. {s}" for i, s in enumerate(body.actions))
                if body.actions
                else "No actions yet — only the trigger is set."
            )
            reply = (
                f'Draft for "{body.workflow_name or "workflow"}":\n\n'
                f"Trigger: {body.trigger_type or 'unset'}\n\n{steps}"
            )
    elif "add action" in q or "add actions" in q:
        reply = (
            'Try: "add create task", "add send email", "add delay", or "add if/else".'
        )
        suggestions = [
            {"type": "action", "value": "task.create", "label": "Create task"},
            {"type": "action", "value": "email.send", "label": "Send email"},
            {"type": "action", "value": "delay", "label": "Delay"},
            {"type": "action", "value": "branch.if_else", "label": "If / else"},
        ]
    elif "edit" in q:
        reply = (
            "You can edit steps on the canvas, change the trigger with Choose trigger, "
            "or ask me to add a specific action."
        )
    elif "trigger" in q:
        reply = (
            "Open Choose trigger on the trigger card, or ask for a specific event "
            "like contact created or deal stage changes."
        )
        suggestions = [
            {"type": "open", "value": "trigger_picker", "label": "Choose trigger"}
        ]
    elif "task" in q:
        suggestions = [{"type": "action", "value": "task.create", "label": "Create task"}]
        reply = 'I can add a "Create task" step to this flow.'
    elif "email" in q:
        suggestions = [{"type": "action", "value": "email.send", "label": "Send email"}]
        reply = 'I can add a "Send email" step to this flow.'
    elif "delay" in q:
        suggestions = [{"type": "action", "value": "delay", "label": "Delay"}]
        reply = "I can add a delay before the next step."
    elif "branch" in q or "if" in q:
        suggestions = [
            {"type": "action", "value": "branch.if_else", "label": "If / else"}
        ]
        reply = "I can add an if/else branch to split the path."

    return {"reply": reply, "suggestions": suggestions}


@router.get("/folders")
async def list_folders(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "workflows.read")
    rows = (
        await db.scalars(
            select(WorkflowFolder)
            .where(WorkflowFolder.tenant_id == ctx.tenant_id)
            .order_by(WorkflowFolder.name.asc())
        )
    ).all()
    return {"items": [_folder_item(f) for f in rows]}


@router.post("/folders")
async def create_folder(
    payload: FolderCreate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "workflows.write")
    folder = WorkflowFolder(
        id=uuid4(),
        tenant_id=ctx.tenant_id,
        name=payload.name.strip(),
    )
    db.add(folder)
    await db.commit()
    await db.refresh(folder)
    return _folder_item(folder)


@router.patch("/folders/{folder_id}")
async def rename_folder(
    folder_id: UUID,
    payload: FolderRename,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "workflows.write")
    folder = await db.get(WorkflowFolder, folder_id)
    if folder is None or folder.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Folder not found")
    folder.name = payload.name.strip()
    await db.commit()
    await db.refresh(folder)
    return _folder_item(folder)


@router.delete("/folders/{folder_id}")
async def delete_folder(
    folder_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "workflows.write")
    folder = await db.get(WorkflowFolder, folder_id)
    if folder is None or folder.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Folder not found")
    # Detach workflows then delete folder
    rows = (
        await db.scalars(
            select(Workflow).where(
                Workflow.tenant_id == ctx.tenant_id,
                Workflow.folder_id == folder_id,
            )
        )
    ).all()
    for w in rows:
        w.folder_id = None
    await db.delete(folder)
    await db.commit()
    return {"ok": True}


@router.get("")
async def list_workflows(
    ctx: AuthContext = Depends(get_auth_context),
    status: str | None = Query(default=None),
    view: str | None = Query(default=None),
    q: str | None = Query(default=None),
    on_off: str | None = Query(default=None, alias="on_or_off"),
    object_type: str | None = Query(default=None),
    folder_id: UUID | None = Query(default=None),
    created_in: str | None = Query(default=None),
    action_type: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "workflows.read")
    now = datetime.now(timezone.utc)
    day7 = now - timedelta(days=7)
    day90 = now - timedelta(days=90)
    view_key = (view or "all").strip().lower()

    stmt = select(Workflow).where(Workflow.tenant_id == ctx.tenant_id)
    if view_key == "deleted":
        stmt = stmt.where(
            Workflow.soft_deleted_at.is_not(None),
            Workflow.soft_deleted_at >= now - timedelta(days=90),
        )
    else:
        stmt = stmt.where(Workflow.soft_deleted_at.is_(None))

    if status:
        stmt = stmt.where(Workflow.status == status.strip().lower())

    on_off_key = (on_off or "").strip().lower()
    if on_off_key in {"on", "active"}:
        stmt = stmt.where(Workflow.status == "active")
    elif on_off_key in {"off", "inactive"}:
        stmt = stmt.where(Workflow.status != "active")

    if object_type:
        ot = object_type.strip().lower()
        stmt = stmt.where(Workflow.trigger_type.ilike(f"{ot}.%"))

    if folder_id:
        stmt = stmt.where(Workflow.folder_id == folder_id)

    if created_in:
        stmt = stmt.where(Workflow.created_in == created_in.strip())

    if q and q.strip():
        needle = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(Workflow.name.ilike(needle), Workflow.description.ilike(needle))
        )

    rows = (
        await db.scalars(stmt.order_by(Workflow.updated_at.desc()).limit(limit))
    ).all()

    # Post-filter for needs_review / unused / action_type
    if view_key == "needs_review":
        failed_ids = set(
            await db.scalars(
                select(WorkflowRun.workflow_id).where(
                    WorkflowRun.tenant_id == ctx.tenant_id,
                    WorkflowRun.status == "failed",
                    WorkflowRun.started_at >= day7,
                )
            )
        )
        rows = [w for w in rows if w.id in failed_ids]
    elif view_key == "unused":
        last_run_rows = (
            await db.execute(
                select(WorkflowRun.workflow_id, func.max(WorkflowRun.started_at))
                .where(WorkflowRun.tenant_id == ctx.tenant_id)
                .group_by(WorkflowRun.workflow_id)
            )
        ).all()
        last_map = {wid: started for wid, started in last_run_rows}
        filtered = []
        for w in rows:
            last = last_map.get(w.id)
            if w.status != "active" or last is None or last < day90:
                filtered.append(w)
        rows = filtered

    if action_type:
        at = action_type.strip()
        kept = []
        for w in rows:
            version = None
            if w.published_version_id:
                version = await db.get(WorkflowVersion, w.published_version_id)
            if version is None:
                version = await db.scalar(
                    select(WorkflowVersion)
                    .where(WorkflowVersion.workflow_id == w.id)
                    .order_by(WorkflowVersion.version.desc())
                    .limit(1)
                )
            actions = (
                version.definition.get("actions")
                if version and isinstance(version.definition, dict)
                else []
            )
            if any(
                isinstance(a, dict) and str(a.get("type")) == at for a in (actions or [])
            ):
                kept.append(w)
        rows = kept

    # Counts for subviews
    all_active = (
        await db.scalars(
            select(Workflow).where(
                Workflow.tenant_id == ctx.tenant_id,
                Workflow.soft_deleted_at.is_(None),
            )
        )
    ).all()
    failed_ids = set(
        await db.scalars(
            select(WorkflowRun.workflow_id).where(
                WorkflowRun.tenant_id == ctx.tenant_id,
                WorkflowRun.status == "failed",
                WorkflowRun.started_at >= day7,
            )
        )
    )
    last_run_rows = (
        await db.execute(
            select(WorkflowRun.workflow_id, func.max(WorkflowRun.started_at))
            .where(WorkflowRun.tenant_id == ctx.tenant_id)
            .group_by(WorkflowRun.workflow_id)
        )
    ).all()
    last_map = {wid: started for wid, started in last_run_rows}
    unused_n = 0
    for w in all_active:
        last = last_map.get(w.id)
        if w.status != "active" or last is None or last < day90:
            unused_n += 1
    deleted_n = int(
        await db.scalar(
            select(func.count())
            .select_from(Workflow)
            .where(
                Workflow.tenant_id == ctx.tenant_id,
                Workflow.soft_deleted_at.is_not(None),
                Workflow.soft_deleted_at >= now - timedelta(days=90),
            )
        )
        or 0
    )

    return {
        "items": [_wf_item(w) for w in rows],
        "counts": {
            "all": len(all_active),
            "needs_review": len({i for i in failed_ids}),
            "unused": unused_n,
            "deleted": deleted_n,
        },
    }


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
        created_in=payload.created_in,
        folder_id=payload.folder_id,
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
    if "trigger_type" in data and data["trigger_type"]:
        trigger = str(data["trigger_type"]).strip()
        if trigger not in TRIGGER_TYPES:
            raise HTTPException(status_code=400, detail="Invalid trigger_type")
        data["trigger_type"] = trigger
    if "folder_id" in data and data["folder_id"] is not None:
        folder = await db.get(WorkflowFolder, data["folder_id"])
        if folder is None or folder.tenant_id != ctx.tenant_id:
            raise HTTPException(status_code=400, detail="Invalid folder_id")
    for key, value in data.items():
        setattr(wf, key, value)
    await db.commit()
    await db.refresh(wf)
    return _wf_item(wf)


@router.post("/{workflow_id}/clone")
async def clone_workflow_endpoint(
    workflow_id: UUID,
    payload: CloneBody | None = None,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "workflows.write")
    wf = await _get_wf(db, workflow_id, ctx.tenant_id)
    clone, version = await clone_workflow(
        db, workflow=wf, name=(payload.name if payload else None)
    )
    await db.commit()
    await db.refresh(clone)
    await db.refresh(version)
    return {"workflow": _wf_item(clone), "version": _version_item(version)}


@router.delete("/{workflow_id}")
async def soft_delete_workflow(
    workflow_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "workflows.write")
    wf = await _get_wf(db, workflow_id, ctx.tenant_id)
    wf.soft_deleted_at = datetime.now(timezone.utc)
    if wf.status == "active":
        wf.status = "paused"
    await db.commit()
    await db.refresh(wf)
    return _wf_item(wf)


@router.post("/{workflow_id}/restore")
async def restore_workflow(
    workflow_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "workflows.write")
    row = await db.get(Workflow, workflow_id)
    if row is None or row.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Workflow not found")
    if row.soft_deleted_at is None:
        return _wf_item(row)
    # Retention window ~90 days
    if row.soft_deleted_at < datetime.now(timezone.utc) - timedelta(days=90):
        raise HTTPException(status_code=400, detail="Restore window expired")
    row.soft_deleted_at = None
    if row.status == "paused":
        row.status = "draft"
    await db.commit()
    await db.refresh(row)
    return _wf_item(row)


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
