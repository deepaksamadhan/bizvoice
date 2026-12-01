"""Agent Hub domain services: installs, executions, attention sync, inbox."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.agent import Agent
from app.db.models.agent_hub import (
    AgentAttentionItem,
    AgentExecution,
    AgentHubInstall,
    AgentInboxItem,
)
from app.db.models.company import Company
from app.db.models.contact import Contact
from app.db.models.deal import Deal
from app.db.models.knowledge_source import KnowledgeSource
from app.db.models.workflow import WorkflowRun


OBJECTIVE_LABELS = {
    "build_demand": "Build demand",
    "win_deals": "Win deals",
    "delight_customers": "Delight customers",
    "scale_growth": "Scale growth",
}

MARKETPLACE_DEFAULTS: dict[str, dict[str, Any]] = {
    "prospecting": {
        "name": "Prospecting agent",
        "category": "prospecting",
        "objective": "win_deals",
        "description": "Identify recommended companies and draft outreach for approval.",
        "channel": "crm",
    },
    "nurture": {
        "name": "Nurture agent",
        "category": "nurture",
        "objective": "build_demand",
        "description": "Find contacts needing follow-up and prepare nurture messages.",
        "channel": "crm",
    },
    "campaign": {
        "name": "Campaign agent",
        "category": "campaign",
        "objective": "build_demand",
        "description": "Help create multi-channel campaigns and review performance.",
        "channel": "crm",
    },
    "content": {
        "name": "Content creation agent",
        "category": "content",
        "objective": "build_demand",
        "description": "Draft campaign content and email bodies for review.",
        "channel": "crm",
    },
    "deal_progression": {
        "name": "Deal progression agent",
        "category": "deal_progression",
        "objective": "win_deals",
        "description": "Highlight open deals that need stage or amount updates.",
        "channel": "crm",
    },
    "customer": {
        "name": "Customer support agent",
        "category": "customer",
        "objective": "delight_customers",
        "description": "Resolve inbox conversations and support tickets.",
        "channel": "inbox",
    },
    "knowledge": {
        "name": "Knowledge base agent",
        "category": "knowledge",
        "objective": "delight_customers",
        "description": "Keep answers grounded in your knowledge sources.",
        "channel": "knowledge",
    },
    "data": {
        "name": "Data agent",
        "category": "data",
        "objective": "scale_growth",
        "description": "Flag incomplete CRM records that block forecasting.",
        "channel": "crm",
    },
    "revenue": {
        "name": "Revenue agent",
        "category": "revenue",
        "objective": "scale_growth",
        "description": "Monitor open pipeline and deals missing amounts.",
        "channel": "crm",
    },
    "aeo": {
        "name": "AEO",
        "category": "aeo",
        "objective": "build_demand",
        "description": "Improve your brand's visibility across AI-powered search.",
        "channel": "crm",
    },
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


_SOURCE_LABELS = {
    "inbox": "Inbox",
    "test": "Test",
    "breeze": "Breeze Studio",
    "breeze_assistant": "Breeze Studio",
    "automation": "Automation",
    "workflow": "Automation",
    "crm_card": "CRM card",
    "manual": "Inbox",
}


def execution_item(
    row: AgentExecution,
    *,
    agent_name: str | None = None,
) -> dict[str, Any]:
    out = row.output_json if isinstance(row.output_json, dict) else {}
    inp = row.input_json if isinstance(row.input_json, dict) else {}
    title = out.get("title") or inp.get("title")
    unread = out.get("unread")
    if unread is None:
        unread = True
    visibility = out.get("visibility") or "private"
    shared_ids = out.get("shared_with_user_ids") or []
    return {
        "id": str(row.id),
        "agent_id": str(row.agent_id) if row.agent_id else None,
        "marketplace_id": row.marketplace_id,
        "workflow_run_id": str(row.workflow_run_id) if row.workflow_run_id else None,
        "status": row.status,
        "trigger_type": row.trigger_type,
        "title": title,
        "unread": bool(unread),
        "agent_name": agent_name,
        "source": _SOURCE_LABELS.get(row.trigger_type, row.trigger_type),
        "visibility": visibility,
        "shared_with_me": False,
        "shared_with_user_ids": shared_ids if isinstance(shared_ids, list) else [],
        "created_by_user_id": (
            str(row.created_by_user_id) if row.created_by_user_id else None
        ),
        "input_json": row.input_json,
        "output_json": row.output_json,
        "error": row.error,
        "model_provider": row.model_provider,
        "model_name": row.model_name,
        "tokens_in": row.tokens_in,
        "tokens_out": row.tokens_out,
        "cost_usd": row.cost_usd,
        "duration_ms": row.duration_ms,
        "started_at": row.started_at.isoformat() if row.started_at else None,
        "finished_at": row.finished_at.isoformat() if row.finished_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def attention_item(row: AgentAttentionItem) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "kind": row.kind,
        "severity": row.severity,
        "status": row.status,
        "title": row.title,
        "description": row.description,
        "recommended_action": row.recommended_action,
        "href": row.href,
        "source_type": row.source_type,
        "source_id": row.source_id,
        "agent_id": str(row.agent_id) if row.agent_id else None,
        "execution_id": str(row.execution_id) if row.execution_id else None,
        "workflow_run_id": str(row.workflow_run_id) if row.workflow_run_id else None,
        "assignee_user_id": str(row.assignee_user_id) if row.assignee_user_id else None,
        "meta_json": row.meta_json,
        "resolved_at": row.resolved_at.isoformat() if row.resolved_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def inbox_item(row: AgentInboxItem) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "kind": row.kind,
        "status": row.status,
        "title": row.title,
        "body": row.body,
        "channel": row.channel,
        "agent_id": str(row.agent_id) if row.agent_id else None,
        "execution_id": str(row.execution_id) if row.execution_id else None,
        "conversation_id": str(row.conversation_id) if row.conversation_id else None,
        "assignee_user_id": str(row.assignee_user_id) if row.assignee_user_id else None,
        "payload_json": row.payload_json,
        "href": row.href,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "resolved_at": row.resolved_at.isoformat() if row.resolved_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


async def get_or_create_install(
    db: AsyncSession, tenant_id: str, marketplace_id: str
) -> AgentHubInstall:
    row = await db.scalar(
        select(AgentHubInstall).where(
            AgentHubInstall.tenant_id == tenant_id,
            AgentHubInstall.marketplace_id == marketplace_id,
        )
    )
    if row:
        return row
    row = AgentHubInstall(
        id=uuid4(),
        tenant_id=tenant_id,
        marketplace_id=marketplace_id,
        status="inactive",
        config_json={},
    )
    db.add(row)
    await db.flush()
    return row


async def activate_marketplace_agent(
    db: AsyncSession,
    *,
    tenant_id: str,
    marketplace_id: str,
    user_id: UUID | None = None,
) -> tuple[AgentHubInstall, Agent]:
    meta = MARKETPLACE_DEFAULTS.get(marketplace_id)
    if not meta:
        raise ValueError(f"Unknown marketplace agent: {marketplace_id}")

    install = await get_or_create_install(db, tenant_id, marketplace_id)
    if install.agent_id:
        agent = await db.get(Agent, install.agent_id)
        if agent and agent.tenant_id == tenant_id:
            agent.is_active = True
            agent.hub_status = "active"
            install.status = "active"
            await db.flush()
            return install, agent

    agent = Agent(
        id=uuid4(),
        tenant_id=tenant_id,
        name=meta["name"],
        description=meta["description"],
        category=meta["category"],
        objective=meta["objective"],
        agent_kind="marketplace",
        hub_status="active",
        channel=meta["channel"],
        execution_mode="ai",
        system_prompt=(
            f"You are the {meta['name']} for this CRM tenant. "
            f"{meta['description']} Always respect permissions and request human "
            "approval for outbound customer messages."
        ),
        is_active=True,
        is_default=False,
        tools_json={"marketplace_id": marketplace_id},
    )
    db.add(agent)
    await db.flush()
    install.agent_id = agent.id
    install.status = "active"
    await db.flush()
    return install, agent


async def deactivate_marketplace_agent(
    db: AsyncSession, *, tenant_id: str, marketplace_id: str
) -> AgentHubInstall:
    install = await get_or_create_install(db, tenant_id, marketplace_id)
    install.status = "inactive"
    if install.agent_id:
        agent = await db.get(Agent, install.agent_id)
        if agent and agent.tenant_id == tenant_id:
            agent.is_active = False
            agent.hub_status = "inactive"
    await db.flush()
    return install


async def create_hub_agent(
    db: AsyncSession,
    *,
    tenant_id: str,
    name: str,
    description: str | None = None,
    objective: str = "win_deals",
    category: str | None = None,
    system_prompt: str | None = None,
    channel: str = "crm",
    publish: bool = False,
    plan: dict[str, Any] | None = None,
    tools_json: dict[str, Any] | list | None = None,
) -> Agent:
    plan_payload = plan or {}
    base_tools: dict[str, Any] = {}
    if isinstance(tools_json, dict):
        base_tools = dict(tools_json)
    elif tools_json is not None:
        base_tools = {"legacy_tools": tools_json}
    if plan_payload:
        base_tools["plan"] = plan_payload

    agent = Agent(
        id=uuid4(),
        tenant_id=tenant_id,
        name=name.strip(),
        description=description,
        category=category or objective,
        objective=objective if objective in OBJECTIVE_LABELS else "win_deals",
        agent_kind="hub",
        hub_status="active" if publish else "draft",
        channel=channel,
        execution_mode="ai",
        system_prompt=system_prompt
        or f"You are {name}, a CRM AI agent. Be precise, cite CRM facts, and escalate when unsure.",
        is_active=bool(publish),
        is_default=False,
        tools_json=base_tools or None,
    )
    db.add(agent)
    await db.flush()
    return agent


async def update_hub_agent(
    db: AsyncSession,
    *,
    agent: Agent,
    name: str | None = None,
    description: str | None = None,
    objective: str | None = None,
    category: str | None = None,
    system_prompt: str | None = None,
    hub_status: str | None = None,
    is_active: bool | None = None,
    plan: dict[str, Any] | None = None,
    publish: bool | None = None,
) -> Agent:
    if name is not None:
        agent.name = name.strip()
    if description is not None:
        agent.description = description
    if objective is not None and objective in OBJECTIVE_LABELS:
        agent.objective = objective
    if category is not None:
        agent.category = category
    if system_prompt is not None:
        agent.system_prompt = system_prompt
    if hub_status is not None:
        agent.hub_status = hub_status
    if is_active is not None:
        agent.is_active = is_active
    if publish is True:
        agent.hub_status = "active"
        agent.is_active = True
    if plan is not None:
        tools = dict(agent.tools_json) if isinstance(agent.tools_json, dict) else {}
        tools["plan"] = plan
        agent.tools_json = tools
    await db.flush()
    return agent


def _plan_from_agent(agent: Agent) -> dict[str, Any]:
    tools = agent.tools_json if isinstance(agent.tools_json, dict) else {}
    plan = tools.get("plan")
    return plan if isinstance(plan, dict) else {}


async def run_agent_test(
    db: AsyncSession,
    *,
    tenant_id: str,
    agent: Agent,
    prompt: str,
    user_id: UUID | None = None,
    inputs: dict[str, Any] | None = None,
    simulated: bool = True,
) -> AgentExecution:
    started = _now()
    plan = _plan_from_agent(agent)
    input_payload: dict[str, Any] = {"prompt": prompt, "simulated": simulated}
    if inputs:
        input_payload["inputs"] = inputs

    execution = AgentExecution(
        id=uuid4(),
        tenant_id=tenant_id,
        agent_id=agent.id,
        marketplace_id=(
            (agent.tools_json or {}).get("marketplace_id")
            if isinstance(agent.tools_json, dict)
            else None
        ),
        status="running",
        trigger_type="test",
        input_json=input_payload,
        model_provider="bizvoice",
        model_name="deterministic-hub-v1",
        started_at=started,
        created_by_user_id=user_id,
    )
    db.add(execution)
    await db.flush()

    selected = None
    if inputs:
        selected = inputs.get("selected_companies") or inputs.get("company") or inputs.get("label")
    selected_label = str(selected or prompt.strip() or "Selected input")

    activity = [
        {
            "id": "recv",
            "kind": "input",
            "label": "Received user input",
            "detail": selected_label,
            "duration_ms": 0,
        },
        {
            "id": "reason_1",
            "kind": "reasoning",
            "label": "Reasoning gathering company information",
            "detail": None,
            "duration_ms": 400,
        },
        {
            "id": "read_fields",
            "kind": "crm_read",
            "label": "Read company fields from CRM",
            "detail": "1 record",
            "duration_ms": 1000,
        },
        {
            "id": "research",
            "kind": "research",
            "label": "Research public sources to verify company details",
            "detail": agent.name,
            "duration_ms": 1200,
        },
        {
            "id": "reason_2",
            "kind": "reasoning",
            "label": "Reasoning gathering current values",
            "detail": None,
            "duration_ms": 300,
        },
        {
            "id": "prepare",
            "kind": "reasoning",
            "label": "Preparing next steps",
            "detail": None,
            "duration_ms": 200,
        },
    ]

    write_actions = [
        a
        for a in (plan.get("actions") or [])
        if isinstance(a, dict) and a.get("approval_required")
    ]
    outputs: list[dict[str, Any]] = [
        {
            "field": "industry",
            "proposed": "Software",
            "status": "proposed",
        },
        {
            "field": "website",
            "proposed": "https://example.com",
            "status": "proposed",
        },
    ]
    if write_actions:
        activity.append(
            {
                "id": "approval",
                "kind": "approval",
                "label": "Write to CRM — approval required",
                "detail": "Simulated test does not write records",
                "duration_ms": 0,
            }
        )

    reply = (
        f"[{agent.name}] Simulated test completed.\n\n"
        f"Input: {selected_label}\n"
        f"Goal: {agent.description or 'Run agent instructions'}\n"
        f"{'CRM writes require approval and were not applied in this simulation.' if write_actions else 'No approval-gated writes configured.'}"
    )
    finished = _now()
    execution.status = "succeeded"
    execution.output_json = {
        "reply": reply,
        "mode": "simulated_test" if simulated else "live_test",
        "activity": activity,
        "outputs": outputs,
        "plan": plan,
    }
    execution.tokens_in = max(1, len(prompt) // 4)
    execution.tokens_out = max(1, len(reply) // 4)
    execution.cost_usd = 0.0
    execution.duration_ms = int((finished - started).total_seconds() * 1000) or sum(
        int(s.get("duration_ms") or 0) for s in activity
    )
    execution.finished_at = finished
    await db.flush()

    # Simulated tests stay out of Agent Inbox (HubSpot behavior)
    if not simulated:
        db.add(
            AgentInboxItem(
                id=uuid4(),
                tenant_id=tenant_id,
                kind="notification",
                status="resolved",
                title=f"Test run completed — {agent.name}",
                body=reply[:2000],
                channel="agent_hub",
                agent_id=agent.id,
                execution_id=execution.id,
                href=f"/app/agent-hub/agents/{agent.id}?mode=test",
                resolved_at=finished,
            )
        )
        await db.flush()
    return execution


async def run_hub_agent(
    db: AsyncSession,
    *,
    tenant_id: str,
    agent: Agent,
    prompt: str,
    user_id: UUID | None = None,
    inputs: dict[str, Any] | None = None,
    trigger_type: str = "inbox",
) -> AgentExecution:
    """Inbox / production-style run: creates AgentExecution + Inbox item (+ attention if approval)."""
    started = _now()
    plan = _plan_from_agent(agent)
    write_actions = [
        a
        for a in (plan.get("actions") or [])
        if isinstance(a, dict) and a.get("approval_required")
    ]
    title = f"{agent.name} run"
    if inputs:
        selected = (
            inputs.get("selected_companies")
            or inputs.get("company")
            or inputs.get("label")
            or inputs.get("prompt")
        )
        if selected:
            title = f"{agent.name} — {str(selected)[:80]}"

    input_payload: dict[str, Any] = {
        "prompt": prompt,
        "title": title,
        "trigger_type": trigger_type,
    }
    if inputs:
        input_payload["inputs"] = inputs

    execution = AgentExecution(
        id=uuid4(),
        tenant_id=tenant_id,
        agent_id=agent.id,
        marketplace_id=(
            (agent.tools_json or {}).get("marketplace_id")
            if isinstance(agent.tools_json, dict)
            else None
        ),
        status="running",
        trigger_type=trigger_type or "inbox",
        input_json=input_payload,
        model_provider="bizvoice",
        model_name="deterministic-hub-v1",
        started_at=started,
        created_by_user_id=user_id,
    )
    db.add(execution)
    await db.flush()

    selected_label = str(
        (inputs or {}).get("selected_companies")
        or (inputs or {}).get("company")
        or prompt.strip()
        or "Selected input"
    )
    activity = [
        {
            "id": "recv",
            "kind": "input",
            "label": "Received user input",
            "detail": selected_label,
            "duration_ms": 0,
        },
        {
            "id": "reason_1",
            "kind": "reasoning",
            "label": "Thinking through instructions and available context",
            "detail": None,
            "duration_ms": 500,
        },
        {
            "id": "context",
            "kind": "context",
            "label": "Referenced business context",
            "detail": f"{len(plan.get('context') or [])} context sources",
            "duration_ms": 400,
        },
        {
            "id": "actions",
            "kind": "action",
            "label": "Prepared configured actions",
            "detail": f"{len(plan.get('actions') or [])} actions",
            "duration_ms": 600,
        },
    ]
    outputs: list[dict[str, Any]] = [
        {"field": "summary", "proposed": f"Completed run for {selected_label}", "status": "proposed"},
    ]
    if write_actions:
        activity.append(
            {
                "id": "approval",
                "kind": "approval",
                "label": "Write action — needs approval",
                "detail": ", ".join(
                    str(a.get("label") or "Write") for a in write_actions[:3]
                ),
                "duration_ms": 0,
            }
        )
        outputs.append(
            {
                "field": "crm_write",
                "proposed": "Pending approval before CRM write",
                "status": "needs_approval",
            }
        )

    reply = (
        f"[{agent.name}] Run completed.\n\n"
        f"Input: {selected_label}\n"
        f"Source: {_SOURCE_LABELS.get(trigger_type, trigger_type)}\n"
        + (
            "CRM writes require approval before applying."
            if write_actions
            else "No approval-gated writes were required."
        )
    )
    finished = _now()
    final_status = "needs_approval" if write_actions else "succeeded"
    execution.status = final_status
    execution.output_json = {
        "title": title,
        "unread": True,
        "reply": reply,
        "text": reply,
        "summary": reply.split("\n\n")[0],
        "mode": "inbox_run",
        "activity": activity,
        "outputs": outputs,
        "sources": [
            {"label": "Agent instructions", "kind": "instructions"},
            {"label": "Business context", "kind": "context"},
        ],
        "plan": plan,
        "estimated_credits": max(1, (len(prompt) + len(reply)) // 200),
    }
    execution.tokens_in = max(1, len(prompt) // 4)
    execution.tokens_out = max(1, len(reply) // 4)
    execution.cost_usd = round((execution.tokens_in + execution.tokens_out) * 0.000002, 6)
    execution.duration_ms = int((finished - started).total_seconds() * 1000) or sum(
        int(s.get("duration_ms") or 0) for s in activity
    )
    execution.finished_at = finished
    await db.flush()

    inbox_status = "pending" if write_actions else "resolved"
    db.add(
        AgentInboxItem(
            id=uuid4(),
            tenant_id=tenant_id,
            kind="execution" if not write_actions else "approval",
            status=inbox_status,
            title=title,
            body=reply[:2000],
            channel="agent_inbox",
            agent_id=agent.id,
            execution_id=execution.id,
            href=f"/app/agent-hub/inbox?execution={execution.id}",
            payload_json={"unread": True, "trigger_type": trigger_type},
            resolved_at=None if write_actions else finished,
        )
    )
    if write_actions:
        await upsert_attention(
            db,
            tenant_id=tenant_id,
            kind="approval",
            source_type="agent_execution",
            source_id=str(execution.id),
            title=f"Approval needed — {agent.name}",
            description=reply[:500],
            recommended_action="Review proposed CRM writes in Agent Inbox",
            href=f"/app/agent-hub/inbox?execution={execution.id}",
            severity="high",
            agent_id=agent.id,
            execution_id=execution.id,
            meta_json={"actions": write_actions},
        )
    await db.flush()
    return execution


async def upsert_attention(
    db: AsyncSession,
    *,
    tenant_id: str,
    kind: str,
    source_type: str,
    source_id: str,
    title: str,
    description: str | None = None,
    recommended_action: str | None = None,
    href: str | None = None,
    severity: str = "medium",
    agent_id: UUID | None = None,
    execution_id: UUID | None = None,
    workflow_run_id: UUID | None = None,
    meta_json: dict | None = None,
) -> AgentAttentionItem:
    existing = await db.scalar(
        select(AgentAttentionItem).where(
            AgentAttentionItem.tenant_id == tenant_id,
            AgentAttentionItem.source_type == source_type,
            AgentAttentionItem.source_id == source_id,
            AgentAttentionItem.status.in_(("open", "in_progress")),
        )
    )
    if existing:
        existing.title = title
        existing.description = description
        existing.recommended_action = recommended_action
        existing.href = href
        existing.severity = severity
        existing.meta_json = meta_json
        await db.flush()
        return existing

    row = AgentAttentionItem(
        id=uuid4(),
        tenant_id=tenant_id,
        kind=kind,
        severity=severity,
        status="open",
        title=title,
        description=description,
        recommended_action=recommended_action,
        href=href,
        source_type=source_type,
        source_id=source_id,
        agent_id=agent_id,
        execution_id=execution_id,
        workflow_run_id=workflow_run_id,
        meta_json=meta_json,
    )
    db.add(row)
    await db.flush()
    return row


async def sync_attention_from_signals(db: AsyncSession, tenant_id: str) -> int:
    """Materialize CRM + workflow failure signals into attention items."""
    created = 0

    failed_runs = (
        await db.scalars(
            select(WorkflowRun)
            .where(
                WorkflowRun.tenant_id == tenant_id,
                WorkflowRun.status == "failed",
            )
            .order_by(WorkflowRun.started_at.desc())
            .limit(50)
        )
    ).all()
    for run in failed_runs:
        before = await db.scalar(
            select(AgentAttentionItem.id).where(
                AgentAttentionItem.tenant_id == tenant_id,
                AgentAttentionItem.source_type == "workflow_run",
                AgentAttentionItem.source_id == str(run.id),
                AgentAttentionItem.status.in_(("open", "in_progress")),
            )
        )
        await upsert_attention(
            db,
            tenant_id=tenant_id,
            kind="workflow_failure",
            source_type="workflow_run",
            source_id=str(run.id),
            title=f"Workflow run failed ({run.trigger_type})",
            description=run.error or "Workflow execution failed",
            recommended_action="Open the workflow, inspect the run log, then retry.",
            href=f"/app/workflows/{run.workflow_id}",
            severity="high",
            workflow_run_id=run.id,
            meta_json={"trigger_type": run.trigger_type, "status": run.status},
        )
        if not before:
            created += 1

    failed_execs = (
        await db.scalars(
            select(AgentExecution)
            .where(
                AgentExecution.tenant_id == tenant_id,
                AgentExecution.status == "failed",
            )
            .order_by(AgentExecution.created_at.desc())
            .limit(50)
        )
    ).all()
    for ex in failed_execs:
        before = await db.scalar(
            select(AgentAttentionItem.id).where(
                AgentAttentionItem.tenant_id == tenant_id,
                AgentAttentionItem.source_type == "agent_execution",
                AgentAttentionItem.source_id == str(ex.id),
                AgentAttentionItem.status.in_(("open", "in_progress")),
            )
        )
        await upsert_attention(
            db,
            tenant_id=tenant_id,
            kind="agent_failure",
            source_type="agent_execution",
            source_id=str(ex.id),
            title="Agent execution failed",
            description=ex.error or "Agent run failed",
            recommended_action="Review the execution detail, fix configuration, then retry.",
            href="/app/agent-hub/attention",
            severity="high",
            agent_id=ex.agent_id,
            execution_id=ex.id,
        )
        if not before:
            created += 1

    # Data quality signals
    n = int(
        await db.scalar(
            select(func.count())
            .select_from(Contact)
            .where(
                Contact.tenant_id == tenant_id,
                Contact.soft_deleted_at.is_(None),
                Contact.owner_user_id.is_(None),
            )
        )
        or 0
    )
    if n:
        await upsert_attention(
            db,
            tenant_id=tenant_id,
            kind="data_quality",
            source_type="crm",
            source_id="unowned_contacts",
            title=f"{n} unowned contact{'s' if n != 1 else ''}",
            description="Contacts without owners can be missed by follow-up agents.",
            recommended_action="Assign owners or create a routing workflow.",
            href="/app/contacts",
            severity="medium" if n < 10 else "high",
            meta_json={"count": n},
        )
        created += 1

    n_companies = int(
        await db.scalar(
            select(func.count())
            .select_from(Company)
            .where(
                Company.tenant_id == tenant_id,
                Company.soft_deleted_at.is_(None),
                Company.owner_user_id.is_(None),
            )
        )
        or 0
    )
    if n_companies:
        await upsert_attention(
            db,
            tenant_id=tenant_id,
            kind="data_quality",
            source_type="crm",
            source_id="unowned_companies",
            title=f"{n_companies} unowned compan{'ies' if n_companies != 1 else 'y'}",
            description="Companies without owners block prospecting ownership routing.",
            recommended_action="Assign company owners or enroll in a routing workflow.",
            href="/app/companies",
            severity="medium" if n_companies < 5 else "high",
            meta_json={"count": n_companies},
        )
        created += 1

    n_deals = int(
        await db.scalar(
            select(func.count())
            .select_from(Deal)
            .where(
                Deal.tenant_id == tenant_id,
                Deal.soft_deleted_at.is_(None),
                Deal.status == "open",
                or_(Deal.amount.is_(None), Deal.amount == 0),
            )
        )
        or 0
    )
    if n_deals:
        await upsert_attention(
            db,
            tenant_id=tenant_id,
            kind="data_quality",
            source_type="crm",
            source_id="deals_missing_amount",
            title=f"{n_deals} open deal{'s' if n_deals != 1 else ''} missing amount",
            description="Missing deal amounts reduce forecast quality for revenue agents.",
            recommended_action="Update deal amounts or pause affected deals.",
            href="/app/deals",
            severity="medium",
            meta_json={"count": n_deals},
        )
        created += 1

    n_ks = int(
        await db.scalar(
            select(func.count())
            .select_from(KnowledgeSource)
            .where(KnowledgeSource.tenant_id == tenant_id)
        )
        or 0
    )
    if n_ks == 0:
        await upsert_attention(
            db,
            tenant_id=tenant_id,
            kind="missing_context",
            source_type="knowledge",
            source_id="no_sources",
            title="No knowledge sources configured",
            description="Agents that rely on RAG have no grounded context yet.",
            recommended_action="Add documents or URLs in Agent Hub → Context.",
            href="/app/agent-hub/context",
            severity="medium",
        )
        created += 1

    # Pending inbox approvals → attention
    pending = (
        await db.scalars(
            select(AgentInboxItem).where(
                AgentInboxItem.tenant_id == tenant_id,
                AgentInboxItem.kind == "approval",
                AgentInboxItem.status == "pending",
            )
        )
    ).all()
    for item in pending:
        await upsert_attention(
            db,
            tenant_id=tenant_id,
            kind="approval",
            source_type="agent_inbox",
            source_id=str(item.id),
            title=item.title,
            description=item.body,
            recommended_action="Review and approve or reject in Agent Inbox.",
            href="/app/agent-hub/inbox",
            severity="high",
            agent_id=item.agent_id,
            execution_id=item.execution_id,
        )
        created += 1

    return created
