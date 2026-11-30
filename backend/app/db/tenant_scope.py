"""Fail-closed tenant scoping helpers for shared DB queries.

M1 note: These helpers prevent accidental cross-tenant reads when a caller
already supplies tenant_id. They are NOT a substitute for M2 authentication
and authorization (API keys, RBAC, request identity). Unauthenticated callers
can still pass any tenant_id until M2 lands.
"""

from __future__ import annotations

from typing import Any, TypeVar

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import Select

T = TypeVar("T")


class TenantRequiredError(ValueError):
    """Raised when tenant_id is missing or blank (fail closed)."""


def require_tenant_id(tenant_id: str | None) -> str:
    """Reject None / empty / whitespace; return a normalized non-empty tenant id."""
    if tenant_id is None:
        raise TenantRequiredError("tenant_id is required")
    normalized = str(tenant_id).strip()
    if not normalized:
        raise TenantRequiredError("tenant_id is required")
    return normalized


def apply_tenant_filter(stmt: Select[Any], model: type[Any], tenant_id: str | None) -> Select[Any]:
    """Attach an explicit tenant_id predicate. Missing tenant_id raises."""
    tid = require_tenant_id(tenant_id)
    column = getattr(model, "tenant_id", None)
    if column is None:
        raise TypeError(f"{model!r} has no tenant_id column")
    return stmt.where(column == tid)


async def get_for_tenant(
    session: AsyncSession,
    model: type[T],
    entity_id: Any,
    tenant_id: str | None,
) -> T | None:
    """Load a row by primary key only if it belongs to tenant_id.

    Wrong-tenant or missing rows both return None (no cross-tenant leak).
    """
    tid = require_tenant_id(tenant_id)
    pk = getattr(model, "id")
    stmt = apply_tenant_filter(select(model).where(pk == entity_id), model, tid)
    return await session.scalar(stmt)
