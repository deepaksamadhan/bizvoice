"""Sales engine helpers: default pipeline, stage moves, activity hooks."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.crm.service import append_activity
from app.db.models.deal import Deal
from app.db.models.pipeline import Pipeline, PipelineStage

# HubSpot Sales Pipeline defaults: (name, position, won, lost, probability%)
DEFAULT_STAGE_SPECS: tuple[tuple[str, int, bool, bool, Decimal], ...] = (
    ("Appointment Scheduled", 0, False, False, Decimal("20")),
    ("Qualified To Buy", 1, False, False, Decimal("40")),
    ("Presentation Scheduled", 2, False, False, Decimal("60")),
    ("Decision Maker Bought-In", 3, False, False, Decimal("80")),
    ("Contract Sent", 4, False, False, Decimal("90")),
    ("Closed Won", 5, True, False, Decimal("100")),
    ("Closed Lost", 6, False, True, Decimal("0")),
)

DEFAULT_PIPELINE_NAME = "Sales Pipeline"


def seed_default_stages(
    session: AsyncSession, *, tenant_id: str, pipeline_id: UUID
) -> None:
    for name, position, won, lost, probability in DEFAULT_STAGE_SPECS:
        session.add(
            PipelineStage(
                tenant_id=tenant_id,
                pipeline_id=pipeline_id,
                name=name,
                position=position,
                is_closed_won=won,
                is_closed_lost=lost,
                probability=probability,
            )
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

    pipeline = Pipeline(
        tenant_id=tenant_id, name=DEFAULT_PIPELINE_NAME, is_default=True
    )
    session.add(pipeline)
    await session.flush()
    seed_default_stages(session, tenant_id=tenant_id, pipeline_id=pipeline.id)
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


def weighted_amount(amount: Decimal | None, probability: Decimal | float | int) -> Decimal:
    if amount is None:
        return Decimal("0")
    pct = Decimal(str(probability))
    return (amount * pct / Decimal("100")).quantize(Decimal("0.01"))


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
