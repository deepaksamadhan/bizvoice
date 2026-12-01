"""Durable workflow job drain (after-commit processing)."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import get_settings
from app.db.models.crm_event import WorkflowJob
from app.workflows.service import dispatch_trigger, payload_matches_conditions

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 5


def _session_factory_for_url(
    database_url: str,
) -> tuple[async_sessionmaker[AsyncSession], object]:
    engine = create_async_engine(database_url, pool_pre_ping=True)
    factory = async_sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False, autoflush=False
    )
    return factory, engine


async def process_pending_workflow_jobs(
    *,
    tenant_id: str | None = None,
    limit: int = 25,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
    database_url: str | None = None,
) -> dict[str, int]:
    """Claim and execute pending workflow jobs for a tenant (or all)."""
    owned_engine = None
    if session_factory is None:
        url = database_url or get_settings().database_url
        factory, owned_engine = _session_factory_for_url(url)
    else:
        factory = session_factory
    worker_id = f"worker-{uuid4().hex[:8]}"

    try:
        return await _process_with_factory(
            factory, tenant_id=tenant_id, limit=limit, worker_id=worker_id
        )
    finally:
        if owned_engine is not None:
            await owned_engine.dispose()  # type: ignore[union-attr]


async def _process_with_factory(
    factory: async_sessionmaker[AsyncSession],
    *,
    tenant_id: str | None,
    limit: int,
    worker_id: str,
) -> dict[str, int]:
    processed = 0
    succeeded = 0
    failed = 0
    async with factory() as session:
        stmt = (
            select(WorkflowJob)
            .where(
                WorkflowJob.status == "pending",
                WorkflowJob.available_at <= datetime.now(timezone.utc),
            )
            .order_by(WorkflowJob.created_at.asc())
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        if tenant_id:
            stmt = stmt.where(WorkflowJob.tenant_id == tenant_id)
        jobs = (await session.scalars(stmt)).all()
        now = datetime.now(timezone.utc)
        for job in jobs:
            job.status = "running"
            job.locked_at = now
            job.locked_by = worker_id
            job.attempts = int(job.attempts or 0) + 1
        await session.commit()
        job_ids = [j.id for j in jobs]

    for job_id in job_ids:
        async with factory() as session:
            job = await session.get(WorkflowJob, job_id)
            if job is None:
                continue
            processed += 1
            try:
                payload = dict(job.payload or {})
                runs = await dispatch_trigger(
                    session,
                    tenant_id=job.tenant_id,
                    trigger_type=job.trigger_type,
                    payload=payload,
                    condition_matcher=payload_matches_conditions,
                )
                job.status = "succeeded"
                job.last_error = None
                if runs:
                    job.workflow_run_id = runs[0].id
                await session.commit()
                succeeded += 1
            except Exception as exc:  # noqa: BLE001
                logger.exception("workflow job %s failed", job_id)
                job = await session.get(WorkflowJob, job_id)
                if job is None:
                    failed += 1
                    continue
                job.last_error = str(exc)[:2000]
                if job.attempts >= MAX_ATTEMPTS:
                    job.status = "dead"
                else:
                    job.status = "pending"
                    job.available_at = datetime.now(timezone.utc) + timedelta(
                        seconds=min(300, 5 * (2 ** max(job.attempts - 1, 0)))
                    )
                job.locked_at = None
                job.locked_by = None
                await session.commit()
                failed += 1

    return {
        "processed": processed,
        "succeeded": succeeded,
        "failed": failed,
    }


async def drain_tenant_jobs(
    tenant_id: str, database_url: str | None = None
) -> None:
    """BackgroundTasks-friendly wrapper.

    Pass ``database_url`` from the request Settings dependency so drains hit the
    same DB as the request (FastAPI overrides do not affect cached get_settings).
    """
    try:
        await process_pending_workflow_jobs(
            tenant_id=tenant_id, limit=50, database_url=database_url
        )
    except Exception:  # noqa: BLE001
        logger.exception("drain_tenant_jobs failed tenant=%s", tenant_id)
