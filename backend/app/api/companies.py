"""Companies CRM APIs (M9 + HubSpot Companies parity)."""

from __future__ import annotations

import csv
import io
import uuid
from datetime import datetime, timezone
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
from app.db.models.company import Company
from app.db.models.contact import Contact
from app.db.models.contact_company import ContactCompany
from app.db.models.deal import Deal
from app.db.models.membership import Membership
from app.db.models.user import User
from app.deps import get_db
from app.workflows.jobs import drain_tenant_jobs

router = APIRouter(prefix="/v1/companies", tags=["companies"])

COMPANY_SORT_KEYS = frozenset({"created", "updated", "name", "domain"})


class CompanyCreate(BaseModel):
    name: str | None = Field(default=None, max_length=255)
    domain: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=32)
    owner_user_id: UUID | None = None
    industry: str | None = Field(default=None, max_length=120)
    company_type: str | None = Field(default=None, max_length=64)
    city: str | None = Field(default=None, max_length=120)
    state: str | None = Field(default=None, max_length=120)
    postal_code: str | None = Field(default=None, max_length=32)
    country: str | None = Field(default=None, max_length=120)
    number_of_employees: str | None = Field(default=None, max_length=64)
    lifecycle_status: str | None = Field(default="lead", max_length=32)
    prospecting_recommended: bool | None = None
    target_account: bool | None = None
    icp_tier: str | None = Field(default=None, max_length=32)
    metadata: dict | None = None


class CompanyUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=255)
    domain: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=32)
    owner_user_id: UUID | None = None
    clear_owner: bool = False
    industry: str | None = Field(default=None, max_length=120)
    company_type: str | None = Field(default=None, max_length=64)
    city: str | None = Field(default=None, max_length=120)
    state: str | None = Field(default=None, max_length=120)
    postal_code: str | None = Field(default=None, max_length=32)
    country: str | None = Field(default=None, max_length=120)
    number_of_employees: str | None = Field(default=None, max_length=64)
    lifecycle_status: str | None = Field(default=None, max_length=32)
    prospecting_recommended: bool | None = None
    target_account: bool | None = None
    icp_tier: str | None = Field(default=None, max_length=32)
    metadata: dict | None = None


class CompanyBulkBody(BaseModel):
    action: str = Field(
        ...,
        pattern="^(delete|restore|change_lifecycle|assign|recommend|unrecommend|mark_target|unmark_target)$",
    )
    ids: list[UUID] = Field(..., min_length=1, max_length=200)
    lifecycle_status: str | None = Field(default=None, max_length=32)
    owner_user_id: UUID | None = None


def _item(c: Company) -> dict:
    return {
        "id": str(c.id),
        "name": c.name,
        "domain": c.domain,
        "phone": c.phone,
        "owner_user_id": str(c.owner_user_id) if c.owner_user_id else None,
        "industry": c.industry,
        "company_type": c.company_type,
        "city": c.city,
        "state": c.state,
        "postal_code": c.postal_code,
        "country": c.country,
        "number_of_employees": c.number_of_employees,
        "lifecycle_status": c.lifecycle_status,
        "prospecting_recommended": bool(c.prospecting_recommended),
        "target_account": bool(getattr(c, "target_account", False)),
        "icp_tier": getattr(c, "icp_tier", None),
        "metadata": c.metadata_json,
        "soft_deleted_at": (
            c.soft_deleted_at.isoformat() if c.soft_deleted_at else None
        ),
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "updated_at": c.updated_at.isoformat() if c.updated_at else None,
    }


async def _ensure_member(db: AsyncSession, tenant_id: str, user_id: UUID) -> User:
    membership = await db.scalar(
        select(Membership).where(
            Membership.tenant_id == tenant_id, Membership.user_id == user_id
        )
    )
    user = await db.get(User, user_id)
    if membership is None or user is None:
        raise HTTPException(status_code=400, detail="Owner must be a member of this tenant")
    return user


async def get_tenant_company(
    db: AsyncSession, tenant_id: str, company_id: UUID
) -> Company:
    row = await db.get(Company, company_id)
    if row is None or row.tenant_id != tenant_id:
        raise HTTPException(status_code=404, detail="Company not found")
    return row


async def _detail(db: AsyncSession, tenant_id: str, c: Company) -> dict:
    data = _item(c)
    owner = None
    if c.owner_user_id:
        user = await db.get(User, c.owner_user_id)
        if user is not None:
            owner = {
                "user_id": str(user.id),
                "email": user.email,
                "full_name": user.full_name,
            }
    data["owner"] = owner

    contact_count = await db.scalar(
        select(func.count())
        .select_from(ContactCompany)
        .where(
            ContactCompany.tenant_id == tenant_id,
            ContactCompany.company_id == c.id,
        )
    )
    deal_count = await db.scalar(
        select(func.count())
        .select_from(Deal)
        .where(
            Deal.tenant_id == tenant_id,
            Deal.company_id == c.id,
            Deal.soft_deleted_at.is_(None),
        )
    )
    data["contact_count"] = int(contact_count or 0)
    data["deal_count"] = int(deal_count or 0)
    return data


@router.get("")
async def list_companies(
    ctx: AuthContext = Depends(get_auth_context),
    q: str | None = Query(default=None),
    lifecycle_status: str | None = Query(default=None),
    industry: str | None = Query(default=None),
    owner_user_id: UUID | None = Query(default=None),
    unassigned: bool = Query(default=False),
    recommended_only: bool = Query(default=False),
    target_only: bool = Query(default=False),
    deleted_only: bool = Query(default=False),
    sort: str | None = Query(default="name"),
    sort_dir: str = Query(default="asc"),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "companies.read")
    stmt = select(Company).where(Company.tenant_id == ctx.tenant_id)
    if deleted_only:
        stmt = stmt.where(Company.soft_deleted_at.is_not(None))
    else:
        stmt = stmt.where(Company.soft_deleted_at.is_(None))
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Company.name.ilike(like),
                Company.domain.ilike(like),
                Company.industry.ilike(like),
                Company.city.ilike(like),
                Company.phone.ilike(like),
            )
        )
    if lifecycle_status and lifecycle_status.strip():
        stmt = stmt.where(
            Company.lifecycle_status == lifecycle_status.strip().lower()
        )
    if industry and industry.strip():
        stmt = stmt.where(Company.industry.ilike(f"%{industry.strip()}%"))
    if recommended_only:
        stmt = stmt.where(Company.prospecting_recommended.is_(True))
    if target_only:
        stmt = stmt.where(Company.target_account.is_(True))
    if unassigned:
        stmt = stmt.where(Company.owner_user_id.is_(None))
    elif owner_user_id is not None:
        stmt = stmt.where(Company.owner_user_id == owner_user_id)

    sort_key = (sort or "name").strip().lower()
    if sort_key not in COMPANY_SORT_KEYS:
        sort_key = "name"
    ascending = (sort_dir or "asc").strip().lower() != "desc"
    if sort_key == "domain":
        col = Company.domain
    elif sort_key == "created":
        col = Company.created_at
    elif sort_key == "updated":
        col = Company.updated_at
    else:
        col = Company.name
    order = col.asc().nulls_last() if ascending else col.desc().nulls_last()

    total = await db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = (await db.scalars(stmt.order_by(order).offset(offset).limit(limit))).all()
    return {"items": [_item(c) for c in rows], "total": int(total or 0)}


@router.post("")
async def create_company(
    payload: CompanyCreate,
    background_tasks: BackgroundTasks,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    await require_permission(ctx, db, "companies.write")
    domain = (payload.domain or "").strip() or None
    name = (payload.name or "").strip() if payload.name else ""
    if not name and domain:
        # HubSpot allows domain-only create; derive a display name from the domain.
        name = domain.split(".")[0].replace("-", " ").title() or domain
    if not name:
        raise HTTPException(
            status_code=400,
            detail="Provide a company domain name, an account name, or both",
        )
    owner = payload.owner_user_id
    if owner is None and getattr(ctx, "user_id", None):
        owner = ctx.user_id
    if owner is not None:
        await _ensure_member(db, ctx.tenant_id, owner)

    row = Company(
        tenant_id=ctx.tenant_id,
        name=name[:255],
        domain=domain,
        phone=(payload.phone or "").strip() or None,
        owner_user_id=owner,
        industry=(payload.industry.strip() if payload.industry else None),
        company_type=(
            payload.company_type.strip() if payload.company_type else None
        ),
        city=(payload.city.strip() if payload.city else None),
        state=(payload.state.strip() if payload.state else None),
        postal_code=(
            payload.postal_code.strip() if payload.postal_code else None
        ),
        country=(payload.country.strip() if payload.country else None),
        number_of_employees=(
            payload.number_of_employees.strip()
            if payload.number_of_employees
            else None
        ),
        lifecycle_status=(payload.lifecycle_status or "lead").strip().lower(),
        prospecting_recommended=bool(payload.prospecting_recommended),
        target_account=bool(payload.target_account),
        icp_tier=(payload.icp_tier.strip() if payload.icp_tier else None),
        metadata_json=payload.metadata,
    )
    db.add(row)
    await db.flush()
    await publish_crm_event(
        db,
        tenant_id=ctx.tenant_id,
        event_type="company.created",
        aggregate_type="company",
        aggregate_id=row.id,
        payload={
            "company_id": str(row.id),
            "name": row.name,
            "domain": row.domain,
            "owner_user_id": str(row.owner_user_id) if row.owner_user_id else None,
            "lifecycle_status": row.lifecycle_status,
        },
    )
    await db.commit()
    await db.refresh(row)
    background_tasks.add_task(drain_tenant_jobs, ctx.tenant_id, settings.database_url)
    return _item(row)


@router.post("/bulk")
async def bulk_companies(
    payload: CompanyBulkBody,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "companies.write")
    rows = (
        await db.scalars(
            select(Company).where(
                Company.tenant_id == ctx.tenant_id,
                Company.id.in_(payload.ids),
            )
        )
    ).all()
    if len(rows) != len(set(payload.ids)):
        raise HTTPException(status_code=404, detail="One or more companies not found")

    now = datetime.now(timezone.utc)
    if payload.action == "delete":
        for row in rows:
            row.soft_deleted_at = now
            row.updated_at = now
    elif payload.action == "restore":
        for row in rows:
            row.soft_deleted_at = None
            row.updated_at = now
    elif payload.action == "change_lifecycle":
        if not payload.lifecycle_status or not payload.lifecycle_status.strip():
            raise HTTPException(status_code=400, detail="lifecycle_status required")
        status = payload.lifecycle_status.strip().lower()
        for row in rows:
            row.lifecycle_status = status
            row.updated_at = now
    elif payload.action == "assign":
        if payload.owner_user_id is not None:
            await _ensure_member(db, ctx.tenant_id, payload.owner_user_id)
        for row in rows:
            row.owner_user_id = payload.owner_user_id
            row.updated_at = now
    elif payload.action == "recommend":
        for row in rows:
            row.prospecting_recommended = True
            row.updated_at = now
    elif payload.action == "unrecommend":
        for row in rows:
            row.prospecting_recommended = False
            row.updated_at = now
    elif payload.action == "mark_target":
        for row in rows:
            row.target_account = True
            row.updated_at = now
    elif payload.action == "unmark_target":
        for row in rows:
            row.target_account = False
            row.updated_at = now

    await db.commit()
    return {"ok": True, "count": len(rows)}


@router.get("/export")
async def export_companies(
    ctx: AuthContext = Depends(get_auth_context),
    q: str | None = Query(default=None),
    lifecycle_status: str | None = Query(default=None),
    owner_user_id: UUID | None = Query(default=None),
    unassigned: bool = Query(default=False),
    recommended_only: bool = Query(default=False),
    deleted_only: bool = Query(default=False),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "companies.read")
    stmt = select(Company).where(Company.tenant_id == ctx.tenant_id)
    if deleted_only:
        stmt = stmt.where(Company.soft_deleted_at.is_not(None))
    else:
        stmt = stmt.where(Company.soft_deleted_at.is_(None))
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(Company.name.ilike(like), Company.domain.ilike(like))
        )
    if lifecycle_status and lifecycle_status.strip():
        stmt = stmt.where(
            Company.lifecycle_status == lifecycle_status.strip().lower()
        )
    if recommended_only:
        stmt = stmt.where(Company.prospecting_recommended.is_(True))
    if unassigned:
        stmt = stmt.where(Company.owner_user_id.is_(None))
    elif owner_user_id is not None:
        stmt = stmt.where(Company.owner_user_id == owner_user_id)

    rows = (
        await db.scalars(stmt.order_by(Company.name.asc()).limit(2000))
    ).all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "name",
            "domain",
            "phone",
            "industry",
            "company_type",
            "city",
            "state",
            "postal_code",
            "country",
            "number_of_employees",
            "lifecycle_status",
            "owner_user_id",
        ]
    )
    for row in rows:
        writer.writerow(
            [
                row.name,
                row.domain or "",
                row.phone or "",
                row.industry or "",
                row.company_type or "",
                row.city or "",
                row.state or "",
                row.postal_code or "",
                row.country or "",
                row.number_of_employees or "",
                row.lifecycle_status or "",
                str(row.owner_user_id) if row.owner_user_id else "",
            ]
        )
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={
            "Content-Disposition": 'attachment; filename="companies-export.csv"'
        },
    )


@router.post("/import")
async def import_companies(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    file: UploadFile = File(...),
):
    await require_permission(ctx, db, "companies.write")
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

    batch_id = uuid.uuid4().hex[:16]
    created = 0
    errors: list[dict] = []
    owner_default = getattr(ctx, "user_id", None)

    for i, row in enumerate(reader, start=2):
        name = _cell(
            row, "name", "Company name", "Company Name", "company name", "Name"
        )
        if not name:
            errors.append({"row": i, "error": "name required"})
            continue
        domain = _cell(row, "domain", "Company domain name", "Website", "Domain") or None
        phone = _cell(row, "phone", "Phone Number", "Phone number", "Phone") or None
        industry = _cell(row, "industry", "Industry") or None
        company_type = _cell(row, "company_type", "Type", "Company type") or None
        city = _cell(row, "city", "City") or None
        state = _cell(row, "state", "State/Region", "State", "Region") or None
        postal = _cell(row, "postal_code", "Postal code", "Zip", "Zip code") or None
        country = _cell(
            row, "country", "Country/Region", "Country", "Country Region"
        ) or None
        employees = _cell(
            row,
            "number_of_employees",
            "Number of employees",
            "Employees",
            "Company size",
        ) or None
        lifecycle = (
            _cell(
                row,
                "lifecycle_status",
                "Lifecycle Stage",
                "Lifecycle stage",
                "Company lifecycle stage",
            )
            or "lead"
        ).strip().lower().replace(" ", "_")

        db.add(
            Company(
                tenant_id=ctx.tenant_id,
                name=name[:255],
                domain=domain[:255] if domain else None,
                phone=phone[:32] if phone else None,
                industry=industry[:120] if industry else None,
                company_type=company_type[:64] if company_type else None,
                city=city[:120] if city else None,
                state=state[:120] if state else None,
                postal_code=postal[:32] if postal else None,
                country=country[:120] if country else None,
                number_of_employees=employees[:64] if employees else None,
                lifecycle_status=lifecycle[:32],
                owner_user_id=owner_default,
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


@router.get("/{company_id}")
async def get_company(
    company_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "companies.read")
    row = await get_tenant_company(db, ctx.tenant_id, company_id)
    return await _detail(db, ctx.tenant_id, row)


@router.get("/{company_id}/contacts")
async def list_company_contacts(
    company_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "companies.read")
    await get_tenant_company(db, ctx.tenant_id, company_id)
    rows = (
        await db.execute(
            select(Contact, ContactCompany)
            .join(ContactCompany, ContactCompany.contact_id == Contact.id)
            .where(
                ContactCompany.tenant_id == ctx.tenant_id,
                ContactCompany.company_id == company_id,
                Contact.soft_deleted_at.is_(None),
            )
            .order_by(ContactCompany.is_primary.desc(), Contact.full_name.asc().nulls_last())
            .limit(limit)
        )
    ).all()
    return {
        "items": [
            {
                "id": str(contact.id),
                "full_name": contact.full_name,
                "email": contact.email,
                "phone_e164": contact.phone_e164,
                "is_primary": link.is_primary,
                "label": link.label,
            }
            for contact, link in rows
        ]
    }


@router.get("/{company_id}/deals")
async def list_company_deals(
    company_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "companies.read")
    await get_tenant_company(db, ctx.tenant_id, company_id)
    rows = (
        await db.scalars(
            select(Deal)
            .where(
                Deal.tenant_id == ctx.tenant_id,
                Deal.company_id == company_id,
                Deal.soft_deleted_at.is_(None),
            )
            .order_by(Deal.updated_at.desc())
            .limit(limit)
        )
    ).all()
    return {
        "items": [
            {
                "id": str(d.id),
                "name": d.name,
                "amount": float(d.amount) if d.amount is not None else None,
                "currency": d.currency,
                "status": d.status,
                "stage_id": str(d.stage_id),
            }
            for d in rows
        ]
    }


@router.patch("/{company_id}")
async def update_company(
    company_id: UUID,
    payload: CompanyUpdate,
    background_tasks: BackgroundTasks,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    await require_permission(ctx, db, "companies.write")
    row = await get_tenant_company(db, ctx.tenant_id, company_id)
    data = payload.model_dump(exclude_unset=True)
    clear_owner = data.pop("clear_owner", False)
    if "metadata" in data:
        row.metadata_json = data.pop("metadata")
    if "name" in data and data["name"]:
        data["name"] = str(data["name"]).strip()
    if "lifecycle_status" in data and data["lifecycle_status"]:
        data["lifecycle_status"] = str(data["lifecycle_status"]).strip().lower()
    if data.get("owner_user_id") is not None:
        await _ensure_member(db, ctx.tenant_id, data["owner_user_id"])
    elif "owner_user_id" in data:
        data.pop("owner_user_id")
    if clear_owner:
        data["owner_user_id"] = None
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
            event_type="company.updated",
            aggregate_type="company",
            aggregate_id=row.id,
            payload={
                "company_id": str(row.id),
                "name": row.name,
                "owner_user_id": str(row.owner_user_id) if row.owner_user_id else None,
                "changed_fields": changed_fields,
            },
        )
    if "owner_user_id" in changed_fields:
        await publish_crm_event(
            db,
            tenant_id=ctx.tenant_id,
            event_type="company.owner_changed",
            aggregate_type="company",
            aggregate_id=row.id,
            payload={
                "company_id": str(row.id),
                "owner_user_id": str(row.owner_user_id) if row.owner_user_id else None,
                "previous_owner_user_id": str(prev_owner) if prev_owner else None,
                "changed_fields": ["owner_user_id"],
            },
        )
    await db.commit()
    await db.refresh(row)
    if changed_fields:
        background_tasks.add_task(drain_tenant_jobs, ctx.tenant_id, settings.database_url)
    return await _detail(db, ctx.tenant_id, row)


@router.post("/{company_id}/restore")
async def restore_company(
    company_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "companies.write")
    row = await get_tenant_company(db, ctx.tenant_id, company_id)
    row.soft_deleted_at = None
    row.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(row)
    return _item(row)


@router.delete("/{company_id}")
async def delete_company(
    company_id: UUID,
    hard: bool = Query(default=False),
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "companies.write")
    row = await get_tenant_company(db, ctx.tenant_id, company_id)
    if hard:
        await db.delete(row)
    else:
        row.soft_deleted_at = datetime.now(timezone.utc)
        row.updated_at = datetime.now(timezone.utc)
    await db.commit()
    return {"ok": True}
