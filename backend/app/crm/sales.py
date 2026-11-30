"""Sales engine helpers: default pipeline, stage moves, activity hooks."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.crm.service import append_activity
from app.db.models.deal import Deal
from app.db.models.pipeline import Pipeline, PipelineStage

DEFAULT_STAGE_SPECS = (
    ("New", 0, False, False),
    ("Qualified", 1, False, False),
    ("Proposal", 2, False, False),
    ("Won", 3, True, False),
    ("Lost", 4, False, True),
)


async def ensure_default_pipeline(
    session: AsyncSession, *, tenant_id: str
) -> Pipeline:
    row = await session.scalar(
        select(Pipeline).where(
            Pipeline.tenant_id == tenant_id,
            Pipeline.is_default.is_(True),
        )
    )
    if row is not None:
        return row

    any_pipeline = await session.scalar(
        select(Pipeline).where(Pipeline.tenant_id == tenant_id)
    )
    if any_pipeline is not None:
        any_pipeline.is_default = True
        await session.flush()
        return any_pipeline

    pipeline = Pipeline(tenant_id=tenant_id, name="Default Sales", is_default=True)
    session.add(pipeline)
    await session.flush()
    for name, position, won, lost in DEFAULT_STAGE_SPECS:
        session.add(
            PipelineStage(
                tenant_id=tenant_id,
                pipeline_id=pipeline.id,
                name=name,
                position=position,
                is_closed_won=won,
                is_closed_lost=lost,
            )
        )
    await session.flush()
    return pipeline


async def list_stages(
    session: AsyncSession, *, tenant_id: str, pipeline_id: UUID
) -> list[PipelineStage]:
    rows = (
        await session.scalars(
            select(PipelineStage)
            .where(
                PipelineStage.tenant_id == tenant_id,
                PipelineStage.pipeline_id == pipeline_id,
            )
            .order_by(PipelineStage.position.asc())
        )
    ).all()
    return list(rows)


async def move_deal_stage(
    session: AsyncSession,
    *,
    deal: Deal,
    stage: PipelineStage,
) -> Deal:
    if stage.pipeline_id != deal.pipeline_id:
        raise ValueError("Stage does not belong to deal pipeline")
    if stage.tenant_id != deal.tenant_id:
        raise ValueError("Stage tenant mismatch")

    previous = deal.stage_id
    deal.stage_id = stage.id
    if stage.is_closed_won:
        deal.status = "won"
    elif stage.is_closed_lost:
        deal.status = "lost"
    elif deal.status in {"won", "lost"}:
        deal.status = "open"
    deal.updated_at = datetime.now(timezone.utc)
    await session.flush()

    if deal.contact_id is not None and previous != stage.id:
        await append_activity(
            session,
            tenant_id=deal.tenant_id,
            contact_id=deal.contact_id,
            company_id=deal.company_id,
            activity_type="system",
            subject=f"Deal stage → {stage.name}",
            body=deal.name,
            source_type="deal",
            source_id=str(deal.id),
            metadata={"stage_id": str(stage.id), "status": deal.status},
        )
    return deal
