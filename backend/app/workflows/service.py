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
        "contact.created",
        "contact.updated",
        "contact.owner_changed",
        "company.created",
        "company.updated",
        "company.owner_changed",
        "deal.created",
        "deal.updated",
        "deal.stage_changed",
        "deal.owner_changed",
        "lead.created",
        "lead.status_changed",
        "task.created",
        "task.completed",
        "calendar.event.created",
        "calendar.event.completed",
        "email.sent",
        "email.opened",
        "email.clicked",
    }
)
ACTION_TYPES = frozenset(
    {
        "log",
        "ticket.add_note",
        "conversation.assign",
        "task.create",
        "crm.log_activity",
        "crm.update_property",
        "crm.assign_owner",
        "activity.create",
        "notification.create",
        "email.send",
        "delay",
        "branch.if_else",
        "end",
        "agent.run",
        "approval.request",
    }
)
WORKFLOW_STATUSES = frozenset({"draft", "active", "paused", "archived"})
CONDITION_OPS = frozenset(
    {"and", "or", "eq", "equals", "neq", "not_equals", "contains", "empty", "is_empty", "not_empty", "is_not_empty", "changed"}
)


def payload_matches_conditions(
    payload: dict[str, Any], conditions: dict[str, Any] | None
) -> bool:
    """Evaluate workflow definition conditions against an event payload."""
    if not conditions:
        return True
    op = str(conditions.get("op") or "and").lower()
    rules = conditions.get("rules") or []
    if not isinstance(rules, list) or not rules:
        return True

    def match_rule(rule: dict[str, Any]) -> bool:
        field = str(rule.get("field") or "")
        cmp = str(rule.get("op") or "eq").lower()
        expected = rule.get("value")
        actual = payload.get(field)
        if cmp in {"eq", "equals"}:
            return str(actual).lower() == str(expected).lower()
        if cmp in {"neq", "not_equals"}:
            return str(actual).lower() != str(expected).lower()
        if cmp == "contains":
            return str(expected).lower() in str(actual or "").lower()
        if cmp in {"empty", "is_empty"}:
            return actual is None or str(actual).strip() == ""
        if cmp in {"not_empty", "is_not_empty"}:
            return actual is not None and str(actual).strip() != ""
        if cmp == "changed":
            changed = payload.get("changed_fields") or []
            if isinstance(changed, list) and field:
                return field in changed
            return bool(payload.get(f"{field}_changed"))
        return True

    results = [match_rule(r) for r in rules if isinstance(r, dict)]
    if not results:
        return True
    if op == "or":
        return any(results)
    return all(results)


def _has_trigger_graph(graph: Any) -> bool:
    if not isinstance(graph, dict):
        return False
    nodes = graph.get("nodes")
    if not isinstance(nodes, list):
        return False
    for n in nodes:
        if not isinstance(n, dict):
            continue
        if str(n.get("id") or "") == "trigger":
            return True
        data = n.get("data") if isinstance(n.get("data"), dict) else {}
        if data.get("kind") == "trigger":
            return True
    return False


def _real_actions(actions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Actions that count toward a publishable workflow (excludes empty-flow filler)."""
    real: list[dict[str, Any]] = []
    for a in actions:
        atype = str(a.get("type") or "")
        params = a.get("params") if isinstance(a.get("params"), dict) else {}
        if atype == "log" and str(params.get("message") or "") in {
            "empty flow",
            "logged",
        }:
            continue
        if atype == "end" and not params:
            continue
        real.append(a)
    return real


def validate_definition(
    definition: dict[str, Any], *, allow_empty_actions: bool = False
) -> dict[str, Any]:
    if not isinstance(definition, dict):
        raise HTTPException(status_code=400, detail="definition must be an object")
    actions = definition.get("actions")
    if actions is None:
        actions = []
    if not isinstance(actions, list):
        raise HTTPException(status_code=400, detail="definition.actions must be a list")

    graph = definition.get("graph")
    if not actions and not (
        allow_empty_actions and _has_trigger_graph(graph)
    ):
        # Trigger-only drafts need an explicit graph with a trigger node.
        if not _has_trigger_graph(graph):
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
    out: dict[str, Any] = {"actions": normalized}
    conditions = definition.get("conditions")
    if conditions is not None:
        if not isinstance(conditions, dict):
            raise HTTPException(status_code=400, detail="definition.conditions must be an object")
        rules = conditions.get("rules") or []
        if rules and not isinstance(rules, list):
            raise HTTPException(status_code=400, detail="conditions.rules must be a list")
        out["conditions"] = {
            "op": str(conditions.get("op") or "and").lower(),
            "rules": [
                {
                    "field": str(r.get("field") or ""),
                    "op": str(r.get("op") or "eq").lower(),
                    "value": r.get("value"),
                }
                for r in rules
                if isinstance(r, dict)
            ],
        }
    # Visual canvas payload (HubSpot-style editor). Stored as-is after light checks.
    if graph is not None:
        if not isinstance(graph, dict):
            raise HTTPException(status_code=400, detail="definition.graph must be an object")
        nodes = graph.get("nodes")
        edges = graph.get("edges")
        if nodes is not None and not isinstance(nodes, list):
            raise HTTPException(status_code=400, detail="graph.nodes must be a list")
        if edges is not None and not isinstance(edges, list):
            raise HTTPException(status_code=400, detail="graph.edges must be a list")
        out["graph"] = {
            "nodes": nodes if isinstance(nodes, list) else [],
            "edges": edges if isinstance(edges, list) else [],
            "viewport": graph.get("viewport")
            if isinstance(graph.get("viewport"), dict)
            else None,
        }
    return out


async def create_workflow(
    session: AsyncSession,
    *,
    tenant_id: str,
    name: str,
    trigger_type: str,
    description: str | None = None,
    definition: dict[str, Any] | None = None,
    created_in: str | None = "workflows",
    folder_id: UUID | None = None,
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
        created_in=(created_in or "workflows").strip()[:64],
        folder_id=folder_id,
    )
    session.add(wf)
    await session.flush()
    raw_def = definition or {"actions": [{"type": "log"}]}
    version = WorkflowVersion(
        tenant_id=tenant_id,
        workflow_id=wf.id,
        version=1,
        definition=validate_definition(raw_def, allow_empty_actions=True),
    )
    session.add(version)
    await session.flush()
    return wf, version


async def clone_workflow(
    session: AsyncSession,
    *,
    workflow: Workflow,
    name: str | None = None,
) -> tuple[Workflow, WorkflowVersion]:
    version = await session.scalar(
        select(WorkflowVersion)
        .where(WorkflowVersion.workflow_id == workflow.id)
        .order_by(WorkflowVersion.version.desc())
        .limit(1)
    )
    definition = version.definition if version else {"actions": [{"type": "log"}]}
    return await create_workflow(
        session,
        tenant_id=workflow.tenant_id,
        name=(name or f"Copy of {workflow.name}").strip(),
        trigger_type=workflow.trigger_type,
        description=workflow.description,
        definition=definition if isinstance(definition, dict) else {"actions": [{"type": "log"}]},
        created_in=workflow.created_in or "workflows",
        folder_id=workflow.folder_id,
    )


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
        definition=validate_definition(definition, allow_empty_actions=True),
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
    actions = (
        version.definition.get("actions")
        if isinstance(version.definition, dict)
        else []
    )
    if not isinstance(actions, list):
        actions = []
    if not _real_actions([a for a in actions if isinstance(a, dict)]):
        raise HTTPException(
            status_code=400,
            detail="Add at least one action before publishing",
        )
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

    if atype == "task.create":
        from app.db.models.crm_task import CrmTask

        title = str(params.get("title") or payload.get("title") or "Follow up").strip()
        contact_id = params.get("contact_id") or payload.get("contact_id")
        task = CrmTask(
            tenant_id=tenant_id,
            title=title[:255],
            body=str(params.get("body") or "")[:4000] or None,
            contact_id=UUID(str(contact_id)) if contact_id else None,
            priority=str(params.get("priority") or "medium")[:16],
            status="not_started",
            task_type=str(params.get("task_type") or "todo")[:16],
        )
        session.add(task)
        await session.flush()
        return {"type": atype, "ok": True, "task_id": str(task.id)}

    if atype in {"crm.log_activity", "activity.create", "notification.create"}:
        from app.crm.service import append_activity

        contact_id = params.get("contact_id") or payload.get("contact_id")
        if not contact_id:
            return {"type": atype, "ok": False, "error": "contact_id missing"}
        activity = await append_activity(
            session,
            tenant_id=tenant_id,
            contact_id=UUID(str(contact_id)),
            company_id=(
                UUID(str(params["company_id"]))
                if params.get("company_id")
                else (
                    UUID(str(payload["company_id"]))
                    if payload.get("company_id")
                    else None
                )
            ),
            activity_type=str(
                params.get("activity_type")
                or ("note" if atype != "notification.create" else "system")
            )[:32],
            subject=str(
                params.get("subject")
                or params.get("message")
                or "Workflow activity"
            )[:255],
            body=str(params.get("body") or params.get("message") or "") or None,
            source_type="workflow",
            metadata={"workflow": True, "action": atype},
        )
        return {"type": atype, "ok": True, "activity_id": str(activity.id)}

    if atype == "crm.assign_owner":
        owner_id = params.get("owner_user_id") or payload.get("owner_user_id")
        aggregate = str(params.get("aggregate_type") or payload.get("aggregate_type") or "")
        aggregate_id = params.get("aggregate_id") or payload.get("aggregate_id")
        if not owner_id or not aggregate_id:
            return {"type": atype, "ok": False, "error": "owner_user_id/aggregate_id missing"}
        from app.db.models.company import Company
        from app.db.models.contact import Contact
        from app.db.models.deal import Deal

        target = None
        if aggregate == "company":
            target = await session.get(Company, UUID(str(aggregate_id)))
        elif aggregate == "deal":
            target = await session.get(Deal, UUID(str(aggregate_id)))
        else:
            target = await session.get(Contact, UUID(str(aggregate_id)))
            aggregate = "contact"
        if target is None or getattr(target, "tenant_id", None) != tenant_id:
            return {"type": atype, "ok": False, "error": f"{aggregate} not found"}
        target.owner_user_id = UUID(str(owner_id))
        target.updated_at = datetime.now(timezone.utc)
        return {
            "type": atype,
            "ok": True,
            "aggregate_type": aggregate,
            "aggregate_id": str(aggregate_id),
            "owner_user_id": str(owner_id),
        }

    if atype == "crm.update_property":
        field = str(params.get("field") or "").strip()
        value = params.get("value")
        aggregate = str(params.get("aggregate_type") or payload.get("aggregate_type") or "contact")
        aggregate_id = params.get("aggregate_id") or payload.get("aggregate_id") or payload.get("contact_id")
        if not field or not aggregate_id:
            return {"type": atype, "ok": False, "error": "field/aggregate_id missing"}
        from app.db.models.company import Company
        from app.db.models.contact import Contact
        from app.db.models.deal import Deal
        from app.db.models.lead import Lead

        model_map = {
            "contact": Contact,
            "company": Company,
            "deal": Deal,
            "lead": Lead,
        }
        model = model_map.get(aggregate)
        if model is None:
            return {"type": atype, "ok": False, "error": "unsupported aggregate"}
        target = await session.get(model, UUID(str(aggregate_id)))
        if target is None or target.tenant_id != tenant_id:
            return {"type": atype, "ok": False, "error": f"{aggregate} not found"}
        if not hasattr(target, field) or field in {"id", "tenant_id"}:
            return {"type": atype, "ok": False, "error": f"invalid field: {field}"}
        setattr(target, field, value)
        if hasattr(target, "updated_at"):
            target.updated_at = datetime.now(timezone.utc)
        return {"type": atype, "ok": True, "field": field, "aggregate_id": str(aggregate_id)}

    if atype == "email.send":
        from app.emailing.service import create_tracked_email

        contact_id = params.get("contact_id") or payload.get("contact_id")
        to_address = params.get("to") or payload.get("email") or payload.get("to")
        subject = str(params.get("subject") or "Follow up")[:512]
        body_html = params.get("body_html") or params.get("body")
        body_text = params.get("body_text") or (
            str(body_html) if isinstance(body_html, str) else None
        )
        if not to_address and contact_id:
            from app.db.models.contact import Contact

            contact = await session.get(Contact, UUID(str(contact_id)))
            if contact and contact.tenant_id == tenant_id:
                to_address = contact.email
        if not to_address:
            return {"type": atype, "ok": False, "error": "recipient missing"}
        msg = await create_tracked_email(
            session,
            tenant_id=tenant_id,
            to_addresses=str(to_address),
            subject=subject,
            body_html=str(body_html) if body_html else None,
            body_text=str(body_text) if body_text else None,
            contact_id=UUID(str(contact_id)) if contact_id else None,
            company_id=(
                UUID(str(payload["company_id"])) if payload.get("company_id") else None
            ),
            deal_id=UUID(str(payload["deal_id"])) if payload.get("deal_id") else None,
            provider="log",
            status="logged",
            metadata={"workflow": True},
        )
        return {"type": atype, "ok": True, "email_id": str(msg.id)}

    if atype == "delay":
        # Synchronous runner records delay intent; scheduled waits belong in job queue.
        amount = params.get("amount") or params.get("value") or 0
        unit = str(params.get("unit") or "minutes")
        return {
            "type": atype,
            "ok": True,
            "deferred": True,
            "amount": amount,
            "unit": unit,
            "message": f"Delay {amount} {unit} recorded",
        }

    if atype == "branch.if_else":
        branch_conditions = params.get("conditions")
        matched = payload_matches_conditions(payload, branch_conditions if isinstance(branch_conditions, dict) else None)
        return {
            "type": atype,
            "ok": True,
            "branch": "then" if matched else "else",
            "matched": matched,
        }

    if atype == "end":
        return {"type": atype, "ok": True, "message": "end"}

    if atype == "agent.run":
        from app.agents.hub_service import run_agent_test
        from app.db.models.agent import Agent

        agent_id = params.get("agent_id") or payload.get("agent_id")
        prompt = str(
            params.get("prompt")
            or params.get("message")
            or payload.get("prompt")
            or "Run workflow agent step"
        )
        if not agent_id:
            return {"type": atype, "ok": False, "error": "agent_id required"}
        agent = await session.get(Agent, UUID(str(agent_id)))
        if agent is None or agent.tenant_id != tenant_id:
            return {"type": atype, "ok": False, "error": "agent not found"}
        execution = await run_agent_test(
            session,
            tenant_id=tenant_id,
            agent=agent,
            prompt=prompt,
        )
        return {
            "type": atype,
            "ok": True,
            "execution_id": str(execution.id),
            "status": execution.status,
            "output": execution.output_json,
        }

    if atype == "approval.request":
        from uuid import uuid4

        from app.db.models.agent_hub import AgentInboxItem

        title = str(params.get("title") or "Workflow approval required")[:255]
        body = params.get("body") or params.get("message") or "A workflow step needs approval."
        item = AgentInboxItem(
            id=uuid4(),
            tenant_id=tenant_id,
            kind="approval",
            status="pending",
            title=title,
            body=str(body)[:4000],
            channel="workflow",
            href=params.get("href"),
            payload_json={"workflow_payload": payload, "params": params},
        )
        session.add(item)
        await session.flush()
        return {
            "type": atype,
            "ok": True,
            "approval_id": str(item.id),
            "status": "pending",
            "deferred": True,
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
    condition_matcher: Any | None = None,
) -> list[WorkflowRun]:
    if trigger_type not in TRIGGER_TYPES:
        return []
    matcher = condition_matcher or payload_matches_conditions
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
        conditions = (version.definition or {}).get("conditions")
        if not matcher(payload, conditions):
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
