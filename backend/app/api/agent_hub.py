"""Agent Hub overview — HubSpot-style outcomes + marketplace + suggestions."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID, uuid4

from datetime import datetime as dt_cls

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.hub_service import (
    _plan_from_agent,
    activate_marketplace_agent,
    attention_item,
    create_hub_agent,
    deactivate_marketplace_agent,
    execution_item,
    inbox_item,
    run_agent_test,
    run_hub_agent,
    sync_attention_from_signals,
    update_hub_agent,
)
from app.auth.deps import AuthContext, get_auth_context
from app.auth.rbac import require_permission
from app.db.models.agent import Agent
from app.db.models.agent_hub import (
    AgentAttentionItem,
    AgentExecution,
    AgentHubInstall,
    AgentInboxItem,
)
from app.db.models.business_profile import BusinessProfile
from app.db.models.campaign import Campaign
from app.db.models.company import Company
from app.db.models.contact import Contact
from app.db.models.crm_activity import CrmActivity
from app.db.models.deal import Deal
from app.db.models.email_message import EmailMessage
from app.db.models.knowledge_source import KnowledgeSource
from app.db.models.support_ticket import SupportTicket
from app.db.models.workflow import Workflow, WorkflowRun
from app.deps import get_db

router = APIRouter(prefix="/v1/agent-hub", tags=["agent-hub"])

def _mp_href(marketplace_id: str) -> str:
    """HubSpot-style landing under Agent Hub (not a raw CRM deep-link)."""
    return f"/app/agent-hub/marketplace/{marketplace_id}"


# Extensible CRM AI agent marketplace (not voice Agent Studio rows).
MARKETPLACE_AGENTS = (
    {
        "id": "prospecting",
        "name": "Prospecting agent",
        "category": "win_deals",
        "description": "Identify recommended companies and draft outreach for approval.",
        "capabilities": ["company_scoring", "outreach_draft", "approval_required"],
        "href": _mp_href("prospecting"),
        "permission": "companies.read",
    },
    {
        "id": "nurture",
        "name": "Nurture agent",
        "category": "build_demand",
        "description": "Find contacts needing follow-up and prepare nurture messages.",
        "capabilities": ["follow_up_queue", "message_draft", "schedule_suggest"],
        "href": _mp_href("nurture"),
        "permission": "activities.read",
    },
    {
        "id": "campaign",
        "name": "Campaign agent",
        "category": "build_demand",
        "description": "Help create multi-channel campaigns and review performance.",
        "capabilities": ["audience_suggest", "campaign_draft", "analytics"],
        "href": _mp_href("campaign"),
        "permission": "campaigns.read",
    },
    {
        "id": "customer",
        "name": "Customer agent",
        "category": "delight_customers",
        "description": "Resolve inbox conversations and support tickets.",
        "capabilities": ["inbox", "tickets", "knowledge_grounding"],
        "href": _mp_href("customer"),
        "permission": "conversations.read",
    },
    {
        "id": "knowledge",
        "name": "Knowledge base agent",
        "category": "delight_customers",
        "description": "Keep answers grounded in your knowledge sources.",
        "capabilities": ["rag", "source_freshness"],
        "href": _mp_href("knowledge"),
        "permission": "knowledge.read",
    },
    {
        "id": "data",
        "name": "Data agent",
        "category": "scale_growth",
        "description": "Flag incomplete CRM records that block forecasting.",
        "capabilities": ["data_quality", "missing_fields"],
        "href": _mp_href("data"),
        "permission": "contacts.read",
    },
    {
        "id": "revenue",
        "name": "Revenue agent",
        "category": "scale_growth",
        "description": "Monitor open pipeline and deals missing amounts.",
        "capabilities": ["pipeline", "forecast_hygiene"],
        "href": _mp_href("revenue"),
        "permission": "deals.read",
    },
    {
        "id": "deal_progression",
        "name": "Deal progression",
        "category": "win_deals",
        "description": "Highlight open deals that need stage or amount updates.",
        "capabilities": ["stage_hygiene", "amount_check"],
        "href": _mp_href("deal_progression"),
        "permission": "deals.read",
    },
    {
        "id": "content",
        "name": "Content creation",
        "category": "build_demand",
        "description": "Draft campaign content and email bodies for review.",
        "capabilities": ["email_draft", "campaign_content"],
        "href": _mp_href("content"),
        "permission": "campaigns.write",
    },
    {
        "id": "aeo",
        "name": "AEO",
        "category": "build_demand",
        "description": "Improve your brand's visibility across AI-powered search.",
        "capabilities": ["aeo", "brand_visibility", "ai_search"],
        "href": _mp_href("aeo"),
        "permission": "campaigns.read",
    },
)


@router.get("/overview")
async def agent_hub_overview(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "agents.read")
    tid = ctx.tenant_id

    studio_agents = int(
        await db.scalar(
            select(func.count()).select_from(Agent).where(Agent.tenant_id == tid)
        )
        or 0
    )
    workflows_active = int(
        await db.scalar(
            select(func.count())
            .select_from(Workflow)
            .where(Workflow.tenant_id == tid, Workflow.status == "active")
        )
        or 0
    )
    workflow_runs_failed = int(
        await db.scalar(
            select(func.count())
            .select_from(WorkflowRun)
            .where(WorkflowRun.tenant_id == tid, WorkflowRun.status == "failed")
        )
        or 0
    )
    recommended = int(
        await db.scalar(
            select(func.count())
            .select_from(Company)
            .where(
                Company.tenant_id == tid,
                Company.soft_deleted_at.is_(None),
                Company.prospecting_recommended.is_(True),
            )
        )
        or 0
    )
    open_deals = int(
        await db.scalar(
            select(func.count())
            .select_from(Deal)
            .where(
                Deal.tenant_id == tid,
                Deal.soft_deleted_at.is_(None),
                Deal.status == "open",
            )
        )
        or 0
    )
    deals_missing_amount = int(
        await db.scalar(
            select(func.count())
            .select_from(Deal)
            .where(
                Deal.tenant_id == tid,
                Deal.soft_deleted_at.is_(None),
                Deal.status == "open",
                or_(Deal.amount.is_(None), Deal.amount == 0),
            )
        )
        or 0
    )
    unowned_contacts = int(
        await db.scalar(
            select(func.count())
            .select_from(Contact)
            .where(
                Contact.tenant_id == tid,
                Contact.soft_deleted_at.is_(None),
                Contact.owner_user_id.is_(None),
            )
        )
        or 0
    )
    unowned_companies = int(
        await db.scalar(
            select(func.count())
            .select_from(Company)
            .where(
                Company.tenant_id == tid,
                Company.soft_deleted_at.is_(None),
                Company.owner_user_id.is_(None),
            )
        )
        or 0
    )
    tickets_open = int(
        await db.scalar(
            select(func.count())
            .select_from(SupportTicket)
            .where(
                SupportTicket.tenant_id == tid,
                SupportTicket.status.in_(["open", "pending"]),
            )
        )
        or 0
    )
    knowledge_sources = int(
        await db.scalar(
            select(func.count())
            .select_from(KnowledgeSource)
            .where(KnowledgeSource.tenant_id == tid)
        )
        or 0
    )
    campaigns = int(
        await db.scalar(
            select(func.count())
            .select_from(Campaign)
            .where(Campaign.tenant_id == tid)
        )
        or 0
    )
    emails_sent = int(
        await db.scalar(
            select(func.count())
            .select_from(EmailMessage)
            .where(EmailMessage.tenant_id == tid)
        )
        or 0
    )
    emails_opened = int(
        await db.scalar(
            select(func.count())
            .select_from(EmailMessage)
            .where(
                EmailMessage.tenant_id == tid,
                EmailMessage.open_count > 0,
            )
        )
        or 0
    )
    open_rate = (
        round((emails_opened / emails_sent) * 100)
        if emails_sent
        else 0
    )
    nurture_activities = int(
        await db.scalar(
            select(func.count())
            .select_from(CrmActivity)
            .where(
                CrmActivity.tenant_id == tid,
                CrmActivity.activity_type.in_(
                    ["email", "email_open", "email_click", "task", "note"]
                ),
            )
        )
        or 0
    )

    metrics = {
        "studio_agents": studio_agents,
        "workflows_active": workflows_active,
        "workflow_runs_failed": workflow_runs_failed,
        "recommended_companies": recommended,
        "open_deals": open_deals,
        "deals_missing_amount": deals_missing_amount,
        "unowned_contacts": unowned_contacts,
        "unowned_companies": unowned_companies,
        "tickets_open": tickets_open,
        "knowledge_sources": knowledge_sources,
        "campaigns": campaigns,
        "email_open_rate_pct": open_rate,
        "nurture_touchpoints": nurture_activities,
    }

    metric_by_agent = {
        "prospecting": {
            "label": f"{recommended} recommended",
            "active": recommended > 0,
        },
        "nurture": {
            "label": f"{open_rate}% open rate" if emails_sent else f"{nurture_activities} touches",
            "active": nurture_activities > 0 or emails_sent > 0,
        },
        "campaign": {
            "label": f"{campaigns} campaigns",
            "active": campaigns > 0,
        },
        "content": {
            "label": f"{emails_sent} emails logged",
            "active": emails_sent > 0,
        },
        "deal_progression": {
            "label": f"{open_deals} open deals",
            "active": open_deals > 0,
        },
        "customer": {
            "label": f"{tickets_open} open tickets",
            "active": tickets_open > 0,
        },
        "knowledge": {
            "label": f"{knowledge_sources} sources",
            "active": knowledge_sources > 0,
        },
        "data": {
            "label": f"{unowned_contacts + unowned_companies + deals_missing_amount} gaps",
            "active": (unowned_contacts + unowned_companies + deals_missing_amount) > 0,
        },
        "revenue": {
            "label": f"{deals_missing_amount} missing amount",
            "active": deals_missing_amount > 0,
        },
    }

    installs = (
        await db.scalars(
            select(AgentHubInstall).where(AgentHubInstall.tenant_id == tid)
        )
    ).all()
    install_by_mp = {i.marketplace_id: i for i in installs}

    marketplace = []
    for agent in MARKETPLACE_AGENTS:
        m = metric_by_agent.get(agent["id"], {"label": "Ready", "active": False})
        inst = install_by_mp.get(agent["id"])
        enabled = bool(inst and inst.status == "active")
        marketplace.append(
            {
                **agent,
                "enabled": enabled,
                "install_status": inst.status if inst else "inactive",
                "agent_id": str(inst.agent_id) if inst and inst.agent_id else None,
                # Always open HubSpot-style landing; config is linked from there.
                "href": agent["href"],
                "metric_label": m["label"],
                "active": enabled or bool(m["active"]),
            }
        )

    by_cat: dict[str, list[dict]] = {}
    for a in marketplace:
        by_cat.setdefault(a["category"], []).append(a)

    outcomes = [
        {
            "id": "build_demand",
            "title": "Build demand",
            "goal": "Increase brand visibility",
            "icon": "megaphone",
            "agents": by_cat.get("build_demand", []),
        },
        {
            "id": "win_deals",
            "title": "Win deals",
            "goal": "Increase win rate improvement",
            "icon": "target",
            "agents": by_cat.get("win_deals", []),
        },
        {
            "id": "delight_customers",
            "title": "Delight customers",
            "goal": "Increase resolution rate",
            "icon": "heart",
            "agents": by_cat.get("delight_customers", []),
        },
        {
            "id": "scale_growth",
            "title": "Scale growth",
            "goal": "Increase net revenue retention",
            "icon": "trending",
            "agents": by_cat.get("scale_growth", []),
        },
    ]

    def _suggestion(
        sid: str,
        title: str,
        description: str,
        trigger_type: str,
        *,
        extra: dict | None = None,
    ) -> dict:
        item = {
            "id": sid,
            "kind": "workflow",
            "title": title,
            "description": description,
            "trigger_type": trigger_type,
            "template_id": sid,
            # Opens Agent Hub workflows with auto-create into the visual editor
            "href": f"/app/agent-hub/workflows?template={sid}&auto=1",
        }
        if extra:
            item.update(extra)
        return item

    suggestions = []
    if unowned_companies:
        suggestions.append(
            _suggestion(
                "route_unowned_companies",
                "Assign unowned companies and create follow-up",
                f"You have {unowned_companies} unowned compan"
                f"{'ies' if unowned_companies != 1 else 'y'} so ownership routing "
                "and a follow-up task can establish a clear next step.",
                "company.created",
            )
        )
    if unowned_contacts:
        suggestions.append(
            _suggestion(
                "route_unowned_contacts",
                "Assign unowned contacts",
                f"All {unowned_contacts} contact"
                f"{'s are' if unowned_contacts != 1 else ' is'} unowned so ownership "
                "routing can immediately create clear accountability for follow-up.",
                "contact.created",
            )
        )
        suggestions.append(
            _suggestion(
                "contact_lifecycle_review",
                "Review missing contact lifecycle",
                "The contact base has ownership gaps so establishing lifecycle "
                "ownership and review provides a practical foundation.",
                "contact.created",
            )
        )
    if deals_missing_amount:
        suggestions.append(
            _suggestion(
                "assign_deal_amounts",
                "Complete missing deal amounts",
                f"{deals_missing_amount} open deal"
                f"{'s lack' if deals_missing_amount != 1 else ' lacks'} an amount — "
                "a focused data-quality quick win for forecasting.",
                "deal.created",
            )
        )
        suggestions.append(
            _suggestion(
                "reengage_stale_deals",
                "Re-engage deals missing activity dates",
                "Create a task and summarized alert for timely human follow-up "
                "without changing deal stage.",
                "deal.updated",
            )
        )
    if not suggestions:
        suggestions = [
            _suggestion(
                "contact_created_task",
                "Create follow-up task when a contact is created",
                "Start with a predictable workflow from Agent Hub.",
                "contact.created",
            ),
            _suggestion(
                "deal_stage_notify",
                "Log activity when a deal stage changes",
                "Keep timelines updated automatically.",
                "deal.stage_changed",
            ),
            _suggestion(
                "email_opened_nurture",
                "Create a task when a tracked email is opened",
                "Act on engagement signals with nurture follow-up + approval.",
                "email.opened",
            ),
        ]

    open_attention = int(
        await db.scalar(
            select(func.count())
            .select_from(AgentAttentionItem)
            .where(
                AgentAttentionItem.tenant_id == tid,
                AgentAttentionItem.status.in_(("open", "in_progress")),
            )
        )
        or 0
    )
    if open_attention == 0:
        open_attention = (
            unowned_contacts
            + unowned_companies
            + deals_missing_amount
            + workflow_runs_failed
        )

    hub_agents = int(
        await db.scalar(
            select(func.count())
            .select_from(Agent)
            .where(
                Agent.tenant_id == tid,
                Agent.agent_kind.in_(("hub", "marketplace")),
            )
        )
        or 0
    )
    metrics["hub_agents"] = hub_agents
    metrics["executions_total"] = int(
        await db.scalar(
            select(func.count())
            .select_from(AgentExecution)
            .where(AgentExecution.tenant_id == tid)
        )
        or 0
    )
    metrics["executions_failed"] = int(
        await db.scalar(
            select(func.count())
            .select_from(AgentExecution)
            .where(
                AgentExecution.tenant_id == tid,
                AgentExecution.status == "failed",
            )
        )
        or 0
    )
    metrics["inbox_pending"] = int(
        await db.scalar(
            select(func.count())
            .select_from(AgentInboxItem)
            .where(
                AgentInboxItem.tenant_id == tid,
                AgentInboxItem.status == "pending",
            )
        )
        or 0
    )

    return {
        "metrics": metrics,
        "outcomes": outcomes,
        "marketplace": marketplace,
        "suggestions": suggestions[:6],
        "attention_count": open_attention,
    }


@router.get("/marketplace")
async def agent_hub_marketplace(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    overview = await agent_hub_overview(ctx=ctx, db=db)
    return {"items": overview["marketplace"], "metrics": overview["metrics"]}


class HubAgentCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    description: str | None = None
    objective: str = Field(default="win_deals", max_length=64)
    category: str | None = Field(default=None, max_length=64)
    system_prompt: str | None = None
    channel: str = Field(default="crm", max_length=32)
    publish: bool = False
    plan: dict | None = None
    starting_point: str | None = Field(default=None, max_length=64)


class HubAgentUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=128)
    description: str | None = None
    objective: str | None = Field(default=None, max_length=64)
    category: str | None = Field(default=None, max_length=64)
    system_prompt: str | None = None
    hub_status: str | None = Field(default=None, max_length=32)
    is_active: bool | None = None
    plan: dict | None = None
    publish: bool | None = None


class MarketplaceToggle(BaseModel):
    active: bool = True


class AttentionPatch(BaseModel):
    status: str = Field(..., max_length=32)
    assignee_user_id: UUID | None = None


class InboxPatch(BaseModel):
    status: str = Field(..., max_length=32)


class AgentTestBody(BaseModel):
    prompt: str = Field(default="Run simulated test", max_length=4000)
    inputs: dict | None = None
    simulated: bool = True


class AgentRunBody(BaseModel):
    prompt: str = Field(default="Run agent", max_length=4000)
    inputs: dict | None = None
    trigger_type: str = Field(default="inbox", max_length=64)


class ExecutionPatch(BaseModel):
    title: str | None = Field(default=None, max_length=255)
    unread: bool | None = None
    status: str | None = Field(default=None, max_length=32)
    visibility: str | None = Field(default=None, max_length=32)
    shared_with_me: bool | None = None
    shared_with_user_ids: list[str] | None = None


class ContextPatch(BaseModel):
    brand_kit: dict | None = None
    icp: dict | None = None
    email_personality: dict | str | None = None
    sales_methodology: dict | str | None = None


class InboxCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    body: str | None = None
    kind: str = Field(default="draft", max_length=64)
    agent_id: UUID | None = None
    channel: str | None = Field(default=None, max_length=32)
    href: str | None = None
    payload_json: dict | None = None


def _hub_agent_item(
    a: Agent,
    *,
    health: str | None = None,
    credits_month: float | None = None,
    runs_month: int | None = None,
    last_run_at: str | None = None,
) -> dict:
    plan = _plan_from_agent(a)
    tools = a.tools_json if isinstance(a.tools_json, dict) else {}
    deleted_at = tools.get("deleted_at")
    if health is None:
        if a.hub_status == "deleted" or deleted_at:
            health = "Deleted"
        elif a.hub_status == "active" and a.is_active:
            health = "Healthy"
        elif a.hub_status == "draft":
            health = "Unpublished"
        else:
            health = "—"
    return {
        "id": str(a.id),
        "name": a.name,
        "description": a.description,
        "category": a.category,
        "objective": a.objective,
        "agent_kind": a.agent_kind,
        "hub_status": a.hub_status,
        "channel": a.channel,
        "execution_mode": a.execution_mode,
        "is_active": a.is_active,
        "system_prompt": a.system_prompt,
        "plan": plan,
        "tools_json": tools or None,
        "updated_at": None,
        "created_at": a.created_at.isoformat() if a.created_at else None,
        "health": health,
        "credits_month": credits_month,
        "runs_month": runs_month,
        "last_run_at": last_run_at,
        "deleted_at": deleted_at if isinstance(deleted_at, str) else None,
    }


async def _agent_month_rollups(
    db: AsyncSession, tenant_id: str, agent_ids: list
) -> dict:
    """Map agent_id -> {runs_month, credits_month, last_run_at, fail_count}."""
    if not agent_ids:
        return {}
    now = datetime.now(timezone.utc)
    month_start = dt_cls(now.year, now.month, 1, tzinfo=timezone.utc)
    rows = (
        await db.execute(
            select(
                AgentExecution.agent_id,
                func.count().label("runs"),
                func.coalesce(
                    func.sum(AgentExecution.tokens_in + AgentExecution.tokens_out), 0
                ).label("tokens"),
                func.max(AgentExecution.created_at).label("last_run"),
                func.sum(
                    case((AgentExecution.status == "failed", 1), else_=0)
                ).label("fails"),
            )
            .where(
                AgentExecution.tenant_id == tenant_id,
                AgentExecution.agent_id.in_(agent_ids),
                AgentExecution.created_at >= month_start,
            )
            .group_by(AgentExecution.agent_id)
        )
    ).all()
    out: dict = {}
    for agent_id, runs, tokens, last_run, fails in rows:
        if agent_id is None:
            continue
        tok = int(tokens or 0)
        out[agent_id] = {
            "runs_month": int(runs or 0),
            "credits_month": round(tok / 200.0, 2),
            "last_run_at": last_run.isoformat() if last_run else None,
            "fails": int(fails or 0),
        }
    return out


@router.get("/agents")
async def list_hub_agents(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    q: str | None = Query(default=None),
    objective: str | None = Query(default=None),
    status: str | None = Query(default=None),
    view: str = Query(default="all"),
    limit: int = Query(default=100, ge=1, le=500),
):
    await require_permission(ctx, db, "agents.read")
    stmt = select(Agent).where(Agent.tenant_id == ctx.tenant_id)
    if view == "deleted":
        stmt = stmt.where(Agent.hub_status == "deleted")
    else:
        stmt = stmt.where(Agent.hub_status != "deleted")
    if view == "created_by_me" or view == "hub":
        stmt = stmt.where(Agent.agent_kind.in_(("hub", "marketplace", "studio")))
    if view == "inactive":
        stmt = stmt.where(
            or_(Agent.is_active.is_(False), Agent.hub_status == "inactive")
        )
    if objective:
        stmt = stmt.where(Agent.objective == objective.strip())
    if status:
        stmt = stmt.where(Agent.hub_status == status.strip())
    if q and q.strip():
        needle = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(Agent.name.ilike(needle), Agent.description.ilike(needle))
        )
    rows = (
        await db.scalars(stmt.order_by(Agent.created_at.desc()).limit(limit))
    ).all()
    rollups = await _agent_month_rollups(
        db, ctx.tenant_id, [a.id for a in rows]
    )
    items = []
    for a in rows:
        r = rollups.get(a.id) or {}
        health = None
        if a.hub_status == "active" and a.is_active:
            fails = int(r.get("fails") or 0)
            runs = int(r.get("runs_month") or 0)
            if runs and fails / max(runs, 1) >= 0.4:
                health = "Needs attention"
            else:
                health = "Healthy"
        items.append(
            _hub_agent_item(
                a,
                health=health,
                credits_month=r.get("credits_month"),
                runs_month=r.get("runs_month"),
                last_run_at=r.get("last_run_at"),
            )
        )
    return {"items": items}


@router.post("/agents")
async def create_hub_agent_api(
    body: HubAgentCreate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "agents.write")
    plan = body.plan
    if plan is None and body.starting_point:
        plan = {"starting_point": body.starting_point}
    agent = await create_hub_agent(
        db,
        tenant_id=ctx.tenant_id,
        name=body.name,
        description=body.description,
        objective=body.objective,
        category=body.category,
        system_prompt=body.system_prompt,
        channel=body.channel,
        publish=body.publish,
        plan=plan,
    )
    await db.commit()
    await db.refresh(agent)
    return _hub_agent_item(agent)


@router.patch("/agents/{agent_id}")
async def patch_hub_agent(
    agent_id: UUID,
    body: HubAgentUpdate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "agents.write")
    agent = await db.get(Agent, agent_id)
    if agent is None or agent.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Agent not found")
    agent = await update_hub_agent(
        db,
        agent=agent,
        name=body.name,
        description=body.description,
        objective=body.objective,
        category=body.category,
        system_prompt=body.system_prompt,
        hub_status=body.hub_status,
        is_active=body.is_active,
        plan=body.plan,
        publish=body.publish,
    )
    if body.hub_status == "deleted":
        tools = dict(agent.tools_json) if isinstance(agent.tools_json, dict) else {}
        tools["deleted_at"] = datetime.now(timezone.utc).isoformat()
        agent.tools_json = tools
        agent.is_active = False
        await db.flush()
    await db.commit()
    await db.refresh(agent)
    return _hub_agent_item(agent)


@router.post("/agents/{agent_id}/restore")
async def restore_hub_agent(
    agent_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "agents.write")
    agent = await db.get(Agent, agent_id)
    if agent is None or agent.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Agent not found")
    tools = dict(agent.tools_json) if isinstance(agent.tools_json, dict) else {}
    tools.pop("deleted_at", None)
    agent.tools_json = tools
    agent.hub_status = "draft"
    agent.is_active = False
    await db.commit()
    await db.refresh(agent)
    return _hub_agent_item(agent)


@router.get("/agents/{agent_id}")
async def get_hub_agent(
    agent_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "agents.read")
    agent = await db.get(Agent, agent_id)
    if agent is None or agent.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Agent not found")
    execs = (
        await db.scalars(
            select(AgentExecution)
            .where(
                AgentExecution.tenant_id == ctx.tenant_id,
                AgentExecution.agent_id == agent_id,
            )
            .order_by(AgentExecution.created_at.desc())
            .limit(25)
        )
    ).all()
    return {
        "agent": _hub_agent_item(agent),
        "executions": [execution_item(e, agent_name=agent.name) for e in execs],
    }


@router.post("/agents/{agent_id}/duplicate")
async def duplicate_hub_agent(
    agent_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "agents.write")
    src = await db.get(Agent, agent_id)
    if src is None or src.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Agent not found")
    clone = await create_hub_agent(
        db,
        tenant_id=ctx.tenant_id,
        name=f"{src.name} (copy)",
        description=src.description,
        objective=src.objective or "win_deals",
        category=src.category,
        system_prompt=src.system_prompt,
        channel=src.channel,
        publish=False,
    )
    await db.commit()
    await db.refresh(clone)
    return _hub_agent_item(clone)


@router.post("/agents/{agent_id}/test")
async def test_hub_agent(
    agent_id: UUID,
    body: AgentTestBody,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "agents.write")
    agent = await db.get(Agent, agent_id)
    if agent is None or agent.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Agent not found")
    execution = await run_agent_test(
        db,
        tenant_id=ctx.tenant_id,
        agent=agent,
        prompt=body.prompt or "Run simulated test",
        user_id=ctx.user_id,
        inputs=body.inputs,
        simulated=body.simulated,
    )
    await db.commit()
    await db.refresh(execution)
    return execution_item(execution, agent_name=agent.name)


@router.post("/agents/{agent_id}/run")
async def run_hub_agent_endpoint(
    agent_id: UUID,
    body: AgentRunBody,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "agents.write")
    agent = await db.get(Agent, agent_id)
    if agent is None or agent.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Agent not found")
    if agent.hub_status == "deleted":
        raise HTTPException(status_code=400, detail="Agent is deleted")
    plan = _plan_from_agent(agent)
    perms = plan.get("permissions") if isinstance(plan.get("permissions"), dict) else {}
    if perms.get("only_admins_can_run"):
        if ctx.role not in {"owner", "admin"}:
            raise HTTPException(
                status_code=403,
                detail="Only admins can run this agent",
            )
    run_limit = perms.get("run_limit")
    if run_limit is not None:
        try:
            limit_n = int(run_limit)
        except (TypeError, ValueError):
            limit_n = 0
        if limit_n > 0:
            now = datetime.now(timezone.utc)
            month_start = dt_cls(now.year, now.month, 1, tzinfo=timezone.utc)
            used = int(
                await db.scalar(
                    select(func.count())
                    .select_from(AgentExecution)
                    .where(
                        AgentExecution.tenant_id == ctx.tenant_id,
                        AgentExecution.agent_id == agent.id,
                        AgentExecution.created_at >= month_start,
                        AgentExecution.trigger_type != "test",
                    )
                )
                or 0
            )
            if used >= limit_n:
                raise HTTPException(
                    status_code=429,
                    detail=f"Monthly run limit reached ({limit_n})",
                )
    trigger = (body.trigger_type or "inbox").strip().lower()
    if trigger not in {
        "inbox",
        "breeze",
        "breeze_assistant",
        "automation",
        "workflow",
        "crm_card",
        "manual",
        "test",
    }:
        trigger = "inbox"
    execution = await run_hub_agent(
        db,
        tenant_id=ctx.tenant_id,
        agent=agent,
        prompt=body.prompt or f"Run {agent.name}",
        user_id=ctx.user_id,
        inputs=body.inputs,
        trigger_type=trigger,
    )
    await db.commit()
    await db.refresh(execution)
    return execution_item(execution, agent_name=agent.name)


@router.get("/executions")
async def list_executions(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    status: str | None = Query(default=None),
    agent_id: UUID | None = Query(default=None),
    trigger_type: str | None = Query(default=None),
    unread: bool | None = Query(default=None),
    q: str | None = Query(default=None),
    owner: str | None = Query(default=None),
    visibility: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
):
    await require_permission(ctx, db, "agents.read")
    stmt = select(AgentExecution).where(AgentExecution.tenant_id == ctx.tenant_id)
    if owner == "me" and ctx.user_id:
        stmt = stmt.where(AgentExecution.created_by_user_id == ctx.user_id)
    if agent_id:
        stmt = stmt.where(AgentExecution.agent_id == agent_id)
    if trigger_type:
        tt = trigger_type.strip().lower()
        aliases = {
            "breeze studio": ("breeze", "breeze_assistant"),
            "breeze": ("breeze", "breeze_assistant"),
            "automation": ("automation", "workflow"),
            "inbox": ("inbox", "manual"),
            "test": ("test",),
        }
        mapped = aliases.get(tt, (tt,))
        stmt = stmt.where(AgentExecution.trigger_type.in_(mapped))
    if status:
        raw = status.strip().lower()
        status_map = {
            "needs_approval": ("needs_approval",),
            "completed": ("succeeded", "completed"),
            "succeeded": ("succeeded", "completed"),
            "running": ("running",),
            "failed": ("failed",),
            "waiting": ("queued", "waiting"),
            "waiting...": ("queued", "waiting"),
            "cancelled": ("cancelled",),
            "canceled": ("cancelled",),
        }
        mapped_status = status_map.get(raw, (raw,))
        stmt = stmt.where(AgentExecution.status.in_(mapped_status))
    if q and q.strip():
        needle = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                AgentExecution.error.ilike(needle),
                AgentExecution.trigger_type.ilike(needle),
            )
        )
    rows = (
        await db.scalars(
            stmt.order_by(AgentExecution.created_at.desc()).limit(limit)
        )
    ).all()

    agent_ids = {r.agent_id for r in rows if r.agent_id}
    names: dict[UUID, str] = {}
    if agent_ids:
        agents = (
            await db.scalars(select(Agent).where(Agent.id.in_(list(agent_ids))))
        ).all()
        names = {a.id: a.name for a in agents}

    items = []
    needle = (q or "").strip().lower()
    uid = str(ctx.user_id) if ctx.user_id else None
    for r in rows:
        item = execution_item(
            r, agent_name=names.get(r.agent_id) if r.agent_id else None
        )
        shared_ids = [str(x) for x in (item.get("shared_with_user_ids") or [])]
        item["shared_with_me"] = bool(
            uid and (uid in shared_ids or item.get("visibility") == "tenant")
        )
        if owner == "shared":
            if not item["shared_with_me"] and item.get("created_by_user_id") == uid:
                # owner filter "Shared with me" — exclude own unless shared flag
                if not (uid in shared_ids):
                    continue
            elif not item["shared_with_me"]:
                continue
        if visibility:
            if (item.get("visibility") or "private") != visibility.strip().lower():
                continue
        if unread is True and not item.get("unread"):
            continue
        if unread is False and item.get("unread"):
            continue
        if needle:
            blob = " ".join(
                [
                    str(item.get("title") or ""),
                    str(item.get("agent_name") or ""),
                    str(item.get("source") or ""),
                    (r.error or ""),
                    (r.trigger_type or ""),
                ]
            ).lower()
            if needle not in blob:
                continue
        items.append(item)
    return {"items": items}


@router.patch("/executions/{execution_id}")
async def patch_execution(
    execution_id: UUID,
    body: ExecutionPatch,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "agents.write")
    row = await db.get(AgentExecution, execution_id)
    if row is None or row.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Execution not found")
    out = dict(row.output_json) if isinstance(row.output_json, dict) else {}
    inp = dict(row.input_json) if isinstance(row.input_json, dict) else {}
    if body.title is not None:
        title = body.title.strip()
        out["title"] = title
        inp["title"] = title
    if body.unread is not None:
        out["unread"] = body.unread
    if body.visibility is not None:
        vis = body.visibility.strip().lower()
        if vis not in {"private", "tenant", "shared"}:
            raise HTTPException(status_code=400, detail="Invalid visibility")
        out["visibility"] = vis
    if body.shared_with_user_ids is not None:
        out["shared_with_user_ids"] = [
            str(x).strip() for x in body.shared_with_user_ids if str(x).strip()
        ]
        if out["shared_with_user_ids"] and out.get("visibility") == "private":
            out["visibility"] = "shared"
    if body.shared_with_me is True and ctx.user_id:
        ids = list(out.get("shared_with_user_ids") or [])
        sid = str(ctx.user_id)
        if sid not in ids:
            ids.append(sid)
        out["shared_with_user_ids"] = ids
        out["visibility"] = out.get("visibility") or "shared"
    if body.status is not None:
        status = body.status.strip().lower()
        allowed = {
            "queued",
            "running",
            "succeeded",
            "completed",
            "failed",
            "cancelled",
            "needs_approval",
            "waiting",
        }
        if status not in allowed:
            raise HTTPException(status_code=400, detail="Invalid status")
        if status == "completed":
            status = "succeeded"
        row.status = status
        if status in {"succeeded", "failed", "cancelled"} and row.finished_at is None:
            row.finished_at = datetime.now(timezone.utc)
        # Approve path: clear related attention
        if status == "succeeded":
            attention_rows = (
                await db.scalars(
                    select(AgentAttentionItem).where(
                        AgentAttentionItem.tenant_id == ctx.tenant_id,
                        AgentAttentionItem.execution_id == row.id,
                        AgentAttentionItem.status.in_(("open", "in_progress")),
                    )
                )
            ).all()
            for att in attention_rows:
                att.status = "resolved"
                att.resolved_at = datetime.now(timezone.utc)
    row.output_json = out
    row.input_json = inp
    await db.commit()
    await db.refresh(row)
    agent_name = None
    if row.agent_id:
        agent = await db.get(Agent, row.agent_id)
        agent_name = agent.name if agent else None
    item = execution_item(row, agent_name=agent_name)
    uid = str(ctx.user_id) if ctx.user_id else None
    shared_ids = [str(x) for x in (item.get("shared_with_user_ids") or [])]
    item["shared_with_me"] = bool(uid and uid in shared_ids)
    return item


def _simple_pdf_bytes(title: str, body: str) -> bytes:
    """Minimal single-page PDF without external deps."""
    def _esc(s: str) -> str:
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    lines = [title[:120], ""] + body.splitlines()
    y = 750
    content_cmds = ["BT", "/F1 11 Tf", "50 780 Td", f"({_esc(title[:90])}) Tj"]
    content_cmds += ["0 -18 Td", "/F1 9 Tf"]
    for line in lines[1:120]:
        content_cmds.append(f"0 -12 Td ({_esc(line[:110])}) Tj")
        y -= 12
        if y < 50:
            break
    content_cmds.append("ET")
    stream = "\n".join(content_cmds).encode("latin-1", errors="replace")
    objs: list[bytes] = []
    objs.append(b"1 0 obj<< /Type /Catalog /Pages 2 0 R >>endobj\n")
    objs.append(b"2 0 obj<< /Type /Pages /Kids [3 0 R] /Count 1 >>endobj\n")
    objs.append(
        b"3 0 obj<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>endobj\n"
    )
    objs.append(
        f"4 0 obj<< /Length {len(stream)} >>stream\n".encode()
        + stream
        + b"\nendstream\nendobj\n"
    )
    objs.append(b"5 0 obj<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>endobj\n")
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objs:
        offsets.append(len(out))
        out.extend(obj)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(offsets)}\n".encode())
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode())
    out.extend(
        f"trailer<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode()
    )
    return bytes(out)


@router.get("/executions/{execution_id}/export")
async def export_execution(
    execution_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    format: str = Query(default="pdf"),
):
    await require_permission(ctx, db, "agents.read")
    row = await db.get(AgentExecution, execution_id)
    if row is None or row.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Execution not found")
    agent_name = None
    if row.agent_id:
        agent = await db.get(Agent, row.agent_id)
        agent_name = agent.name if agent else None
    item = execution_item(row, agent_name=agent_name)
    out = row.output_json if isinstance(row.output_json, dict) else {}
    text_body = (
        out.get("text")
        or out.get("reply")
        or out.get("summary")
        or (row.error or "No output")
    )
    activity = out.get("activity") or []
    steps = "\n".join(
        f"- {s.get('label')}: {s.get('detail') or ''}"
        for s in activity
        if isinstance(s, dict)
    )
    report = (
        f"Agent: {agent_name or '—'}\n"
        f"Status: {row.status}\n"
        f"Source: {item.get('source')}\n"
        f"Created: {item.get('created_at')}\n\n"
        f"Output\n{text_body}\n\n"
        f"Thinking steps\n{steps or '—'}\n"
    )
    title = str(item.get("title") or f"Agent run {execution_id}")
    fmt = (format or "pdf").strip().lower()
    if fmt in {"txt", "text", "md"}:
        return {
            "content_type": "text/plain",
            "filename": f"agent-run-{execution_id}.txt",
            "content": f"{title}\n\n{report}",
        }
    pdf = _simple_pdf_bytes(title, report)
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="agent-run-{execution_id}.pdf"'
        },
    )


@router.post("/marketplace/{marketplace_id}/activate")
async def activate_marketplace(
    marketplace_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "agents.write")
    try:
        install, agent = await activate_marketplace_agent(
            db, tenant_id=ctx.tenant_id, marketplace_id=marketplace_id
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    await db.commit()
    return {
        "install": {
            "marketplace_id": install.marketplace_id,
            "status": install.status,
            "agent_id": str(install.agent_id) if install.agent_id else None,
        },
        "agent": _hub_agent_item(agent),
    }


@router.post("/marketplace/{marketplace_id}/deactivate")
async def deactivate_marketplace(
    marketplace_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "agents.write")
    try:
        install = await deactivate_marketplace_agent(
            db, tenant_id=ctx.tenant_id, marketplace_id=marketplace_id
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    await db.commit()
    return {
        "marketplace_id": install.marketplace_id,
        "status": install.status,
        "agent_id": str(install.agent_id) if install.agent_id else None,
    }


@router.get("/attention")
async def list_attention(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    status: str | None = Query(default=None),
    kind: str | None = Query(default=None),
    severity: str | None = Query(default=None),
    sync: bool = Query(default=True),
    limit: int = Query(default=100, ge=1, le=500),
):
    await require_permission(ctx, db, "agents.read")
    if sync:
        await sync_attention_from_signals(db, ctx.tenant_id)
        await db.commit()

    stmt = select(AgentAttentionItem).where(
        AgentAttentionItem.tenant_id == ctx.tenant_id
    )
    if status == "resolved":
        stmt = stmt.where(AgentAttentionItem.status.in_(("resolved", "dismissed")))
    elif status:
        stmt = stmt.where(AgentAttentionItem.status == status)
    else:
        stmt = stmt.where(AgentAttentionItem.status.in_(("open", "in_progress")))
    if kind == "approvals":
        stmt = stmt.where(AgentAttentionItem.kind == "approval")
    elif kind == "issues":
        stmt = stmt.where(AgentAttentionItem.kind != "approval")
    elif kind:
        stmt = stmt.where(AgentAttentionItem.kind == kind)
    if severity:
        stmt = stmt.where(AgentAttentionItem.severity == severity)

    rows = (
        await db.scalars(
            stmt.order_by(AgentAttentionItem.created_at.desc()).limit(limit)
        )
    ).all()

    counts = {
        "approvals": int(
            await db.scalar(
                select(func.count())
                .select_from(AgentAttentionItem)
                .where(
                    AgentAttentionItem.tenant_id == ctx.tenant_id,
                    AgentAttentionItem.kind == "approval",
                    AgentAttentionItem.status.in_(("open", "in_progress")),
                )
            )
            or 0
        ),
        "issues": int(
            await db.scalar(
                select(func.count())
                .select_from(AgentAttentionItem)
                .where(
                    AgentAttentionItem.tenant_id == ctx.tenant_id,
                    AgentAttentionItem.kind != "approval",
                    AgentAttentionItem.status.in_(("open", "in_progress")),
                )
            )
            or 0
        ),
        "high": int(
            await db.scalar(
                select(func.count())
                .select_from(AgentAttentionItem)
                .where(
                    AgentAttentionItem.tenant_id == ctx.tenant_id,
                    AgentAttentionItem.severity == "high",
                    AgentAttentionItem.status.in_(("open", "in_progress")),
                )
            )
            or 0
        ),
        "medium": int(
            await db.scalar(
                select(func.count())
                .select_from(AgentAttentionItem)
                .where(
                    AgentAttentionItem.tenant_id == ctx.tenant_id,
                    AgentAttentionItem.severity == "medium",
                    AgentAttentionItem.status.in_(("open", "in_progress")),
                )
            )
            or 0
        ),
        "resolved": int(
            await db.scalar(
                select(func.count())
                .select_from(AgentAttentionItem)
                .where(
                    AgentAttentionItem.tenant_id == ctx.tenant_id,
                    AgentAttentionItem.status.in_(("resolved", "dismissed")),
                )
            )
            or 0
        ),
    }
    return {"items": [attention_item(r) for r in rows], "counts": counts}


@router.patch("/attention/{item_id}")
async def patch_attention(
    item_id: UUID,
    body: AttentionPatch,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "agents.write")
    row = await db.get(AgentAttentionItem, item_id)
    if row is None or row.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Attention item not found")
    status = body.status.strip().lower()
    if status not in {"open", "in_progress", "resolved", "dismissed"}:
        raise HTTPException(status_code=400, detail="Invalid status")
    row.status = status
    if body.assignee_user_id is not None:
        row.assignee_user_id = body.assignee_user_id
    if status in {"resolved", "dismissed"}:
        row.resolved_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(row)
    return attention_item(row)


@router.get("/inbox")
async def list_inbox(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    status: str | None = Query(default="pending"),
    kind: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
):
    await require_permission(ctx, db, "agents.read")
    stmt = select(AgentInboxItem).where(AgentInboxItem.tenant_id == ctx.tenant_id)
    if status:
        stmt = stmt.where(AgentInboxItem.status == status)
    if kind:
        stmt = stmt.where(AgentInboxItem.kind == kind)
    rows = (
        await db.scalars(
            stmt.order_by(AgentInboxItem.created_at.desc()).limit(limit)
        )
    ).all()
    return {"items": [inbox_item(r) for r in rows]}


@router.post("/inbox")
async def create_inbox_item(
    body: InboxCreate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "agents.write")
    row = AgentInboxItem(
        id=uuid4(),
        tenant_id=ctx.tenant_id,
        kind=body.kind,
        status="pending",
        title=body.title.strip(),
        body=body.body,
        channel=body.channel,
        agent_id=body.agent_id,
        href=body.href,
        payload_json=body.payload_json,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return inbox_item(row)


@router.patch("/inbox/{item_id}")
async def patch_inbox(
    item_id: UUID,
    body: InboxPatch,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "agents.write")
    row = await db.get(AgentInboxItem, item_id)
    if row is None or row.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Inbox item not found")
    status = body.status.strip().lower()
    if status not in {"pending", "approved", "rejected", "resolved", "dismissed"}:
        raise HTTPException(status_code=400, detail="Invalid status")
    row.status = status
    if status != "pending":
        row.resolved_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(row)
    return inbox_item(row)


@router.get("/context")
async def agent_hub_context(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "agents.read")
    sources = (
        await db.scalars(
            select(KnowledgeSource)
            .where(KnowledgeSource.tenant_id == ctx.tenant_id)
            .order_by(KnowledgeSource.created_at.desc())
            .limit(100)
        )
    ).all()
    profile = await db.scalar(
        select(BusinessProfile).where(BusinessProfile.tenant_id == ctx.tenant_id)
    )
    hours = (
        profile.hours_json if profile and isinstance(profile.hours_json, dict) else {}
    )
    return {
        "sections": [
            {"id": "summary", "label": "Summary"},
            {"id": "business", "label": "Business"},
            {"id": "customers", "label": "Customers"},
            {"id": "team_process", "label": "Team & process"},
            {"id": "personal", "label": "Personal"},
            {"id": "custom", "label": "Custom"},
            {"id": "external_tools", "label": "External tools"},
            {"id": "recommendations", "label": "Recommendations"},
            {"id": "all_activity", "label": "All activity"},
            {"id": "context_vaults", "label": "Context vaults"},
        ],
        "business": {
            "name": profile.display_name or profile.legal_name,
            "website": profile.website,
            "support_email": profile.support_email,
            "support_phone": profile.support_phone,
            "timezone": profile.timezone,
            "address": profile.address,
        }
        if profile
        else None,
        "brand_kit": hours.get("brand_kit") if isinstance(hours.get("brand_kit"), dict) else {},
        "icp": hours.get("icp") if isinstance(hours.get("icp"), dict) else {},
        "email_personality": hours.get("email_personality"),
        "sales_methodology": hours.get("sales_methodology"),
        "sources": [
            {
                "id": str(s.id),
                "name": s.name,
                "source_type": s.source_type,
                "status": s.status,
                "description": s.description,
                "created_at": s.created_at.isoformat() if s.created_at else None,
                "metadata": s.metadata_json if isinstance(s.metadata_json, dict) else None,
            }
            for s in sources
        ],
        "recommendations": [
            {
                "id": "upload_docs",
                "title": "Upload product or policy documents",
                "href": "/app/knowledge",
            },
            {
                "id": "add_url",
                "title": "Ingest your public website as context",
                "href": "/app/knowledge",
            },
            {
                "id": "business_profile",
                "title": "Complete your business profile",
                "href": "/app/settings",
            },
            {
                "id": "brand_kit",
                "title": "Define brand kit and ICP for agents",
                "href": "/app/agent-hub/context",
            },
        ],
    }


@router.patch("/context")
async def patch_agent_hub_context(
    body: ContextPatch,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "agents.write")
    profile = await db.scalar(
        select(BusinessProfile).where(BusinessProfile.tenant_id == ctx.tenant_id)
    )
    if profile is None:
        profile = BusinessProfile(tenant_id=ctx.tenant_id)
        db.add(profile)
        await db.flush()
    hours = dict(profile.hours_json) if isinstance(profile.hours_json, dict) else {}
    if body.brand_kit is not None:
        hours["brand_kit"] = body.brand_kit
    if body.icp is not None:
        hours["icp"] = body.icp
    if body.email_personality is not None:
        hours["email_personality"] = body.email_personality
    if body.sales_methodology is not None:
        hours["sales_methodology"] = body.sales_methodology
    profile.hours_json = hours
    await db.commit()
    return {"ok": True, "brand_kit": hours.get("brand_kit"), "icp": hours.get("icp")}


@router.get("/analytics")
async def agent_hub_analytics(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "agents.read")
    tid = ctx.tenant_id
    total_agents = int(
        await db.scalar(
            select(func.count()).select_from(Agent).where(Agent.tenant_id == tid)
        )
        or 0
    )
    active_agents = int(
        await db.scalar(
            select(func.count())
            .select_from(Agent)
            .where(Agent.tenant_id == tid, Agent.is_active.is_(True))
        )
        or 0
    )
    executions = int(
        await db.scalar(
            select(func.count())
            .select_from(AgentExecution)
            .where(AgentExecution.tenant_id == tid)
        )
        or 0
    )
    succeeded = int(
        await db.scalar(
            select(func.count())
            .select_from(AgentExecution)
            .where(
                AgentExecution.tenant_id == tid,
                AgentExecution.status == "succeeded",
            )
        )
        or 0
    )
    failed = int(
        await db.scalar(
            select(func.count())
            .select_from(AgentExecution)
            .where(
                AgentExecution.tenant_id == tid,
                AgentExecution.status == "failed",
            )
        )
        or 0
    )
    tokens = int(
        await db.scalar(
            select(
                func.coalesce(func.sum(AgentExecution.tokens_in + AgentExecution.tokens_out), 0)
            ).where(AgentExecution.tenant_id == tid)
        )
        or 0
    )
    return {
        "total_agents": total_agents,
        "active_agents": active_agents,
        "inactive_agents": max(0, total_agents - active_agents),
        "total_executions": executions,
        "successful_executions": succeeded,
        "failed_executions": failed,
        "success_rate_pct": round((succeeded / executions) * 100) if executions else 0,
        "tokens_consumed": tokens,
        "estimated_cost_usd": round(tokens * 0.000002, 4),
        "workflows_active": int(
            await db.scalar(
                select(func.count())
                .select_from(Workflow)
                .where(Workflow.tenant_id == tid, Workflow.status == "active")
            )
            or 0
        ),
        "inbox_pending": int(
            await db.scalar(
                select(func.count())
                .select_from(AgentInboxItem)
                .where(
                    AgentInboxItem.tenant_id == tid,
                    AgentInboxItem.status == "pending",
                )
            )
            or 0
        ),
    }
