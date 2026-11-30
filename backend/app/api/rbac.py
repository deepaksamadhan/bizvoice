"""Tenant role / permission master APIs (M3.4)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import AuthContext, get_auth_context_for_path_tenant
from app.auth.permissions_catalog import PERMISSION_CATALOG
from app.auth.rbac import (
    replace_role_permissions,
    replace_user_roles,
    require_user_permission,
)
from app.db.models import Membership, Role, RolePermission, User, UserRole
from app.deps import get_db
from app.organizations.service import add_member_by_email
from app.security.audit import audit_event

router = APIRouter(prefix="/v1/tenants", tags=["rbac"])


class RoleCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=64)


class RolePermissionsPut(BaseModel):
    permission_codes: list[str] = Field(default_factory=list)


class MemberAdd(BaseModel):
    email: str = Field(..., min_length=3, max_length=320)
    role: str = Field(default="member", max_length=32)
    password: str | None = Field(default=None, max_length=256)


class MemberRolesPut(BaseModel):
    role_ids: list[UUID] = Field(..., min_length=1)


def _role_item(role: Role, codes: list[str] | None = None) -> dict:
    body = {
        "id": str(role.id),
        "tenant_id": role.tenant_id,
        "name": role.name,
        "is_system": role.is_system,
        "created_at": role.created_at.isoformat() if role.created_at else None,
    }
    if codes is not None:
        body["permission_codes"] = codes
    return body


@router.get("/{tenant_id}/permissions")
async def list_permission_catalog(
    tenant_id: str,
    ctx: AuthContext = Depends(get_auth_context_for_path_tenant),
    db: AsyncSession = Depends(get_db),
):
    await require_user_permission(ctx, db, "roles.read")
    return {
        "items": [
            {"code": code, "description": desc} for code, desc in PERMISSION_CATALOG
        ]
    }


@router.get("/{tenant_id}/roles")
async def list_tenant_roles(
    tenant_id: str,
    ctx: AuthContext = Depends(get_auth_context_for_path_tenant),
    db: AsyncSession = Depends(get_db),
):
    await require_user_permission(ctx, db, "roles.read")
    roles = (
        await db.scalars(
            select(Role)
            .where(Role.tenant_id == ctx.tenant_id)
            .order_by(Role.is_system.desc(), Role.name.asc())
        )
    ).all()
    items = []
    for role in roles:
        codes = list(
            await db.scalars(
                select(RolePermission.permission_code).where(
                    RolePermission.role_id == role.id
                )
            )
        )
        items.append(_role_item(role, sorted(codes)))
    return {"items": items}


@router.post("/{tenant_id}/roles")
async def create_tenant_role(
    tenant_id: str,
    payload: RoleCreate,
    ctx: AuthContext = Depends(get_auth_context_for_path_tenant),
    db: AsyncSession = Depends(get_db),
):
    await require_user_permission(ctx, db, "roles.write")
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="name is required")
    if name in {"owner", "admin", "member"}:
        raise HTTPException(
            status_code=409, detail="Cannot create role with a system role name"
        )
    existing = await db.scalar(
        select(Role).where(Role.tenant_id == ctx.tenant_id, Role.name == name)
    )
    if existing:
        raise HTTPException(status_code=409, detail="Role name already exists")

    role = Role(tenant_id=ctx.tenant_id, name=name, is_system=False)
    db.add(role)
    await db.commit()
    await db.refresh(role)
    return {"ok": True, **_role_item(role, [])}


@router.put("/{tenant_id}/roles/{role_id}/permissions")
async def set_role_permissions(
    tenant_id: str,
    role_id: UUID,
    payload: RolePermissionsPut,
    ctx: AuthContext = Depends(get_auth_context_for_path_tenant),
    db: AsyncSession = Depends(get_db),
):
    await require_user_permission(ctx, db, "roles.write")
    role = await db.get(Role, role_id)
    if role is None or role.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Role not found")

    await replace_role_permissions(
        db, role=role, codes=payload.permission_codes
    )
    await db.commit()
    codes = list(
        await db.scalars(
            select(RolePermission.permission_code).where(
                RolePermission.role_id == role.id
            )
        )
    )
    return {"ok": True, **_role_item(role, sorted(codes))}


@router.get("/{tenant_id}/members")
async def list_tenant_members(
    tenant_id: str,
    ctx: AuthContext = Depends(get_auth_context_for_path_tenant),
    db: AsyncSession = Depends(get_db),
):
    await require_user_permission(ctx, db, "members.read")
    memberships = (
        await db.execute(
            select(Membership, User)
            .join(User, User.id == Membership.user_id)
            .where(Membership.tenant_id == ctx.tenant_id)
            .order_by(User.email.asc())
        )
    ).all()

    items = []
    for membership, user in memberships:
        role_rows = (
            await db.execute(
                select(UserRole, Role)
                .join(Role, Role.id == UserRole.role_id)
                .where(
                    UserRole.user_id == user.id,
                    UserRole.tenant_id == ctx.tenant_id,
                )
            )
        ).all()
        items.append(
            {
                "user_id": str(user.id),
                "email": user.email,
                "full_name": user.full_name,
                "status": user.status,
                "membership_role": membership.role,
                "roles": [
                    {"id": str(r.id), "name": r.name, "is_system": r.is_system}
                    for _, r in role_rows
                ],
            }
        )
    return {"items": items}


@router.post("/{tenant_id}/members")
async def add_tenant_member(
    tenant_id: str,
    payload: MemberAdd,
    ctx: AuthContext = Depends(get_auth_context_for_path_tenant),
    db: AsyncSession = Depends(get_db),
):
    """Add member by email (creates the user if missing). M18 — no invite table."""
    await require_user_permission(ctx, db, "members.write")
    body = await add_member_by_email(
        db,
        tenant_id=ctx.tenant_id,
        email=payload.email,
        role=payload.role,
        password=payload.password,
        actor_role=ctx.role,
    )
    await db.commit()
    audit_event(
        "member.add",
        tenant_id=ctx.tenant_id,
        actor=str(ctx.user_id) if ctx.user_id else ctx.principal,
        detail={"user_id": body["user_id"], "role": body["role"]},
    )
    return body


@router.put("/{tenant_id}/members/{user_id}/roles")
async def set_member_roles(
    tenant_id: str,
    user_id: UUID,
    payload: MemberRolesPut,
    ctx: AuthContext = Depends(get_auth_context_for_path_tenant),
    db: AsyncSession = Depends(get_db),
):
    await require_user_permission(ctx, db, "members.write")
    membership = await db.scalar(
        select(Membership).where(
            Membership.user_id == user_id,
            Membership.tenant_id == ctx.tenant_id,
        )
    )
    if membership is None:
        raise HTTPException(status_code=404, detail="Member not found")

    await replace_user_roles(
        db,
        user_id=user_id,
        tenant_id=ctx.tenant_id,
        role_ids=payload.role_ids,
    )
    await db.commit()
    return {"ok": True, "user_id": str(user_id), "role_ids": [str(i) for i in payload.role_ids]}
