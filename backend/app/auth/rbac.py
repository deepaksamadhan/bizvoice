"""Tenant RBAC resolution + system-role seeding (M3.4)."""

from __future__ import annotations

import uuid

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import AuthContext
from app.auth.permissions_catalog import (
    ALL_PERMISSION_CODES,
    SYSTEM_ROLE_PERMISSIONS,
)
from app.db.models import Role, RolePermission, UserRole

# Machine credentials: send/read WhatsApp + read tenant — not role/key admin.
API_KEY_PERMISSIONS: frozenset[str] = frozenset(
    {"tenants.read", "whatsapp.read", "whatsapp.send"}
)


async def ensure_system_roles_for_tenant(
    db: AsyncSession, tenant_id: str
) -> dict[str, Role]:
    """Idempotent: create owner/admin/member system roles + permissions."""
    existing = (
        await db.scalars(select(Role).where(Role.tenant_id == tenant_id))
    ).all()
    by_name = {r.name: r for r in existing}

    for role_name, codes in SYSTEM_ROLE_PERMISSIONS.items():
        role = by_name.get(role_name)
        if role is None:
            role = Role(tenant_id=tenant_id, name=role_name, is_system=True)
            db.add(role)
            await db.flush()
            by_name[role_name] = role
        # Ensure permission links (idempotent)
        have = set(
            await db.scalars(
                select(RolePermission.permission_code).where(
                    RolePermission.role_id == role.id
                )
            )
        )
        for code in codes:
            if code not in have:
                db.add(RolePermission(role_id=role.id, permission_code=code))
        await db.flush()

    return by_name


async def assign_user_system_role(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    tenant_id: str,
    role_name: str,
) -> None:
    """Ensure user has the named system role for the tenant (idempotent)."""
    roles = await ensure_system_roles_for_tenant(db, tenant_id)
    role = roles.get(role_name)
    if role is None:
        raise ValueError(f"Unknown system role {role_name!r}")
    existing = await db.scalar(
        select(UserRole).where(
            UserRole.user_id == user_id,
            UserRole.tenant_id == tenant_id,
            UserRole.role_id == role.id,
        )
    )
    if existing is None:
        db.add(
            UserRole(user_id=user_id, tenant_id=tenant_id, role_id=role.id)
        )
        await db.flush()


async def resolve_permission_codes(
    ctx: AuthContext, db: AsyncSession
) -> frozenset[str]:
    if ctx.principal == "api_key":
        return API_KEY_PERMISSIONS

    if ctx.user_id is None:
        return frozenset()

    rows = (
        await db.scalars(
            select(RolePermission.permission_code)
            .join(UserRole, UserRole.role_id == RolePermission.role_id)
            .where(
                UserRole.user_id == ctx.user_id,
                UserRole.tenant_id == ctx.tenant_id,
            )
        )
    ).all()
    codes = set(rows)

    # Transition fallback: membership role string → catalog
    if not codes and ctx.role in SYSTEM_ROLE_PERMISSIONS:
        codes |= set(SYSTEM_ROLE_PERMISSIONS[ctx.role])

    return frozenset(codes)


async def require_permission(
    ctx: AuthContext, db: AsyncSession, code: str
) -> None:
    if code not in ALL_PERMISSION_CODES:
        raise HTTPException(status_code=500, detail=f"Unknown permission {code}")
    perms = await resolve_permission_codes(ctx, db)
    if code not in perms:
        raise HTTPException(status_code=403, detail="Insufficient permissions")


async def require_user_permission(
    ctx: AuthContext, db: AsyncSession, code: str
) -> None:
    """Permission check that also rejects API-key principals."""
    if ctx.principal != "user":
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    await require_permission(ctx, db, code)


async def replace_role_permissions(
    db: AsyncSession, *, role: Role, codes: list[str]
) -> None:
    if role.is_system:
        raise HTTPException(
            status_code=403, detail="Cannot modify system role permissions"
        )
    unknown = set(codes) - ALL_PERMISSION_CODES
    if unknown:
        raise HTTPException(
            status_code=422,
            detail=f"Unknown permission codes: {sorted(unknown)}",
        )
    await db.execute(delete(RolePermission).where(RolePermission.role_id == role.id))
    for code in sorted(set(codes)):
        db.add(RolePermission(role_id=role.id, permission_code=code))
    await db.flush()


async def replace_user_roles(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    tenant_id: str,
    role_ids: list[uuid.UUID],
) -> None:
    if not role_ids:
        raise HTTPException(status_code=422, detail="At least one role_id required")

    roles = (
        await db.scalars(
            select(Role).where(
                Role.tenant_id == tenant_id,
                Role.id.in_(role_ids),
            )
        )
    ).all()
    if len(roles) != len(set(role_ids)):
        raise HTTPException(
            status_code=404, detail="One or more roles not found for tenant"
        )

    await db.execute(
        delete(UserRole).where(
            UserRole.user_id == user_id,
            UserRole.tenant_id == tenant_id,
        )
    )
    for role in roles:
        db.add(
            UserRole(user_id=user_id, tenant_id=tenant_id, role_id=role.id)
        )
    await db.flush()
