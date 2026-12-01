"""HubSpot-like automation draft builder: intent recipes + canvas graph."""

from __future__ import annotations

import re
from typing import Any

TRIGGER_LABELS: dict[str, str] = {
    "contact.created": "Contact is created",
    "contact.updated": "Contact is updated",
    "company.created": "Company is created",
    "deal.created": "Deal is created",
    "deal.stage_changed": "Deal stage changes",
    "task.created": "Task is created",
    "task.completed": "Task is completed",
    "email.opened": "Email is opened",
    "email.clicked": "Email link is clicked",
    "ticket.created": "Ticket is created",
    "manual": "Manual enrollment",
    "lead.created": "Lead is created",
}

ACTION_LABELS: dict[str, str] = {
    "task.create": "Create task",
    "crm.log_activity": "Log CRM activity",
    "email.send": "Send email",
    "crm.assign_owner": "Assign owner",
    "crm.update_property": "Update property",
    "notification.create": "Send notification",
    "ticket.add_note": "Add ticket note",
    "log": "Log event",
    "delay": "Delay",
    "branch.if_else": "If / else branch",
    "end": "End",
    "agent.run": "Run AI agent",
    "approval.request": "Request approval",
}

ACTION_KINDS: dict[str, str] = {
    "delay": "delay",
    "branch.if_else": "if_else",
    "end": "end",
}


def label_for_trigger(trigger: str) -> str:
    return TRIGGER_LABELS.get(trigger, trigger)


def label_for_action(action_type: str) -> str:
    return ACTION_LABELS.get(action_type, action_type)


def kind_for_action(action_type: str) -> str:
    return ACTION_KINDS.get(action_type, "action")


def build_graph(
    trigger_type: str,
    actions: list[dict[str, Any]],
    *,
    configured: bool = True,
) -> dict[str, Any]:
    """Mirror web flowModel.buildDefaultGraph (no auto Follow-up when actions empty)."""
    nodes: list[dict[str, Any]] = [
        {
            "id": "trigger",
            "type": "flowNode",
            "position": {"x": 320, "y": 80},
            "data": {
                "kind": "trigger",
                "label": "Trigger",
                "subtitle": label_for_trigger(trigger_type) if configured else None,
                "triggerType": trigger_type,
                "triggerConfigured": configured,
            },
        }
    ]
    edges: list[dict[str, Any]] = []
    prev = "trigger"
    y = 220
    for idx, action in enumerate(actions):
        atype = str(action.get("type") or "log")
        params = action.get("params") if isinstance(action.get("params"), dict) else {}
        nid = f"action-{idx + 1}"
        nodes.append(
            {
                "id": nid,
                "type": "flowNode",
                "position": {"x": 320, "y": y},
                "data": {
                    "kind": kind_for_action(atype),
                    "label": label_for_action(atype),
                    "subtitle": atype,
                    "actionType": atype,
                    "params": params,
                },
            }
        )
        edges.append(
            {
                "id": f"e-{prev}-{nid}",
                "source": prev,
                "target": nid,
                "type": "addable",
            }
        )
        prev = nid
        y += 140
    return {"nodes": nodes, "edges": edges, "viewport": None}


def definition_from_draft(
    trigger_type: str,
    actions: list[dict[str, Any]],
    *,
    configured: bool = True,
) -> dict[str, Any]:
    normalized = [
        {
            "type": str(a.get("type") or "log"),
            "params": a.get("params") if isinstance(a.get("params"), dict) else {},
        }
        for a in actions
        if isinstance(a, dict)
    ]
    return {
        "actions": normalized,
        "graph": build_graph(trigger_type, normalized, configured=configured),
    }


def human_summary(
    name: str, trigger_type: str, actions: list[dict[str, Any]]
) -> dict[str, Any]:
    then_items: list[str] = []
    for a in actions:
        atype = str(a.get("type") or "")
        label = label_for_action(atype)
        params = a.get("params") if isinstance(a.get("params"), dict) else {}
        detail = (
            params.get("title")
            or params.get("message")
            or params.get("subject")
            or params.get("body")
        )
        then_items.append(f"{label}: {detail}" if detail else label)
    return {
        "name": name,
        "trigger_type": trigger_type,
        "when": label_for_trigger(trigger_type),
        "then": then_items,
        "actions": [str(a.get("type")) for a in actions],
    }


def _clean_name(prompt: str, fallback: str) -> str:
    text = re.sub(r"\s+", " ", prompt.strip())
    # Prefer "When X, then Y" → shorter product title from fallback
    if fallback:
        return fallback[:120]
    if len(text) <= 80:
        return text
    return text[:77] + "…"


def _ownership_intent(lower: str) -> bool:
    return bool(
        re.search(r"unowned|assign\s+(an\s+)?owner|ownership|owner\s+property", lower)
    )


def _priority_property_intent(lower: str) -> bool:
    return bool(
        re.search(r"priority", lower)
        and re.search(r"company|industry|property", lower)
    )


def _wants_notification(lower: str) -> bool:
    return bool(
        re.search(
            r"notif|alert|tell\s+(the\s+)?team|summariz(e|ed)\s+notif|notify",
            lower,
        )
    )


def clarify_questions_for_prompt(
    prompt: str,
    *,
    portal: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Ask only when portal analysis finds a real gap (HubSpot Breeze-style)."""
    lower = prompt.strip().lower()
    portal = portal or {}
    default_name = str(portal.get("default_owner_name") or "Demo Account")
    default_id = portal.get("default_owner_id")
    has_routing = bool(portal.get("has_ownership_routing"))
    unowned = int(portal.get("unowned_contact_count") or 0)
    questions: list[dict[str, Any]] = []

    # Ownership: only when no usable routing workflow exists.
    if _ownership_intent(lower) and not has_routing:
        unowned_note = f" ({unowned} unowned)" if unowned else ""
        questions.append(
            {
                "id": "ownership_routing",
                "prompt": (
                    f"No routing workflow was found; should unowned contacts "
                    f"go to {default_name}?{unowned_note}"
                ),
                "analysis": (
                    "I checked for an ownership-routing workflow and did not find one, "
                    "so I have not created the automation yet."
                ),
                "options": [
                    {
                        "id": "assign_default",
                        "label": f"Assign to {default_name}",
                        "value": {
                            "owner_user_id": default_id,
                            "owner_name": default_name,
                        },
                    },
                    {
                        "id": "specify_rules",
                        "label": "I'll specify routing rules",
                        "value": {"owner_user_id": None, "routing": "manual"},
                    },
                ],
                "allow_free_text": True,
                "free_text_placeholder": "Something else",
            }
        )

    # Notification audience: only when prompt asks for notify/team/summarized and is ambiguous.
    if _ownership_intent(lower) and _wants_notification(lower):
        if re.search(r"summariz|one\s+notif|team\s+notif|relevant\s+team", lower):
            questions.append(
                {
                    "id": "notification_audience",
                    "prompt": (
                        "I can notify on each assignment, but not roll multiple enrollments "
                        "into one digest. Should I notify the assigned owner only, or the whole team "
                        "for each assigned contact?"
                    ),
                    "analysis": (
                        "Your prompt asks for a summarized team notification. "
                        "I need one decision before I propose the build."
                    ),
                    "options": [
                        {
                            "id": "notify_owner",
                            "label": "Assigned owner only",
                            "value": {"notify": "owner"},
                        },
                        {
                            "id": "notify_team",
                            "label": "Whole team / admins (per contact)",
                            "value": {"notify": "team"},
                        },
                        {
                            "id": "skip_notification",
                            "label": "Skip notifications for now",
                            "value": {"notify": "skip"},
                        },
                    ],
                    "allow_free_text": True,
                    "free_text_placeholder": "Something else",
                }
            )

    if _priority_property_intent(lower):
        questions.append(
            {
                "id": "company_priority_field",
                "prompt": (
                    "I found Industry, but no Company Priority field with Medium. "
                    "Should I create a Company priority dropdown (Low, Medium, High) "
                    "and use it for this automation?"
                ),
                "analysis": (
                    "I have not created the workflow yet — the Priority property is missing."
                ),
                "options": [
                    {
                        "id": "create_priority",
                        "label": "Yes, create Priority (Low / Medium / High)",
                        "value": {"create_priority_property": True},
                    },
                    {
                        "id": "use_existing",
                        "label": "Use another existing property instead",
                        "value": {"create_priority_property": False},
                    },
                ],
                "allow_free_text": True,
                "free_text_placeholder": "Something else",
            }
        )

    return questions


def _answer_map(answers: list[dict[str, Any]] | None) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for a in answers or []:
        if not isinstance(a, dict):
            continue
        qid = str(a.get("question_id") or "").strip()
        if qid:
            out[qid] = a
    return out


def _apply_clarify_answers(
    draft: dict[str, Any],
    answers: list[dict[str, Any]] | None,
    *,
    questions: list[dict[str, Any]],
) -> dict[str, Any]:
    """Merge clarify choices into action params / summary notes."""
    by_q = _answer_map(answers)
    actions = [dict(a) for a in draft.get("actions") or []]
    notes: list[str] = []

    for q in questions:
        qid = q["id"]
        ans = by_q.get(qid)
        if not ans:
            continue
        option_id = ans.get("option_id")
        free_text = (ans.get("free_text") or "").strip()
        option = next(
            (o for o in q.get("options") or [] if o.get("id") == option_id),
            None,
        )
        value = dict(option.get("value") or {}) if option else {}
        if free_text:
            notes.append(f"{qid}: {free_text}")
            value["note"] = free_text

        if qid == "ownership_routing":
            for a in actions:
                if a.get("type") == "crm.assign_owner":
                    params = dict(a.get("params") or {})
                    if value.get("owner_user_id"):
                        params["owner_user_id"] = value["owner_user_id"]
                        params["owner_name"] = value.get("owner_name")
                        notes.append(
                            f"Assign unowned contacts to {value.get('owner_name')}"
                        )
                    elif value.get("routing") == "manual":
                        params["routing"] = "manual"
                        notes.append("Owner assignment left for manual routing rules")
                    if value.get("note"):
                        params["note"] = value["note"]
                    a["params"] = params
        elif qid == "notification_audience":
            audience = value.get("notify") or "team"
            if audience == "skip":
                actions = [a for a in actions if a.get("type") != "notification.create"]
                notes.append("Notifications omitted as requested")
            else:
                for a in actions:
                    if a.get("type") == "notification.create":
                        params = dict(a.get("params") or {})
                        params["audience"] = audience
                        if audience == "owner":
                            params["message"] = (
                                "You were assigned an unowned contact — complete the record."
                            )
                        else:
                            params["message"] = (
                                "Unowned contacts were assigned — review linked records."
                            )
                        if value.get("note"):
                            params["note"] = value["note"]
                        a["params"] = params
        elif qid == "company_priority_field":
            for a in actions:
                if a.get("type") in ("crm.update_property", "log"):
                    params = dict(a.get("params") or {})
                    if value.get("create_priority_property"):
                        params["property"] = "priority"
                        params["value"] = "Medium"
                        params["create_if_missing"] = True
                        notes.append("Will use Company Priority = Medium")
                    a["params"] = params

    trigger = draft["trigger_type"]
    name = draft["name"]
    definition = definition_from_draft(trigger, actions, configured=True)
    summary = human_summary(name, trigger, actions)
    summary["prompt"] = draft.get("summary", {}).get("prompt") or ""
    summary["clarify_notes"] = notes
    return {
        "name": name,
        "trigger_type": trigger,
        "actions": actions,
        "definition": definition,
        "summary": summary,
    }


def build_from_prompt(prompt: str) -> dict[str, Any]:
    """Intent recipes — first match wins (not keyword stacking)."""
    text = prompt.strip()
    lower = text.lower()

    recipes: list[tuple[str, str, str, list[dict[str, Any]]]] = [
        (
            r"unowned|assign\s+(an\s+)?owner|ownership|owner\s+property",
            "Assign owner when contact is created",
            "contact.created",
            [
                {
                    "type": "crm.assign_owner",
                    "params": {},
                },
                {
                    "type": "task.create",
                    "params": {
                        "title": "Confirm contact owner assignment",
                        "body": "Review ownership after automation assigned an owner.",
                    },
                },
                {
                    "type": "notification.create",
                    "params": {"message": "Contact needs ownership confirmation."},
                },
            ],
        ),
        (
            r"priority",
            "Set company priority when industry changes",
            "company.updated",
            [
                {
                    "type": "crm.update_property",
                    "params": {
                        "property": "priority",
                        "value": "Medium",
                    },
                },
                {
                    "type": "notification.create",
                    "params": {"message": "Company priority updated from industry change."},
                },
            ],
        ),
        (
            r"deal\s+stage|stage\s+change",
            "Notify when deal stage changes",
            "deal.stage_changed",
            [
                {
                    "type": "crm.log_activity",
                    "params": {
                        "subject": "Deal stage changed",
                        "activity_type": "note",
                    },
                },
                {
                    "type": "notification.create",
                    "params": {"message": "Deal stage changed — review next step."},
                },
            ],
        ),
        (
            r"form\s+(is\s+)?submitted|form\s+submit",
            "Follow up when a form is submitted",
            "contact.created",
            [
                {
                    "type": "email.send",
                    "params": {
                        "subject": "Thanks for reaching out",
                        "body": "We received your submission and will follow up shortly.",
                    },
                },
                {
                    "type": "task.create",
                    "params": {
                        "title": "Respond to form submission",
                        "body": "New form lead — follow up within one business day.",
                    },
                },
            ],
        ),
        (
            r"email\s+opened|opens?\s+(an\s+)?email",
            "Nurture when an email is opened",
            "email.opened",
            [
                {
                    "type": "delay",
                    "params": {"amount": 1, "unit": "days"},
                },
                {
                    "type": "task.create",
                    "params": {
                        "title": "Nurture follow-up — email opened",
                        "body": "Contact engaged with email — continue nurture.",
                    },
                },
            ],
        ),
        (
            r"email\s+clicked|clicks?\s+(an\s+)?email|website\s+engagement",
            "Follow up when an email link is clicked",
            "email.clicked",
            [
                {
                    "type": "notification.create",
                    "params": {"message": "Lead engaged with email content."},
                },
                {
                    "type": "task.create",
                    "params": {"title": "Reach out after email click"},
                },
            ],
        ),
        (
            r"ticket",
            "Follow up when a ticket is created",
            "ticket.created",
            [
                {
                    "type": "ticket.add_note",
                    "params": {"body": "Ticket enrolled in automation follow-up."},
                },
                {
                    "type": "task.create",
                    "params": {"title": "Ticket SLA follow-up"},
                },
            ],
        ),
        (
            r"company\s+(is\s+)?created|new\s+company",
            "Assign follow-up when a company is created",
            "company.created",
            [
                {
                    "type": "task.create",
                    "params": {
                        "title": "Assign company owner",
                        "body": "Establish ownership for the new company.",
                    },
                },
                {
                    "type": "crm.log_activity",
                    "params": {
                        "subject": "Company created — ownership review",
                        "activity_type": "note",
                    },
                },
            ],
        ),
        (
            r"deal\s+(is\s+)?created|new\s+deal|missing\s+amount",
            "Complete deal data when a deal is created",
            "deal.created",
            [
                {
                    "type": "task.create",
                    "params": {
                        "title": "Add deal amount",
                        "body": "Open deal is missing amount — update for forecast accuracy.",
                    },
                },
                {
                    "type": "notification.create",
                    "params": {"message": "Deal missing amount needs review."},
                },
            ],
        ),
        (
            r"contact\s+(is\s+)?created|new\s+contact",
            "Create follow-up when a contact is created",
            "contact.created",
            [
                {
                    "type": "task.create",
                    "params": {
                        "title": "Follow up with new contact",
                        "body": "New contact enrolled — complete first outreach.",
                    },
                },
            ],
        ),
    ]

    for pattern, name, trigger, actions in recipes:
        if re.search(pattern, lower):
            if re.search(r"delay|wait|after\s+\d", lower) and not any(
                a.get("type") == "delay" for a in actions
            ):
                actions = [
                    {"type": "delay", "params": {"amount": 1, "unit": "hours"}},
                    *actions,
                ]
            definition = definition_from_draft(trigger, actions, configured=True)
            summary = human_summary(name, trigger, actions)
            summary["prompt"] = text
            return {
                "name": name,
                "trigger_type": trigger,
                "actions": actions,
                "definition": definition,
                "summary": summary,
            }

    # Fallback: detect trigger, one concrete follow-up task
    trigger = "manual"
    trigger_map = [
        (r"contact", "contact.created"),
        (r"company", "company.created"),
        (r"deal", "deal.created"),
        (r"ticket", "ticket.created"),
        (r"task", "task.created"),
        (r"email", "email.opened"),
        (r"lead", "lead.created"),
    ]
    for pattern, t in trigger_map:
        if re.search(pattern, lower):
            trigger = t
            break

    snippet = text[:80] if len(text) <= 80 else text[:77] + "…"
    name = _clean_name(text, f"Automation: {snippet}")
    actions: list[dict[str, Any]] = [
        {
            "type": "task.create",
            "params": {
                "title": f"Follow up — {snippet}",
                "body": text[:400],
            },
        }
    ]
    if re.search(r"notif|alert|tell|notify", lower):
        actions.append(
            {
                "type": "notification.create",
                "params": {"message": text[:200]},
            }
        )
    if re.search(r"delay|wait", lower):
        actions.insert(0, {"type": "delay", "params": {"amount": 1, "unit": "hours"}})

    definition = definition_from_draft(trigger, actions, configured=True)
    summary = human_summary(name, trigger, actions)
    summary["prompt"] = text
    return {
        "name": name,
        "trigger_type": trigger,
        "actions": actions,
        "definition": definition,
        "summary": summary,
    }


def _proposal_steps(draft: dict[str, Any]) -> list[dict[str, str]]:
    """Numbered HubSpot-style plan steps for Approve and build."""
    steps: list[dict[str, str]] = [
        {
            "title": f"Enroll when: {draft['summary'].get('when') or draft['trigger_type']}",
            "detail": f"Trigger `{draft['trigger_type']}`",
        }
    ]
    for item in draft["summary"].get("then") or []:
        steps.append({"title": str(item), "detail": ""})
    return steps


def plan_from_prompt(
    prompt: str,
    *,
    portal: dict[str, Any] | None = None,
    answers: list[dict[str, Any]] | None = None,
    skip_remaining: bool = False,
    refine: str | None = None,
    approve: bool = False,
) -> dict[str, Any]:
    """Analyze → optional clarify → proposal; ready only when approve=True."""
    text = prompt.strip()
    refine_text = (refine or "").strip()
    if refine_text:
        text = f"{text}\n\nRefine: {refine_text}"

    questions = clarify_questions_for_prompt(prompt.strip(), portal=portal)
    answered = _answer_map(answers)
    pending = [q for q in questions if q["id"] not in answered]

    if pending and not skip_remaining and not approve:
        q = pending[0]
        idx = questions.index(q) + 1
        return {
            "status": "needs_clarification",
            "analysis": q.get("analysis")
            or "I analyzed your request and need one decision before building.",
            "question": q,
            "progress": {"current": idx, "total": len(questions)},
            "questions": questions,
            "prompt": prompt.strip(),
        }

    draft = build_from_prompt(text if refine_text else prompt.strip())
    draft = _apply_clarify_answers(draft, answers, questions=questions)
    notes = list(draft["summary"].get("clarify_notes") or [])
    # Default owner when ownership intent and no clarify answer but portal has owner.
    if _ownership_intent(prompt.lower()) and portal:
        for a in draft.get("actions") or []:
            if a.get("type") == "crm.assign_owner":
                params = dict(a.get("params") or {})
                if not params.get("owner_user_id") and portal.get("default_owner_id"):
                    params["owner_user_id"] = portal["default_owner_id"]
                    params["owner_name"] = portal.get("default_owner_name")
                    a["params"] = params
                    notes.append(
                        f"Assign unowned contacts to {portal.get('default_owner_name')}"
                    )
                break
        draft["definition"] = definition_from_draft(
            draft["trigger_type"], draft["actions"], configured=True
        )
        draft["summary"] = human_summary(
            draft["name"], draft["trigger_type"], draft["actions"]
        )
        draft["summary"]["prompt"] = prompt.strip()

    if refine_text:
        notes.append(f"Refined: {refine_text[:200]}")
    draft["summary"]["clarify_notes"] = notes

    steps = _proposal_steps(draft)
    if approve:
        draft["status"] = "ready"
        draft["analysis"] = (
            f'I\'ve created "{draft["name"]}" as a draft. '
            "Publishing will make it live and run on real data."
        )
        draft["proposal"] = {
            "name": draft["name"],
            "when": draft["summary"]["when"],
            "then": draft["summary"]["then"],
            "steps": steps,
            "notes": notes
            + [
                "Draft stays inactive until you publish.",
                "After creation, test a contact before going live.",
            ],
        }
        return draft

    draft["status"] = "proposal"
    draft["analysis"] = (
        "I will create an inactive workflow. No runs will start until you review and publish it."
    )
    draft["proposal"] = {
        "name": draft["name"],
        "when": draft["summary"]["when"],
        "then": draft["summary"]["then"],
        "steps": steps,
        "notes": notes
        + [
            "Draft stays inactive until you publish.",
            "After creation, test a contact before going live.",
        ],
        "definition": draft["definition"],
    }
    return draft
