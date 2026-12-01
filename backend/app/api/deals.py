"""Deals APIs (M10 + HubSpot parity)."""

from __future__ import annotations

import csv
import io
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import AuthContext, get_auth_context
from app.auth.rbac import require_permission
from app.config import Settings, get_settings
from app.crm.events import publish_crm_event
from app.crm.sales import ensure_default_pipeline, list_stages, move_deal_stage
from app.db.models.company import Company
from app.db.models.contact import Contact
from app.db.models.deal import Deal
from app.db.models.lead import Lead
from app.db.models.pipeline import Pipeline, PipelineStage
from app.deps import get_db
from app.workflows.jobs import drain_tenant_jobs

router = APIRouter(prefix="/v1/deals", tags=["deals"])

DEAL_PRIORITIES = frozenset({"low", "medium", "high"})
DEAL_SORT_KEYS = frozenset(
    {
        "created",
        "updated",
        "name",
        "amount",
        "close_date",
        "status",
    }
)


class DealCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    pipeline_id: UUID | None = None
    stage_id: UUID | None = None
    contact_id: UUID | None = None
    company_id: UUID | None = None
    lead_id: UUID | None = None
    amount: Decimal | None = None
    currency: str = Field(default="USD", max_length=3)
    expected_close_date: date | None = None
    owner_user_id: UUID | None = None
    deal_type: str | None = Field(default=None, max_length=64)
    priority: str | None = Field(default=None, max_length=16)
    description: str | None = None
    metadata: dict | None = None


class DealUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=255)
    contact_id: UUID | None = None
    company_id: UUID | None = None
    lead_id: UUID | None = None
    amount: Decimal | None = None
    currency: str | None = Field(default=None, max_length=3)
    expected_close_date: date | None = None
    status: str | None = Field(default=None, max_length=32)
    owner_user_id: UUID | None = None
    deal_type: str | None = Field(default=None, max_length=64)
    priority: str | None = Field(default=None, max_length=16)
    description: str | None = None
    closed_lost_reason: str | None = Field(default=None, max_length=255)
    closed_won_reason: str | None = Field(default=None, max_length=255)
    metadata: dict | None = None
    clear_contact_id: bool = False
    clear_company_id: bool = False
    clear_lead_id: bool = False
    clear_owner_user_id: bool = False
    clear_expected_close_date: bool = False


class DealStageMove(BaseModel):
    stage_id: UUID


class DealBulkBody(BaseModel):
    action: str = Field(
        ...,
        pattern="^(delete|restore|change_stage|assign)$",
    )
    ids: list[UUID] = Field(..., min_length=1, max_length=200)
    stage_id: UUID | None = None
    owner_user_id: UUID | None = None


def _item(row: Deal) -> dict:
    return {
        "id": str(row.id),
        "name": row.name,
        "pipeline_id": str(row.pipeline_id),
        "stage_id": str(row.stage_id),
        "contact_id": str(row.contact_id) if row.contact_id else None,
        "company_id": str(row.company_id) if row.company_id else None,
        "lead_id": str(row.lead_id) if row.lead_id else None,
        "amount": float(row.amount) if row.amount is not None else None,
        "currency": row.currency,
        "expected_close_date": (
            row.expected_close_date.isoformat() if row.expected_close_date else None
        ),
        "status": row.status,
        "deal_type": row.deal_type,
        "priority": row.priority,
        "description": row.description,
        "closed_lost_reason": row.closed_lost_reason,
        "closed_won_reason": row.closed_won_reason,
        "owner_user_id": str(row.owner_user_id) if row.owner_user_id else None,
        "soft_deleted_at": (
            row.soft_deleted_at.isoformat() if row.soft_deleted_at else None
        ),
        "metadata": row.metadata_json,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


async def _validate_optional(
    db: AsyncSession,
    tenant_id: str,
    *,
    contact_id: UUID | None,
    company_id: UUID | None,
    lead_id: UUID | None,
) -> None:
    if contact_id is not None:
        c = await db.get(Contact, contact_id)
        if c is None or c.tenant_id != tenant_id:
            raise HTTPException(status_code=400, detail="Invalid contact_id")
    if company_id is not None:
        co = await db.get(Company, company_id)
        if co is None or co.tenant_id != tenant_id:
            raise HTTPException(status_code=400, detail="Invalid company_id")
    if lead_id is not None:
        lead = await db.get(Lead, lead_id)
        if lead is None or lead.tenant_id != tenant_id:
            raise HTTPException(status_code=400, detail="Invalid lead_id")


def _normalize_priority(value: str | None) -> str | None:
    if value is None or value == "":
        return None
    v = value.strip().lower()
    if v not in DEAL_PRIORITIES:
        raise HTTPException(status_code=400, detail="Invalid priority")
    return v


@router.get("")
async def list_deals(
    ctx: AuthContext = Depends(get_auth_context),
    pipeline_id: UUID | None = Query(default=None),
    stage_id: UUID | None = Query(default=None),
    status: str | None = Query(default=None),
    contact_id: UUID | None = Query(default=None),
    company_id: UUID | None = Query(default=None),
    lead_id: UUID | None = Query(default=None),
    owner_user_id: UUID | None = Query(default=None),
    q: str | None = Query(default=None),
    deal_type: str | None = Query(default=None),
    deleted_only: bool = Query(default=False),
    sort: str = Query(default="updated"),
    sort_dir: str = Query(default="desc"),
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "deals.read")
    stmt = select(Deal).where(Deal.tenant_id == ctx.tenant_id)
    if deleted_only:
        stmt = stmt.where(Deal.soft_deleted_at.is_not(None))
    else:
        stmt = stmt.where(Deal.soft_deleted_at.is_(None))
    if pipeline_id:
        stmt = stmt.where(Deal.pipeline_id == pipeline_id)
    if stage_id:
        stmt = stmt.where(Deal.stage_id == stage_id)
    if status:
        stmt = stmt.where(Deal.status == status.strip().lower())
    if contact_id:
        stmt = stmt.where(Deal.contact_id == contact_id)
    if company_id:
        stmt = stmt.where(Deal.company_id == company_id)
    if lead_id:
        stmt = stmt.where(Deal.lead_id == lead_id)
    if owner_user_id:
        stmt = stmt.where(Deal.owner_user_id == owner_user_id)
    if deal_type:
        stmt = stmt.where(Deal.deal_type == deal_type.strip())
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(Deal.name.ilike(like), Deal.description.ilike(like))
        )

    sort_key = sort if sort in DEAL_SORT_KEYS else "updated"
    sort_col = {
        "created": Deal.created_at,
        "updated": Deal.updated_at,
        "name": Deal.name,
        "amount": Deal.amount,
        "close_date": Deal.expected_close_date,
        "status": Deal.status,
    }[sort_key]
    order = sort_col.asc() if sort_dir.lower() == "asc" else sort_col.desc()

    count_stmt = select(func.count()).select_from(Deal).where(Deal.tenant_id == ctx.tenant_id)
    if deleted_only:
        count_stmt = count_stmt.where(Deal.soft_deleted_at.is_not(None))
    else:
        count_stmt = count_stmt.where(Deal.soft_deleted_at.is_(None))
    if pipeline_id:
        count_stmt = count_stmt.where(Deal.pipeline_id == pipeline_id)
    if stage_id:
        count_stmt = count_stmt.where(Deal.stage_id == stage_id)
    if status:
        count_stmt = count_stmt.where(Deal.status == status.strip().lower())
    if contact_id:
        count_stmt = count_stmt.where(Deal.contact_id == contact_id)
    if company_id:
        count_stmt = count_stmt.where(Deal.company_id == company_id)
    if lead_id:
        count_stmt = count_stmt.where(Deal.lead_id == lead_id)
    if owner_user_id:
        count_stmt = count_stmt.where(Deal.owner_user_id == owner_user_id)
    if deal_type:
        count_stmt = count_stmt.where(Deal.deal_type == deal_type.strip())
    if q and q.strip():
        like = f"%{q.strip()}%"
        count_stmt = count_stmt.where(
            or_(Deal.name.ilike(like), Deal.description.ilike(like))
        )

    total = await db.scalar(count_stmt)
    rows = (await db.scalars(stmt.order_by(order).offset(offset).limit(limit))).all()
    return {"items": [_item(r) for r in rows], "total": int(total or 0)}


@router.post("")
async def create_deal(
    payload: DealCreate,
    background_tasks: BackgroundTasks,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    await require_permission(ctx, db, "deals.write")
    await _validate_optional(
        db,
        ctx.tenant_id,
        contact_id=payload.contact_id,
        company_id=payload.company_id,
        lead_id=payload.lead_id,
    )

    if payload.pipeline_id:
        pipeline = await db.get(Pipeline, payload.pipeline_id)
        if pipeline is None or pipeline.tenant_id != ctx.tenant_id:
            raise HTTPException(status_code=400, detail="Invalid pipeline_id")
    else:
        pipeline = await ensure_default_pipeline(db, tenant_id=ctx.tenant_id)

    stages = await list_stages(db, tenant_id=ctx.tenant_id, pipeline_id=pipeline.id)
    if not stages:
        raise HTTPException(status_code=400, detail="Pipeline has no stages")

    if payload.stage_id:
        stage = await db.get(PipelineStage, payload.stage_id)
        if (
            stage is None
            or stage.tenant_id != ctx.tenant_id
            or stage.pipeline_id != pipeline.id
        ):
            raise HTTPException(status_code=400, detail="Invalid stage_id")
    else:
        stage = stages[0]

    status = "open"
    if stage.is_closed_won:
        status = "won"
    elif stage.is_closed_lost:
        status = "lost"

    owner = payload.owner_user_id
    if owner is None and getattr(ctx, "user_id", None):
        owner = ctx.user_id

    row = Deal(
        tenant_id=ctx.tenant_id,
        name=payload.name.strip(),
        pipeline_id=pipeline.id,
        stage_id=stage.id,
        contact_id=payload.contact_id,
        company_id=payload.company_id,
        lead_id=payload.lead_id,
        amount=payload.amount,
        currency=(payload.currency or "USD").upper()[:3],
        expected_close_date=payload.expected_close_date,
        status=status,
        deal_type=(payload.deal_type.strip() if payload.deal_type else None),
        priority=_normalize_priority(payload.priority),
        description=payload.description,
        owner_user_id=owner,
        metadata_json=payload.metadata,
    )
    db.add(row)
    await db.flush()
    await publish_crm_event(
        db,
        tenant_id=ctx.tenant_id,
        event_type="deal.created",
        aggregate_type="deal",
        aggregate_id=row.id,
        payload={
            "deal_id": str(row.id),
            "name": row.name,
            "stage_id": str(row.stage_id),
            "contact_id": str(row.contact_id) if row.contact_id else None,
            "company_id": str(row.company_id) if row.company_id else None,
            "amount": str(row.amount) if row.amount is not None else None,
            "owner_user_id": str(row.owner_user_id) if row.owner_user_id else None,
            "status": row.status,
        },
    )
    await db.commit()
    await db.refresh(row)
    background_tasks.add_task(drain_tenant_jobs, ctx.tenant_id, settings.database_url)
    return _item(row)


@router.post("/bulk")
async def bulk_deals(
    payload: DealBulkBody,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "deals.write")
    rows = (
        await db.scalars(
            select(Deal).where(
                Deal.tenant_id == ctx.tenant_id,
                Deal.id.in_(payload.ids),
            )
        )
    ).all()
    if len(rows) != len(set(payload.ids)):
        raise HTTPException(status_code=404, detail="One or more deals not found")

    now = datetime.now(timezone.utc)
    if payload.action == "delete":
        for row in rows:
            row.soft_deleted_at = now
            row.updated_at = now
    elif payload.action == "restore":
        for row in rows:
            row.soft_deleted_at = None
            row.updated_at = now
    elif payload.action == "change_stage":
        if payload.stage_id is None:
            raise HTTPException(status_code=400, detail="stage_id required")
        stage = await db.get(PipelineStage, payload.stage_id)
        if stage is None or stage.tenant_id != ctx.tenant_id:
            raise HTTPException(status_code=400, detail="Invalid stage_id")
        for row in rows:
            if row.pipeline_id != stage.pipeline_id:
                raise HTTPException(
                    status_code=400,
                    detail="Stage does not match deal pipeline",
                )
            await move_deal_stage(db, deal=row, stage=stage)
    elif payload.action == "assign":
        for row in rows:
            row.owner_user_id = payload.owner_user_id
            row.updated_at = now

    await db.commit()
    return {"ok": True, "count": len(rows)}


@router.get("/export")
async def export_deals(
    ctx: AuthContext = Depends(get_auth_context),
    pipeline_id: UUID | None = Query(default=None),
    owner_user_id: UUID | None = Query(default=None),
    q: str | None = Query(default=None),
    deleted_only: bool = Query(default=False),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "deals.read")
    stmt = select(Deal).where(Deal.tenant_id == ctx.tenant_id)
    if deleted_only:
        stmt = stmt.where(Deal.soft_deleted_at.is_not(None))
    else:
        stmt = stmt.where(Deal.soft_deleted_at.is_(None))
    if pipeline_id:
        stmt = stmt.where(Deal.pipeline_id == pipeline_id)
    if owner_user_id:
        stmt = stmt.where(Deal.owner_user_id == owner_user_id)
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(Deal.name.ilike(like), Deal.description.ilike(like))
        )
    rows = (
        await db.scalars(stmt.order_by(Deal.updated_at.desc()).limit(2000))
    ).all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "name",
            "amount",
            "currency",
            "pipeline_id",
            "stage_id",
            "expected_close_date",
            "deal_type",
            "priority",
            "description",
            "owner_user_id",
            "contact_id",
            "company_id",
            "status",
        ]
    )
    for row in rows:
        writer.writerow(
            [
                row.name,
                str(row.amount) if row.amount is not None else "",
                row.currency or "USD",
                str(row.pipeline_id),
                str(row.stage_id),
                row.expected_close_date.isoformat() if row.expected_close_date else "",
                row.deal_type or "",
                row.priority or "",
                (row.description or "").replace("\n", " ").strip(),
                str(row.owner_user_id) if row.owner_user_id else "",
                str(row.contact_id) if row.contact_id else "",
                str(row.company_id) if row.company_id else "",
                row.status,
            ]
        )
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={
            "Content-Disposition": 'attachment; filename="deals-export.csv"'
        },
    )


@router.post("/import")
async def import_deals(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    file: UploadFile = File(...),
):
    await require_permission(ctx, db, "deals.write")
    raw = await file.read()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail="CSV must be UTF-8") from exc

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise HTTPException(status_code=400, detail="CSV has no header row")

    def _cell(row: dict, *keys: str) -> str:
        lower = {
            str(k).strip().lower(): (v or "") for k, v in row.items() if k is not None
        }
        for key in keys:
            val = lower.get(key.lower())
            if val is not None and str(val).strip():
                return str(val).strip()
        return ""

    pipeline = await ensure_default_pipeline(db, tenant_id=ctx.tenant_id)
    stages = await list_stages(db, tenant_id=ctx.tenant_id, pipeline_id=pipeline.id)
    if not stages:
        raise HTTPException(status_code=400, detail="Pipeline has no stages")
    stages_by_name = {s.name.lower(): s for s in stages}
    default_stage = stages[0]

    batch_id = uuid.uuid4().hex[:16]
    created = 0
    errors: list[dict] = []

    for i, row in enumerate(reader, start=2):
        name = _cell(row, "name", "Deal name", "Deal Name", "Title")
        if not name:
            errors.append({"row": i, "error": "name required"})
            continue

        stage_name = _cell(row, "stage", "Deal stage", "Deal Stage", "stage_name")
        stage_id_raw = _cell(row, "stage_id")
        stage = default_stage
        if stage_id_raw:
            try:
                sid = UUID(stage_id_raw)
                match = next((s for s in stages if s.id == sid), None)
                if match:
                    stage = match
            except ValueError:
                errors.append({"row": i, "error": "invalid stage_id"})
                continue
        elif stage_name:
            stage = stages_by_name.get(stage_name.lower(), default_stage)

        amount_raw = _cell(row, "amount", "Amount", "Deal Amount")
        amount: Decimal | None = None
        if amount_raw:
            cleaned = amount_raw.replace(",", "").replace("$", "").strip()
            try:
                amount = Decimal(cleaned)
            except (InvalidOperation, ValueError):
                errors.append({"row": i, "error": "invalid amount"})
                continue

        close_raw = _cell(
            row, "expected_close_date", "close_date", "Close date", "Close Date"
        )
        close_date = None
        if close_raw:
            try:
                close_date = date.fromisoformat(close_raw[:10])
            except ValueError:
                parsed = None
                for fmt in ("%m/%d/%Y", "%d/%m/%Y", "%Y/%m/%d"):
                    try:
                        parsed = datetime.strptime(close_raw, fmt).date()
                        break
                    except ValueError:
                        continue
                if parsed is None:
                    errors.append({"row": i, "error": "invalid close date"})
                    continue
                close_date = parsed

        currency = (_cell(row, "currency", "Currency") or "USD").upper()[:3]
        deal_type = _cell(row, "deal_type", "Deal type", "Deal Type") or None
        priority_raw = _cell(row, "priority", "Priority") or None
        try:
            priority = _normalize_priority(priority_raw) if priority_raw else None
        except HTTPException:
            priority = None
        description = _cell(row, "description", "Description", "Notes") or None

        status = "open"
        if stage.is_closed_won:
            status = "won"
        elif stage.is_closed_lost:
            status = "lost"

        db.add(
            Deal(
                tenant_id=ctx.tenant_id,
                name=name[:255],
                pipeline_id=pipeline.id,
                stage_id=stage.id,
                amount=amount,
                currency=currency,
                expected_close_date=close_date,
                status=status,
                deal_type=deal_type[:64] if deal_type else None,
                priority=priority,
                description=description,
                owner_user_id=getattr(ctx, "user_id", None),
                metadata_json={"import_batch_id": batch_id},
            )
        )
        created += 1

    await db.commit()
    return {
        "ok": True,
        "import_batch_id": batch_id,
        "created": created,
        "errors": errors[:50],
        "error_count": len(errors),
    }


@router.get("/{deal_id}")
async def get_deal(
    deal_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "deals.read")
    row = await db.get(Deal, deal_id)
    if row is None or row.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Deal not found")
    return _item(row)


@router.patch("/{deal_id}")
async def update_deal(
    deal_id: UUID,
    payload: DealUpdate,
    background_tasks: BackgroundTasks,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    await require_permission(ctx, db, "deals.write")
    row = await db.get(Deal, deal_id)
    if row is None or row.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Deal not found")
    data = payload.model_dump(exclude_unset=True)
    clear_contact = data.pop("clear_contact_id", False)
    clear_company = data.pop("clear_company_id", False)
    clear_lead = data.pop("clear_lead_id", False)
    clear_owner = data.pop("clear_owner_user_id", False)
    clear_close = data.pop("clear_expected_close_date", False)
    if "metadata" in data:
        row.metadata_json = data.pop("metadata")
    if "name" in data and data["name"]:
        data["name"] = str(data["name"]).strip()
    if "currency" in data and data["currency"]:
        data["currency"] = str(data["currency"]).upper()[:3]
    if "status" in data and data["status"]:
        data["status"] = str(data["status"]).strip().lower()
    if "deal_type" in data and data["deal_type"]:
        data["deal_type"] = str(data["deal_type"]).strip()
    if "priority" in data:
        data["priority"] = _normalize_priority(data["priority"])
    if clear_contact:
        data["contact_id"] = None
    if clear_company:
        data["company_id"] = None
    if clear_lead:
        data["lead_id"] = None
    if clear_owner:
        data["owner_user_id"] = None
    if clear_close:
        data["expected_close_date"] = None
    await _validate_optional(
        db,
        ctx.tenant_id,
        contact_id=data.get("contact_id", row.contact_id),
        company_id=data.get("company_id", row.company_id),
        lead_id=data.get("lead_id", row.lead_id),
    )
    prev_owner = row.owner_user_id
    changed_fields: list[str] = []
    for key, value in data.items():
        if getattr(row, key, None) != value:
            changed_fields.append(key)
        setattr(row, key, value)
    row.updated_at = datetime.now(timezone.utc)
    if changed_fields:
        await publish_crm_event(
            db,
            tenant_id=ctx.tenant_id,
            event_type="deal.updated",
            aggregate_type="deal",
            aggregate_id=row.id,
            payload={
                "deal_id": str(row.id),
                "contact_id": str(row.contact_id) if row.contact_id else None,
                "company_id": str(row.company_id) if row.company_id else None,
                "stage_id": str(row.stage_id),
                "owner_user_id": str(row.owner_user_id) if row.owner_user_id else None,
                "changed_fields": changed_fields,
            },
        )
    if "owner_user_id" in changed_fields:
        await publish_crm_event(
            db,
            tenant_id=ctx.tenant_id,
            event_type="deal.owner_changed",
            aggregate_type="deal",
            aggregate_id=row.id,
            payload={
                "deal_id": str(row.id),
                "owner_user_id": str(row.owner_user_id) if row.owner_user_id else None,
                "previous_owner_user_id": str(prev_owner) if prev_owner else None,
                "changed_fields": ["owner_user_id"],
            },
        )
    await db.commit()
    await db.refresh(row)
    if changed_fields:
        background_tasks.add_task(drain_tenant_jobs, ctx.tenant_id, settings.database_url)
    return _item(row)


@router.patch("/{deal_id}/stage")
async def patch_deal_stage(
    deal_id: UUID,
    payload: DealStageMove,
    background_tasks: BackgroundTasks,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    await require_permission(ctx, db, "deals.write")
    row = await db.get(Deal, deal_id)
    if row is None or row.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Deal not found")
    if row.soft_deleted_at is not None:
        raise HTTPException(status_code=400, detail="Deal is deleted")
    stage = await db.get(PipelineStage, payload.stage_id)
    if stage is None or stage.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=400, detail="Invalid stage_id")
    previous_stage_id = row.stage_id
    try:
        await move_deal_stage(db, deal=row, stage=stage)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if previous_stage_id != row.stage_id:
        await publish_crm_event(
            db,
            tenant_id=ctx.tenant_id,
            event_type="deal.stage_changed",
            aggregate_type="deal",
            aggregate_id=row.id,
            payload={
                "deal_id": str(row.id),
                "name": row.name,
                "stage_id": str(row.stage_id),
                "previous_stage_id": str(previous_stage_id),
                "contact_id": str(row.contact_id) if row.contact_id else None,
                "company_id": str(row.company_id) if row.company_id else None,
                "status": row.status,
                "changed_fields": ["stage_id"],
            },
        )
    await db.commit()
    await db.refresh(row)
    if previous_stage_id != row.stage_id:
        background_tasks.add_task(drain_tenant_jobs, ctx.tenant_id, settings.database_url)
    return _item(row)


@router.post("/{deal_id}/restore")
async def restore_deal(
    deal_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "deals.write")
    row = await db.get(Deal, deal_id)
    if row is None or row.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Deal not found")
    row.soft_deleted_at = None
    row.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(row)
    return _item(row)


@router.delete("/{deal_id}")
async def delete_deal(
    deal_id: UUID,
    hard: bool = Query(default=False),
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "deals.write")
    row = await db.get(Deal, deal_id)
    if row is None or row.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Deal not found")
    if hard:
        await db.delete(row)
    else:
        row.soft_deleted_at = datetime.now(timezone.utc)
        row.updated_at = datetime.now(timezone.utc)
    await db.commit()
    return {"ok": True}
