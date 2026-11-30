"""Linear workflow definitions + trigger runner."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.conversation import Conversation
from app.db.models.support_ticket import SupportTicket
from app.db.models.workflow import Workflow, WorkflowRun, WorkflowVersion
from app.support.service import add_event

TRIGGER_TYPES = frozenset(
    {
        "ticket.created",
        "conversation.handover",
        "manual",
    }
)
ACTION_TYPES = frozenset(
    {
        "log",
        "ticket.add_note",
        "conversation.assign",
    }
)
WORKFLOW_STATUSES = frozenset({"draft", "active", "paused", "archived"})


def validate_definition(definition: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(definition, dict):
        raise HTTPException(status_code=400, detail="definition must be an object")
    actions = definition.get("actions")
    if not isinstance(actions, list) or not actions:
        raise HTTPException(status_code=400, detail="definition.actions required")
    normalized: list[dict[str, Any]] = []
    for raw in actions:
        if not isinstance(raw, dict):
            raise HTTPException(status_code=400, detail="each action must be an object")
        atype = str(raw.get("type") or "").strip()
        if atype not in ACTION_TYPES:
            raise HTTPException(status_code=400, detail=f"Unsupported action type: {atype}")
        normalized.append(
            {
                "type": atype,
                "params": raw.get("params") if isinstance(raw.get("params"), dict) else {},
            }
        )
    return {"actions": normalized}


async def create_workflow(
    session: AsyncSession,
    *,
    tenant_id: str,
    name: str,
    trigger_type: str,
    description: str | None = None,
    definition: dict[str, Any] | None = None,
) -> tuple[Workflow, WorkflowVersion]:
    trigger = (trigger_type or "").strip()
    if trigger not in TRIGGER_TYPES:
        raise HTTPException(status_code=400, detail="Invalid trigger_type")
    wf = Workflow(
        tenant_id=tenant_id,
        name=name.strip(),
        description=description,
        status="draft",
        trigger_type=trigger,
    )
    session.add(wf)
    await session.flush()
    version = WorkflowVersion(
        tenant_id=tenant_id,
        workflow_id=wf.id,
        version=1,
        definition=validate_definition(definition or {"actions": [{"type": "log"}]}),
    )
    session.add(version)
    await session.flush()
    return wf, version


async def save_version(
    session: AsyncSession,
    *,
    workflow: Workflow,
    definition: dict[str, Any],
) -> WorkflowVersion:
    current = await session.scalar(
        select(func.coalesce(func.max(WorkflowVersion.version), 0)).where(
            WorkflowVersion.workflow_id == workflow.id
        )
    )
    version = WorkflowVersion(
        tenant_id=workflow.tenant_id,
        workflow_id=workflow.id,
        version=int(current or 0) + 1,
        definition=validate_definition(definition),
    )
    session.add(version)
    workflow.updated_at = datetime.now(timezone.utc)
    await session.flush()
    return version


async def publish_workflow(
    session: AsyncSession, *, workflow: Workflow, version_id: UUID | None = None
) -> Workflow:
    if version_id is None:
        version = await session.scalar(
            select(WorkflowVersion)
            .where(WorkflowVersion.workflow_id == workflow.id)
            .order_by(WorkflowVersion.version.desc())
            .limit(1)
        )
    else:
        version = await session.get(WorkflowVersion, version_id)
        if version is None or version.workflow_id != workflow.id:
            raise HTTPException(status_code=404, detail="Workflow version not found")
    if version is None:
        raise HTTPException(status_code=400, detail="No workflow version to publish")
    workflow.published_version_id = version.id
    workflow.status = "active"
    workflow.updated_at = datetime.now(timezone.utc)
    await session.flush()
    return workflow


async def _execute_action(
    session: AsyncSession,
    *,
    tenant_id: str,
    action: dict[str, Any],
    payload: dict[str, Any],
) -> dict[str, Any]:
    atype = action["type"]
    params = action.get("params") or {}
    if atype == "log":
        return {"type": atype, "ok": True, "message": params.get("message") or "logged"}

    if atype == "ticket.add_note":
        ticket_id = params.get("ticket_id") or payload.get("ticket_id")
        if not ticket_id:
            return {"type": atype, "ok": False, "error": "ticket_id missing"}
        ticket = await session.get(SupportTicket, UUID(str(ticket_id)))
        if ticket is None or ticket.tenant_id != tenant_id:
            return {"type": atype, "ok": False, "error": "ticket not found"}
        body = str(params.get("body") or "Workflow note")
        event = await add_event(
            session,
            ticket=ticket,
            event_type="note",
            body=body,
            is_internal=True,
            metadata={"workflow": True},
        )
        return {"type": atype, "ok": True, "event_id": str(event.id)}

    if atype == "conversation.assign":
        conv_id = params.get("conversation_id") or payload.get("conversation_id")
        user_id = params.get("assigned_user_id") or payload.get("assigned_user_id")
        if not conv_id:
            return {"type": atype, "ok": False, "error": "conversation_id missing"}
        conv = await session.get(Conversation, UUID(str(conv_id)))
        if conv is None or conv.tenant_id != tenant_id:
            return {"type": atype, "ok": False, "error": "conversation not found"}
        if user_id:
            from app.support.service import ensure_member

            await ensure_member(session, tenant_id=tenant_id, user_id=UUID(str(user_id)))
            conv.assigned_user_id = UUID(str(user_id))
        else:
            conv.assigned_user_id = None
        conv.last_activity_at = datetime.now(timezone.utc)
        return {
            "type": atype,
            "ok": True,
            "conversation_id": str(conv.id),
            "assigned_user_id": str(conv.assigned_user_id) if conv.assigned_user_id else None,
        }

    return {"type": atype, "ok": False, "error": "unsupported"}


async def run_workflow_version(
    session: AsyncSession,
    *,
    workflow: Workflow,
    version: WorkflowVersion,
    trigger_type: str,
    payload: dict[str, Any],
) -> WorkflowRun:
    run = WorkflowRun(
        tenant_id=workflow.tenant_id,
        workflow_id=workflow.id,
        workflow_version_id=version.id,
        trigger_type=trigger_type,
        status="running",
        trigger_payload=payload,
    )
    session.add(run)
    await session.flush()
    steps: list[dict[str, Any]] = []
    try:
        actions = (version.definition or {}).get("actions") or []
        for action in actions:
            steps.append(
                await _execute_action(
                    session,
                    tenant_id=workflow.tenant_id,
                    action=action,
                    payload=payload,
                )
            )
        run.status = "succeeded" if all(s.get("ok") for s in steps) else "failed"
        run.result = {"steps": steps}
        if run.status == "failed":
            run.error = "One or more actions failed"
    except Exception as exc:  # noqa: BLE001
        run.status = "failed"
        run.error = str(exc)[:2000]
        run.result = {"steps": steps}
    run.finished_at = datetime.now(timezone.utc)
    await session.flush()
    return run


async def dispatch_trigger(
    session: AsyncSession,
    *,
    tenant_id: str,
    trigger_type: str,
    payload: dict[str, Any],
) -> list[WorkflowRun]:
    if trigger_type not in TRIGGER_TYPES:
        return []
    workflows = (
        await session.scalars(
            select(Workflow).where(
                Workflow.tenant_id == tenant_id,
                Workflow.trigger_type == trigger_type,
                Workflow.status == "active",
                Workflow.published_version_id.is_not(None),
            )
        )
    ).all()
    runs: list[WorkflowRun] = []
    for wf in workflows:
        version = await session.get(WorkflowVersion, wf.published_version_id)
        if version is None:
            continue
        runs.append(
            await run_workflow_version(
                session,
                workflow=wf,
                version=version,
                trigger_type=trigger_type,
                payload=payload,
            )
        )
    return runs
