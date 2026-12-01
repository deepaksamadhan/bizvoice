"""CRM domain event publisher (transactional outbox → workflow_jobs)."""

from __future__ import annotations

import logging
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.crm_event import CrmEvent, WorkflowJob

logger = logging.getLogger(__name__)

# Canonical CRM trigger types used by the workflow engine.
CRM_EVENT_TYPES = frozenset(
    {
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
        "email.sent",
        "email.opened",
        "email.clicked",
    }
)


async def publish_crm_event(
    session: AsyncSession,
    *,
    tenant_id: str,
    event_type: str,
    aggregate_type: str,
    aggregate_id: UUID,
    payload: dict[str, Any] | None = None,
    enqueue_workflow: bool = True,
) -> CrmEvent:
    """Insert crm_events (+ pending workflow_jobs) in the current transaction.

    Callers must commit the surrounding transaction, then drain jobs
    (BackgroundTasks / process_pending_workflow_jobs).
    """
    etype = (event_type or "").strip()
    event = CrmEvent(
        id=uuid4(),
        tenant_id=tenant_id,
        event_type=etype,
        aggregate_type=aggregate_type,
        aggregate_id=aggregate_id,
        payload=payload or {},
    )
    session.add(event)
    await session.flush()

    if enqueue_workflow:
        job = WorkflowJob(
            id=uuid4(),
            tenant_id=tenant_id,
            crm_event_id=event.id,
            trigger_type=etype,
            payload={
                **(payload or {}),
                "event_id": str(event.id),
                "aggregate_type": aggregate_type,
                "aggregate_id": str(aggregate_id),
            },
            status="pending",
            idempotency_key=f"event:{event.id}",
        )
        session.add(job)
        await session.flush()

    return event
