"""Sales sequences CRUD, enrollments, and step advance stub."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.auth.deps import AuthContext, get_auth_context
from app.auth.rbac import require_permission
from app.db.models.contact import Contact
from app.db.models.crm_task import CrmTask
from app.db.models.sequence import (
    Sequence,
    SequenceEnrollment,
    SequenceEnrollmentEvent,
    SequenceStep,
)
from app.deps import get_db

router = APIRouter(prefix="/v1/sequences", tags=["sequences"])

TASK_STEP_TYPES = frozenset({"call", "manual_email", "general"})


class SequenceStepIn(BaseModel):
    position: int = 0
    step_type: str = Field(..., max_length=32)
    delay_business_days: int = Field(default=0, ge=0)
    title: str | None = Field(default=None, max_length=255)
    body: str | None = None
    template_json: dict | None = None
    pause_until_complete: bool = True


class SequenceCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    status: str = Field(default="draft", max_length=32)
    settings_json: dict | None = None
    unenroll_on_reply: bool = False
    unenroll_on_meeting: bool = False
    owner_user_id: UUID | None = None
    steps: list[SequenceStepIn] = Field(default_factory=list)


class SequenceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    status: str | None = Field(default=None, max_length=32)
    settings_json: dict | None = None
    unenroll_on_reply: bool | None = None
    unenroll_on_meeting: bool | None = None
    owner_user_id: UUID | None = None
    steps: list[SequenceStepIn] | None = None


class EnrollIn(BaseModel):
    contact_id: UUID


def _sequence_out(seq: Sequence, steps: list[SequenceStep]) -> dict:
    return {
        "id": str(seq.id),
        "name": seq.name,
        "status": seq.status,
        "settings_json": seq.settings_json,
        "unenroll_on_reply": seq.unenroll_on_reply,
        "unenroll_on_meeting": seq.unenroll_on_meeting,
        "owner_user_id": str(seq.owner_user_id) if seq.owner_user_id else None,
        "created_at": seq.created_at.isoformat() if seq.created_at else None,
        "updated_at": seq.updated_at.isoformat() if seq.updated_at else None,
        "steps": [
            {
                "id": str(s.id),
                "position": s.position,
                "step_type": s.step_type,
                "delay_business_days": s.delay_business_days,
                "title": s.title,
                "body": s.body,
                "template_json": s.template_json,
                "pause_until_complete": s.pause_until_complete,
            }
            for s in sorted(steps, key=lambda x: x.position)
        ],
    }


async def _load_sequence(
    db: AsyncSession, tenant_id: str, sequence_id: UUID
) -> tuple[Sequence, list[SequenceStep]]:
    seq = await db.scalar(
        select(Sequence).where(
            Sequence.id == sequence_id,
            Sequence.tenant_id == tenant_id,
        )
    )
    if not seq:
        raise HTTPException(status_code=404, detail="Sequence not found")
    steps = (
        await db.scalars(
            select(SequenceStep)
            .where(
                SequenceStep.sequence_id == seq.id,
                SequenceStep.tenant_id == tenant_id,
            )
            .order_by(SequenceStep.position.asc())
        )
    ).all()
    return seq, list(steps)


@router.get("")
async def list_sequences(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    status: str | None = Query(default=None),
):
    await require_permission(ctx, db, "contacts.read")
    q = select(Sequence).where(Sequence.tenant_id == ctx.tenant_id)
    if status:
        q = q.where(Sequence.status == status)
    q = q.order_by(Sequence.updated_at.desc())
    seqs = (await db.scalars(q)).all()
    out = []
    for seq in seqs:
        steps = (
            await db.scalars(
                select(SequenceStep).where(SequenceStep.sequence_id == seq.id)
            )
        ).all()
        out.append(_sequence_out(seq, list(steps)))
    return {"items": out}


@router.post("")
async def create_sequence(
    body: SequenceCreate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "contacts.write")
    seq = Sequence(
        tenant_id=ctx.tenant_id,
        name=body.name,
        status=body.status,
        settings_json=body.settings_json,
        unenroll_on_reply=body.unenroll_on_reply,
        unenroll_on_meeting=body.unenroll_on_meeting,
        owner_user_id=body.owner_user_id or ctx.user_id,
    )
    db.add(seq)
    await db.flush()
    steps: list[SequenceStep] = []
    for s in body.steps:
        step = SequenceStep(
            tenant_id=ctx.tenant_id,
            sequence_id=seq.id,
            position=s.position,
            step_type=s.step_type,
            delay_business_days=s.delay_business_days,
            title=s.title,
            body=s.body,
            template_json=s.template_json,
            pause_until_complete=s.pause_until_complete,
        )
        db.add(step)
        steps.append(step)
    await db.commit()
    await db.refresh(seq)
    return _sequence_out(seq, steps)


@router.get("/{sequence_id}")
async def get_sequence(
    sequence_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "contacts.read")
    seq, steps = await _load_sequence(db, ctx.tenant_id, sequence_id)
    return _sequence_out(seq, steps)


@router.patch("/{sequence_id}")
async def update_sequence(
    sequence_id: UUID,
    body: SequenceUpdate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "contacts.write")
    seq, _ = await _load_sequence(db, ctx.tenant_id, sequence_id)
    if body.name is not None:
        seq.name = body.name
    if body.status is not None:
        seq.status = body.status
    if body.settings_json is not None:
        seq.settings_json = body.settings_json
    if body.unenroll_on_reply is not None:
        seq.unenroll_on_reply = body.unenroll_on_reply
    if body.unenroll_on_meeting is not None:
        seq.unenroll_on_meeting = body.unenroll_on_meeting
    if body.owner_user_id is not None:
        seq.owner_user_id = body.owner_user_id
    steps: list[SequenceStep] = []
    if body.steps is not None:
        existing = (
            await db.scalars(
                select(SequenceStep).where(SequenceStep.sequence_id == seq.id)
            )
        ).all()
        for e in existing:
            await db.delete(e)
        await db.flush()
        for s in body.steps:
            step = SequenceStep(
                tenant_id=ctx.tenant_id,
                sequence_id=seq.id,
                position=s.position,
                step_type=s.step_type,
                delay_business_days=s.delay_business_days,
                title=s.title,
                body=s.body,
                template_json=s.template_json,
                pause_until_complete=s.pause_until_complete,
            )
            db.add(step)
            steps.append(step)
    else:
        steps = (
            await db.scalars(
                select(SequenceStep).where(SequenceStep.sequence_id == seq.id)
            )
        ).all()
        steps = list(steps)
    await db.commit()
    await db.refresh(seq)
    return _sequence_out(seq, steps)


@router.delete("/{sequence_id}")
async def delete_sequence(
    sequence_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "contacts.write")
    seq, _ = await _load_sequence(db, ctx.tenant_id, sequence_id)
    await db.delete(seq)
    await db.commit()
    return {"ok": True}


@router.get("/{sequence_id}/enrollments")
async def list_enrollments(
    sequence_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "contacts.read")
    await _load_sequence(db, ctx.tenant_id, sequence_id)
    rows = (
        await db.scalars(
            select(SequenceEnrollment).where(
                SequenceEnrollment.sequence_id == sequence_id,
                SequenceEnrollment.tenant_id == ctx.tenant_id,
            )
        )
    ).all()
    return {
        "items": [
            {
                "id": str(e.id),
                "contact_id": str(e.contact_id),
                "status": e.status,
                "current_step_position": e.current_step_position,
                "next_run_at": e.next_run_at.isoformat() if e.next_run_at else None,
                "unenroll_reason": e.unenroll_reason,
            }
            for e in rows
        ]
    }


@router.post("/{sequence_id}/enroll")
async def enroll_contact(
    sequence_id: UUID,
    body: EnrollIn,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "contacts.write")
    seq, steps = await _load_sequence(db, ctx.tenant_id, sequence_id)
    if seq.status != "active":
        raise HTTPException(status_code=400, detail="Sequence must be active to enroll")
    contact = await db.scalar(
        select(Contact).where(
            Contact.id == body.contact_id,
            Contact.tenant_id == ctx.tenant_id,
            Contact.soft_deleted_at.is_(None),
        )
    )
    if not contact:
        raise HTTPException(status_code=404, detail="Contact not found")
    existing = await db.scalar(
        select(SequenceEnrollment).where(
            SequenceEnrollment.sequence_id == sequence_id,
            SequenceEnrollment.contact_id == body.contact_id,
            SequenceEnrollment.status == "active",
        )
    )
    if existing:
        raise HTTPException(status_code=409, detail="Contact already enrolled")
    now = datetime.now(timezone.utc)
    first_delay = steps[0].delay_business_days if steps else 0
    enrollment = SequenceEnrollment(
        tenant_id=ctx.tenant_id,
        sequence_id=seq.id,
        contact_id=body.contact_id,
        enrolled_by_user_id=ctx.user_id,
        status="active",
        current_step_position=0,
        next_run_at=now + timedelta(days=first_delay),
    )
    db.add(enrollment)
    await db.flush()
    db.add(
        SequenceEnrollmentEvent(
            tenant_id=ctx.tenant_id,
            enrollment_id=enrollment.id,
            event_type="enrolled",
            payload_json={"sequence_id": str(seq.id)},
        )
    )
    await db.commit()
    await db.refresh(enrollment)
    return {
        "id": str(enrollment.id),
        "status": enrollment.status,
        "next_run_at": enrollment.next_run_at.isoformat() if enrollment.next_run_at else None,
    }


@router.post("/enrollments/{enrollment_id}/unenroll")
async def unenroll_contact(
    enrollment_id: UUID,
    reason: str | None = Query(default=None),
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "contacts.write")
    enrollment = await db.scalar(
        select(SequenceEnrollment).where(
            SequenceEnrollment.id == enrollment_id,
            SequenceEnrollment.tenant_id == ctx.tenant_id,
        )
    )
    if not enrollment:
        raise HTTPException(status_code=404, detail="Enrollment not found")
    enrollment.status = "unenrolled"
    enrollment.unenroll_reason = reason or "manual"
    enrollment.next_run_at = None
    db.add(
        SequenceEnrollmentEvent(
            tenant_id=ctx.tenant_id,
            enrollment_id=enrollment.id,
            event_type="unenrolled",
            payload_json={"reason": enrollment.unenroll_reason},
        )
    )
    await db.commit()
    return {"ok": True, "status": enrollment.status}


async def _advance_enrollment(
    db: AsyncSession,
    enrollment: SequenceEnrollment,
    *,
    actor_user_id: uuid.UUID | None,
) -> dict:
    """Advance one step: task for manual steps, event-only for automated_email."""
    if enrollment.status != "active":
        return {"advanced": False, "reason": "not_active"}

    steps = (
        await db.scalars(
            select(SequenceStep)
            .where(SequenceStep.sequence_id == enrollment.sequence_id)
            .order_by(SequenceStep.position.asc())
        )
    ).all()
    if not steps:
        enrollment.status = "completed"
        enrollment.next_run_at = None
        return {"advanced": True, "completed": True}

    pos = enrollment.current_step_position
    if pos >= len(steps):
        enrollment.status = "completed"
        enrollment.next_run_at = None
        return {"advanced": True, "completed": True}

    step = steps[pos]
    event_type = "step_executed"
    payload: dict = {
        "step_id": str(step.id),
        "step_type": step.step_type,
        "position": step.position,
    }

    if step.step_type == "automated_email":
        event_type = "automated_email_scheduled"
        payload["note"] = "best_effort_event_only"
    elif step.step_type in TASK_STEP_TYPES:
        task_type = "email" if step.step_type == "manual_email" else step.step_type
        if step.step_type == "general":
            task_type = "todo"
        task = CrmTask(
            tenant_id=enrollment.tenant_id,
            contact_id=enrollment.contact_id,
            title=step.title or f"Sequence step: {step.step_type}",
            body=step.body,
            task_type=task_type,
            status="not_started",
            priority="medium",
            assignee_user_id=actor_user_id,
            created_by_user_id=actor_user_id,
        )
        db.add(task)
        await db.flush()
        payload["crm_task_id"] = str(task.id)

    db.add(
        SequenceEnrollmentEvent(
            tenant_id=enrollment.tenant_id,
            enrollment_id=enrollment.id,
            event_type=event_type,
            payload_json=payload,
        )
    )

    next_pos = pos + 1
    enrollment.current_step_position = next_pos
    if next_pos >= len(steps):
        enrollment.status = "completed"
        enrollment.next_run_at = None
    else:
        delay = steps[next_pos].delay_business_days
        enrollment.next_run_at = datetime.now(timezone.utc) + timedelta(days=delay)

    return {
        "advanced": True,
        "step_position": pos,
        "next_step_position": enrollment.current_step_position,
        "status": enrollment.status,
    }


@router.post("/enrollments/{enrollment_id}/advance")
async def advance_enrollment(
    enrollment_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "contacts.write")
    enrollment = await db.scalar(
        select(SequenceEnrollment).where(
            SequenceEnrollment.id == enrollment_id,
            SequenceEnrollment.tenant_id == ctx.tenant_id,
        )
    )
    if not enrollment:
        raise HTTPException(status_code=404, detail="Enrollment not found")
    result = await _advance_enrollment(db, enrollment, actor_user_id=ctx.user_id)
    await db.commit()
    return result