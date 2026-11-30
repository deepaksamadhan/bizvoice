"""Organization + team administration helpers (M18)."""

from __future__ import annotations

import secrets

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.passwords import hash_password, normalize_email
from app.auth.rbac import assign_user_system_role
from app.db.models import Membership, Organization, Tenant, User
from app.db.models.membership import MEMBERSHIP_ROLES

MIN_PASSWORD_LEN = 8


async def tenant_organization_id(session: AsyncSession, tenant_id: str) -> str | None:
    """Read deferred ``tenants.organization_id`` without lazy-loading."""
    return await session.scalar(
        select(Tenant.organization_id).where(Tenant.id == tenant_id)
    )


async def get_tenant_org(
    session: AsyncSession, *, tenant_id: str, org_id: str
) -> Organization:
    """Org visible only if it is the caller tenant's organization (else 404)."""
    own = await tenant_organization_id(session, tenant_id)
    if own is None or own != org_id:
        raise HTTPException(status_code=404, detail="Organization not found")
    org = await session.get(Organization, org_id)
    if org is None:
        raise HTTPException(status_code=404, detail="Organization not found")
    return org


async def add_member_by_email(
    session: AsyncSession,
    *,
    tenant_id: str,
    email: str,
    role: str,
    password: str | None = None,
    actor_role: str | None = None,
) -> dict:
    """Add (or create) a user and attach membership + system role."""
    role_n = (role or "").strip().lower()
    if role_n not in MEMBERSHIP_ROLES:
        raise HTTPException(
            status_code=400, detail=f"role must be one of {sorted(MEMBERSHIP_ROLES)}"
        )
    if role_n == "owner" and actor_role != "owner":
        raise HTTPException(status_code=403, detail="Only an owner can grant owner")
    email_n = normalize_email(email)
    if "@" not in email_n or len(email_n) > 320:
        raise HTTPException(status_code=400, detail="Invalid email")

    user = await session.scalar(select(User).where(User.email == email_n))
    created_user = False
    temporary_password: str | None = None
    if user is None:
        pw = (password or "").strip()
        if pw and len(pw) < MIN_PASSWORD_LEN:
            raise HTTPException(
                status_code=400,
                detail=f"password must be at least {MIN_PASSWORD_LEN} characters",
            )
        if not pw:
            pw = secrets.token_urlsafe(12)
            temporary_password = pw
        user = User(
            email=email_n,
            password_hash=hash_password(pw),
            status="active",
        )
        session.add(user)
        await session.flush()
        created_user = True
    else:
        existing = await session.scalar(
            select(Membership).where(
                Membership.user_id == user.id,
                Membership.tenant_id == tenant_id,
            )
        )
        if existing is not None:
            raise HTTPException(status_code=409, detail="User is already a member")

    session.add(Membership(user_id=user.id, tenant_id=tenant_id, role=role_n))
    await session.flush()
    await assign_user_system_role(
        session, user_id=user.id, tenant_id=tenant_id, role_name=role_n
    )
    body: dict = {
        "ok": True,
        "user_id": str(user.id),
        "email": user.email,
        "role": role_n,
        "created_user": created_user,
    }
    if temporary_password:
        body["temporary_password"] = temporary_password
    return body

