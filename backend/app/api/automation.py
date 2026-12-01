"""Automation Overview / Analyze / Health APIs (HubSpot Automations parity)."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import AuthContext, get_auth_context
from app.auth.rbac import require_permission
from app.db.models.company import Company
from app.db.models.contact import Contact
from app.db.models.deal import Deal
from app.db.models.workflow import (
    AutomationDismissal,
    Workflow,
    WorkflowRun,
    WorkflowVersion,
)
from app.deps import get_db
from app.workflows.service import create_workflow

router = APIRouter(prefix="/v1/automation", tags=["automation"])

TEMPLATE_RECS = [
    {
        "id": "tpl_contact_lifecycle",
        "title": "Automate contact lifecycle stages",
        "description": "Move contacts through lifecycle stages when key events happen.",
        "cta": "Create workflow",
        "kind": "template",
        "template_id": "contact_lifecycle_review",
        "href": "/app/automation/templates?use=contact_lifecycle_review",
    },
    {
        "id": "tpl_form_email_series",
        "title": "Send an email series when a form is submitted",
        "description": "Nurture new leads with a sequenced follow-up after form submit.",
        "cta": "Create workflow",
        "kind": "template",
        "template_id": "email_opened_nurture",
        "href": "/app/automation/templates?use=email_opened_nurture",
    },
    {
        "id": "tpl_assign_web_leads",
        "title": "Assign new web leads to contact owners",
        "description": "Route unowned contacts into a follow-up task for owners.",
        "cta": "Create workflow",
        "kind": "template",
        "template_id": "route_unowned_contacts",
        "href": "/app/automation/templates?use=route_unowned_contacts",
    },
    {
        "id": "tpl_deal_pipeline",
        "title": "Automate deal pipelines",
        "description": "Create tasks and notifications when deals move stages.",
        "cta": "Create workflow",
        "kind": "template",
        "template_id": "deal_stage_notify",
        "href": "/app/automation/templates?use=deal_stage_notify",
    },
    {
        "id": "tpl_ticket_pipeline",
        "title": "Automate ticket pipelines",
        "description": "Kick off support follow-up when a ticket is created.",
        "cta": "Create workflow",
        "kind": "setting",
        "href": "/app/workflows?create=ticket.created",
    },
    {
        "id": "tpl_stale_deals",
        "title": "Re-engage stale deals",
        "description": "Prompt owners when deals go quiet without recent activity.",
        "cta": "Try this automation",
        "kind": "template",
        "template_id": "reengage_stale_deals",
        "href": "/app/automation/templates?use=reengage_stale_deals",
    },
]

APPS_TO_AUTOMATE = [
    {
        "id": "app_gmail",
        "name": "Gmail / Google Workspace",
        "description": "Sync email activity and trigger workflows from opens and clicks.",
        "href": "/app/integrations",
    },
    {
        "id": "app_webchat",
        "name": "Website chat",
        "description": "Hand conversations into workflows when a visitor needs follow-up.",
        "href": "/app/webchat",
    },
    {
        "id": "app_whatsapp",
        "name": "WhatsApp",
        "description": "Automate outbound and support paths from WhatsApp conversations.",
        "href": "/app/whatsapp",
    },
]


class ClarifyAnswer(BaseModel):
    question_id: str = Field(..., min_length=1, max_length=64)
    option_id: str | None = Field(default=None, max_length=64)
    free_text: str | None = Field(default=None, max_length=500)


class GenerateBody(BaseModel):
    prompt: str = Field(..., min_length=3, max_length=2000)
    answers: list[ClarifyAnswer] = Field(default_factory=list)
    skip_remaining: bool = False
    approve: bool = False
    refine: str | None = Field(default=None, max_length=1000)


def _month_keys(months: int = 6) -> list[str]:
    now = datetime.now(timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    keys: list[str] = []
    for i in range(months - 1, -1, -1):
        y = now.year
        m = now.month - i
        while m <= 0:
            m += 12
            y -= 1
        keys.append(f"{y:04d}-{m:02d}")
    return keys


async def _enrollments_by_month(
    db: AsyncSession, tenant_id: str, *, months: int = 6
) -> list[dict]:
    """Aggregate enrollments by calendar month (date_trunc avoids PG GROUP BY bind mismatch)."""
    month_keys = _month_keys(months)
    month_bucket = func.date_trunc("month", WorkflowRun.started_at).label("month_bucket")
    since = datetime.now(timezone.utc) - timedelta(days=200)
    enroll_rows = (
        await db.execute(
            select(month_bucket, func.count())
            .where(
                WorkflowRun.tenant_id == tenant_id,
                WorkflowRun.started_at >= since,
            )
            .group_by(month_bucket)
        )
    ).all()
    enroll_map: dict[str, int] = {}
    for bucket, count in enroll_rows:
        if bucket is None:
            continue
        if hasattr(bucket, "strftime"):
            key = bucket.strftime("%Y-%m")
        else:
            key = str(bucket)[:7]
        enroll_map[key] = int(count)
    return [{"month": m, "count": enroll_map.get(m, 0)} for m in month_keys]


async def _dismissed_ids(db: AsyncSession, tenant_id: str) -> set[str]:
    rows = (
        await db.scalars(
            select(AutomationDismissal.recommendation_id).where(
                AutomationDismissal.tenant_id == tenant_id
            )
        )
    ).all()
    return set(rows)


@router.get("/overview")
async def automation_overview(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "workflows.read")
    tenant = ctx.tenant_id
    now = datetime.now(timezone.utc)
    day7 = now - timedelta(days=7)
    day90 = now - timedelta(days=90)

    workflows = (
        await db.scalars(
            select(Workflow).where(
                Workflow.tenant_id == tenant,
                Workflow.soft_deleted_at.is_(None),
            )
        )
    ).all()

    active = [w for w in workflows if w.status == "active"]
    drafts = [w for w in workflows if w.status in {"draft", "paused"}]

    # Failed runs last 7 days → issues
    failed_runs = (
        await db.scalars(
            select(WorkflowRun).where(
                WorkflowRun.tenant_id == tenant,
                WorkflowRun.status == "failed",
                WorkflowRun.started_at >= day7,
            )
        )
    ).all()
    issue_wf_ids = {r.workflow_id for r in failed_runs}

    # Enrollments last 6 months
    enrollments_by_month = await _enrollments_by_month(db, tenant, months=6)

    # Action usage from latest versions
    action_counter: Counter[str] = Counter()
    for w in workflows:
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
        if not version or not isinstance(version.definition, dict):
            continue
        for action in version.definition.get("actions") or []:
            if isinstance(action, dict) and action.get("type"):
                action_counter[str(action["type"])] += 1

    action_usage = [
        {"type": t, "count": c}
        for t, c in action_counter.most_common(12)
    ]

    # Chatflows proxy via website chat widgets if table available
    chatflow_count = 0
    try:
        from app.db.models.website_chat import WebsiteChatWidget

        chatflow_count = int(
            await db.scalar(
                select(func.count())
                .select_from(WebsiteChatWidget)
                .where(WebsiteChatWidget.tenant_id == tenant)
            )
            or 0
        )
    except Exception:
        chatflow_count = 0

    sources = [
        {
            "id": "workflows",
            "label": "Workflows",
            "count": len(active),
            "href": "/app/workflows?view=all&status=on",
        },
        {
            "id": "sequences",
            "label": "Sequences",
            "count": 0,
            "href": "/app/workflows?created_in=sequences",
        },
        {
            "id": "journeys",
            "label": "Journeys",
            "count": 0,
            "href": "/app/workflows?created_in=journeys",
        },
        {
            "id": "chatflows",
            "label": "Chatflows",
            "count": chatflow_count,
            "href": "/app/webchat",
        },
        {
            "id": "contact_lifecycles",
            "label": "Contact lifecycles",
            "count": 0,
            "href": "/app/contacts",
        },
        {
            "id": "other",
            "label": "Other",
            "count": 0,
            "href": "/app/workflows",
        },
    ]

    dismissed = await _dismissed_ids(db, tenant)
    recommendations = [r for r in TEMPLATE_RECS if r["id"] not in dismissed]

    # Portal-activity AI prompts
    ai_prompts: list[dict] = []
    unowned_contacts = int(
        await db.scalar(
            select(func.count())
            .select_from(Contact)
            .where(
                Contact.tenant_id == tenant,
                Contact.soft_deleted_at.is_(None),
                Contact.owner_user_id.is_(None),
            )
        )
        or 0
    )
    if unowned_contacts:
        ai_prompts.append(
            {
                "id": "prompt_unowned_contacts",
                "label": f"When a contact is created without an owner, then create a task to assign ownership ({unowned_contacts} unowned)",
            }
        )
    open_deals_missing_amount = int(
        await db.scalar(
            select(func.count())
            .select_from(Deal)
            .where(
                Deal.tenant_id == tenant,
                Deal.soft_deleted_at.is_(None),
                Deal.amount.is_(None),
            )
        )
        or 0
    )
    if open_deals_missing_amount:
        ai_prompts.append(
            {
                "id": "prompt_deal_amount",
                "label": f"When a deal is created without an amount, then create a data-quality task ({open_deals_missing_amount} deals)",
            }
        )
    unowned_companies = int(
        await db.scalar(
            select(func.count())
            .select_from(Company)
            .where(
                Company.tenant_id == tenant,
                Company.soft_deleted_at.is_(None),
                Company.owner_user_id.is_(None),
            )
        )
        or 0
    )
    if unowned_companies:
        ai_prompts.append(
            {
                "id": "prompt_unowned_companies",
                "label": f"When a company is created without an owner, then create a follow-up task ({unowned_companies} companies)",
            }
        )
    if not ai_prompts:
        ai_prompts = [
            {
                "id": "prompt_default_contact",
                "label": "When a contact is created, then create a follow-up task",
            },
            {
                "id": "prompt_default_deal",
                "label": "When a deal stage changes, then notify the owner",
            },
            {
                "id": "prompt_default_email",
                "label": "When an email is opened, then create a nurture task",
            },
        ]

    recent = sorted(workflows, key=lambda w: w.updated_at or now, reverse=True)[:8]

    # Unused / needs review counts for issues card
    last_run_sub = (
        await db.execute(
            select(WorkflowRun.workflow_id, func.max(WorkflowRun.started_at))
            .where(WorkflowRun.tenant_id == tenant)
            .group_by(WorkflowRun.workflow_id)
        )
    ).all()
    last_run_map = {wid: started for wid, started in last_run_sub}
    unused_count = 0
    for w in workflows:
        if w.status != "active":
            unused_count += 1
            continue
        last = last_run_map.get(w.id)
        if last is None or last < day90:
            unused_count += 1

    return {
        "stats": {
            "total": len(workflows),
            "active": len(active),
            "draft": len(drafts),
            "issues_total": len(issue_wf_ids),
            "unused_total": unused_count,
        },
        "sources": sources,
        "enrollments_by_month": enrollments_by_month,
        "action_usage": action_usage,
        "recommendations": recommendations,
        "ai_prompts": ai_prompts,
        "apps": APPS_TO_AUTOMATE,
        "recent_workflows": [
            {
                "id": str(w.id),
                "name": w.name,
                "status": w.status,
                "trigger_type": w.trigger_type,
                "updated_at": w.updated_at.isoformat() if w.updated_at else None,
            }
            for w in recent
        ],
    }


@router.get("/analyze")
async def automation_analyze(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "workflows.read")
    tenant = ctx.tenant_id
    now = datetime.now(timezone.utc)

    total_enrollments = int(
        await db.scalar(
            select(func.count())
            .select_from(WorkflowRun)
            .where(WorkflowRun.tenant_id == tenant)
        )
        or 0
    )
    last_30 = int(
        await db.scalar(
            select(func.count())
            .select_from(WorkflowRun)
            .where(
                WorkflowRun.tenant_id == tenant,
                WorkflowRun.started_at >= now - timedelta(days=30),
            )
        )
        or 0
    )
    completed = int(
        await db.scalar(
            select(func.count())
            .select_from(WorkflowRun)
            .where(
                WorkflowRun.tenant_id == tenant,
                WorkflowRun.status.in_(["succeeded", "completed", "success"]),
            )
        )
        or 0
    )
    failed = int(
        await db.scalar(
            select(func.count())
            .select_from(WorkflowRun)
            .where(
                WorkflowRun.tenant_id == tenant,
                WorkflowRun.status == "failed",
            )
        )
        or 0
    )

    enrollments_by_month = await _enrollments_by_month(db, tenant, months=6)

    # Top workflows by enrollments
    top = (
        await db.execute(
            select(WorkflowRun.workflow_id, func.count().label("c"))
            .where(WorkflowRun.tenant_id == tenant)
            .group_by(WorkflowRun.workflow_id)
            .order_by(func.count().desc())
            .limit(8)
        )
    ).all()
    top_items = []
    for wid, count in top:
        wf = await db.get(Workflow, wid)
        if wf is None or wf.soft_deleted_at is not None:
            continue
        top_items.append(
            {
                "workflow_id": str(wid),
                "name": wf.name,
                "enrollments": int(count),
                "href": f"/app/workflows/{wid}",
            }
        )

    overview = await automation_overview(ctx=ctx, db=db)
    opportunities = [
        {
            "id": r["id"],
            "title": r["title"],
            "description": r["description"],
            "href": r["href"],
            "cta": r.get("cta") or "Create workflow",
        }
        for r in overview["recommendations"][:6]
    ]

    return {
        "summary": {
            "total_enrollments": total_enrollments,
            "enrollments_last_30_days": last_30,
            "completed": completed,
            "failed": failed,
        },
        "enrollments_by_month": enrollments_by_month,
        "top_workflows": top_items,
        "opportunities": opportunities,
        "filters": {
            "compare": ["Compare groups of workflows", "Compare workflows"],
            "groups": ["All workflows", "Needs review", "Unused", "Deleted"],
            "date_range": [
                "This week",
                "This month",
                "Last 30 days",
                "Last month",
                "This quarter",
                "This year",
                "Custom",
            ],
        },
    }


@router.get("/health")
async def automation_health(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "workflows.read")
    tenant = ctx.tenant_id
    now = datetime.now(timezone.utc)
    day7 = now - timedelta(days=7)
    day90 = now - timedelta(days=90)

    workflows = (
        await db.scalars(
            select(Workflow).where(
                Workflow.tenant_id == tenant,
                Workflow.soft_deleted_at.is_(None),
            )
        )
    ).all()

    failed = (
        await db.scalars(
            select(WorkflowRun).where(
                WorkflowRun.tenant_id == tenant,
                WorkflowRun.status == "failed",
                WorkflowRun.started_at >= day7,
            )
        )
    ).all()
    fail_by_wf: dict[UUID, list[WorkflowRun]] = {}
    for r in failed:
        fail_by_wf.setdefault(r.workflow_id, []).append(r)

    needs_review = []
    for wid, runs in fail_by_wf.items():
        wf = await db.get(Workflow, wid)
        if wf is None or wf.soft_deleted_at is not None:
            continue
        last = max(runs, key=lambda x: x.started_at or now)
        needs_review.append(
            {
                "workflow_id": str(wid),
                "name": wf.name,
                "error_count": len(runs),
                "last_error": last.error or "Action failed",
                "last_occurrence": last.started_at.isoformat() if last.started_at else None,
                "severity": "high" if len(runs) >= 3 else "medium",
                "href": f"/app/workflows/{wid}",
            }
        )
    needs_review.sort(key=lambda x: x["error_count"], reverse=True)

    last_run_sub = (
        await db.execute(
            select(WorkflowRun.workflow_id, func.max(WorkflowRun.started_at))
            .where(WorkflowRun.tenant_id == tenant)
            .group_by(WorkflowRun.workflow_id)
        )
    ).all()
    last_run_map = {wid: started for wid, started in last_run_sub}

    unused = []
    for w in workflows:
        last = last_run_map.get(w.id)
        is_off = w.status != "active"
        stale = last is None or last < day90
        if is_off or stale:
            unused.append(
                {
                    "workflow_id": str(w.id),
                    "name": w.name,
                    "status": w.status,
                    "reason": "Turned off" if is_off else "No enrollments in 90 days",
                    "last_run_at": last.isoformat() if last else None,
                    "href": f"/app/workflows/{w.id}",
                }
            )

    return {
        "summary": {
            "needs_review": len(needs_review),
            "unused": len(unused),
        },
        "needs_review": needs_review,
        "unused": unused,
        "reports": [
            {
                "id": "workflows_needing_review",
                "label": "Workflows needing review",
                "count": len(needs_review),
            },
            {
                "id": "unused_workflows",
                "label": "Unused workflows",
                "count": len(unused),
            },
        ],
    }


async def _portal_generate_context(
    db: AsyncSession, tenant_id: str, user_id: UUID | None
) -> dict:
    """Live portal facts for Breeze-style analyze-before-build."""
    from app.db.models.membership import Membership
    from app.db.models.user import User

    default_owner_name = "Demo Account"
    default_owner_id: str | None = None
    if user_id:
        me = await db.get(User, user_id)
        if me:
            default_owner_name = (me.full_name or me.email or default_owner_name).strip()
            default_owner_id = str(me.id)
    if not default_owner_id:
        row = (
            await db.execute(
                select(User.id, User.full_name, User.email)
                .join(Membership, Membership.user_id == User.id)
                .where(Membership.tenant_id == tenant_id)
                .order_by(Membership.created_at.asc())
                .limit(1)
            )
        ).first()
        if row:
            default_owner_id = str(row[0])
            default_owner_name = (row[1] or row[2] or default_owner_name).strip()

    unowned = int(
        await db.scalar(
            select(func.count())
            .select_from(Contact)
            .where(
                Contact.tenant_id == tenant_id,
                Contact.owner_user_id.is_(None),
            )
        )
        or 0
    )

    # Treat any assign_owner action in a non-deleted workflow as "routing exists".
    routing_exists = False
    versions = (
        await db.execute(
            select(WorkflowVersion.definition)
            .join(Workflow, Workflow.id == WorkflowVersion.workflow_id)
            .where(
                Workflow.tenant_id == tenant_id,
                Workflow.soft_deleted_at.is_(None),
            )
            .order_by(WorkflowVersion.created_at.desc())
            .limit(80)
        )
    ).scalars().all()
    for definition in versions:
        if not isinstance(definition, dict):
            continue
        for action in definition.get("actions") or []:
            if isinstance(action, dict) and action.get("type") == "crm.assign_owner":
                routing_exists = True
                break
        if routing_exists:
            break

    return {
        "default_owner_name": default_owner_name,
        "default_owner_id": default_owner_id,
        "unowned_contact_count": unowned,
        "has_ownership_routing": routing_exists,
    }


@router.post("/generate")
async def automation_generate(
    body: GenerateBody,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "workflows.write")
    from app.workflows.draft_builder import plan_from_prompt

    portal = await _portal_generate_context(db, ctx.tenant_id, ctx.user_id)
    plan = plan_from_prompt(
        body.prompt,
        portal=portal,
        answers=[a.model_dump() for a in body.answers],
        skip_remaining=body.skip_remaining,
        refine=body.refine,
        approve=body.approve,
    )

    if plan.get("status") == "needs_clarification":
        q = plan["question"]
        return {
            "status": "needs_clarification",
            "analysis": plan.get("analysis"),
            "prompt": body.prompt.strip(),
            "progress": plan.get("progress"),
            "question": {
                "id": q["id"],
                "prompt": q["prompt"],
                "options": [
                    {"id": o["id"], "label": o["label"]} for o in (q.get("options") or [])
                ],
                "allow_free_text": bool(q.get("allow_free_text")),
                "free_text_placeholder": q.get("free_text_placeholder") or "Something else",
            },
            "proposal": None,
            "workflow": None,
            "version": None,
            "summary": None,
        }

    if plan.get("status") == "proposal":
        proposal = plan.get("proposal") or {}
        summary = plan["summary"]
        return {
            "status": "proposal",
            "analysis": plan.get("analysis"),
            "prompt": body.prompt.strip(),
            "proposal": {
                "name": proposal.get("name") or plan["name"],
                "when": proposal.get("when") or summary.get("when"),
                "then": proposal.get("then") or summary.get("then") or [],
                "steps": proposal.get("steps") or [],
                "notes": proposal.get("notes") or [],
            },
            "summary": {
                "name": summary["name"],
                "trigger_type": summary["trigger_type"],
                "when": summary["when"],
                "then": summary["then"],
                "actions": summary["actions"],
                "prompt": body.prompt.strip(),
                "clarify_notes": summary.get("clarify_notes") or [],
            },
            "workflow": None,
            "version": None,
        }

    draft = plan
    wf, version = await create_workflow(
        db,
        tenant_id=ctx.tenant_id,
        name=draft["name"],
        trigger_type=draft["trigger_type"],
        description=f"Generated from prompt: {body.prompt.strip()[:400]}",
        definition=draft["definition"],
        created_in="automation_ai",
    )
    await db.commit()
    await db.refresh(wf)
    await db.refresh(version)
    summary = draft["summary"]
    return {
        "status": "ready",
        "analysis": draft.get("analysis"),
        "prompt": body.prompt.strip(),
        "proposal": draft.get("proposal"),
        "summary": {
            "name": summary["name"],
            "trigger_type": summary["trigger_type"],
            "when": summary["when"],
            "then": summary["then"],
            "actions": summary["actions"],
            "prompt": body.prompt.strip(),
            "clarify_notes": summary.get("clarify_notes") or [],
        },
        "workflow": {
            "id": str(wf.id),
            "name": wf.name,
            "status": wf.status,
            "trigger_type": wf.trigger_type,
            "created_in": getattr(wf, "created_in", None) or "automation_ai",
            "href": f"/app/workflows/{wf.id}?generated=1",
        },
        "version": {
            "id": str(version.id),
            "version": version.version,
            "definition": version.definition,
        },
    }


@router.post("/recommendations/{recommendation_id}/dismiss")
async def dismiss_recommendation(
    recommendation_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "workflows.write")
    rid = recommendation_id.strip()[:128]
    existing = await db.scalar(
        select(AutomationDismissal).where(
            AutomationDismissal.tenant_id == ctx.tenant_id,
            AutomationDismissal.recommendation_id == rid,
        )
    )
    if existing is None:
        db.add(
            AutomationDismissal(
                id=uuid4(),
                tenant_id=ctx.tenant_id,
                recommendation_id=rid,
            )
        )
        await db.commit()
    return {"ok": True, "recommendation_id": rid}
