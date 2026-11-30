"""Tool Registry runtime: authorize, validate, execute, audit."""

from __future__ import annotations

import json
import logging
import time
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.db import session as db_session
from app.db.models.tool import Tool, ToolInvocation
from app.tools.catalog import (
    HANDLER_REGISTRY,
    REALTIME_TOOLS,
    REGISTERED_TOOL_NAMES,
    required_params,
    schema_for_names,
)

logger = logging.getLogger(__name__)


def _summarize(value: Any, *, limit: int = 500) -> str:
    try:
        text = json.dumps(value, default=str)
    except Exception:
        text = str(value)
    return text[:limit]


async def list_active_tool_schemas(
    session: AsyncSession | None = None,
) -> list[dict[str, Any]]:
    """Prefer DB-active tools; fall back to code catalog."""
    if session is None:
        async with db_session.AsyncSessionLocal() as db:
            return await list_active_tool_schemas(db)
    rows = (
        await session.scalars(select(Tool).where(Tool.is_active.is_(True)))
    ).all()
    if not rows:
        return list(REALTIME_TOOLS)
    by_name = {r.name: r.schema_json for r in rows if r.name in HANDLER_REGISTRY}
    # Preserve catalog order
    out: list[dict[str, Any]] = []
    for name in REGISTERED_TOOL_NAMES:
        if name in by_name:
            out.append(by_name[name])
    return out or list(REALTIME_TOOLS)


async def filter_active_tool_schemas(
    enabled_names: list[str] | set[str] | None,
    session: AsyncSession | None = None,
) -> list[dict[str, Any]]:
    active = await list_active_tool_schemas(session)
    if enabled_names is None:
        return active
    allow = {n for n in enabled_names if n}
    if not allow:
        return []
    return [t for t in active if t.get("name") in allow]


async def get_tool_row(session: AsyncSession, name: str) -> Tool | None:
    return await session.scalar(select(Tool).where(Tool.name == name))


async def execute_registered_tool(
    *,
    settings: Settings,
    tenant_id: str,
    tool_name: str,
    arguments: dict[str, Any],
    enabled_tools: set[str] | None = None,
    agent_id: UUID | None = None,
    conversation_id: UUID | None = None,
    voice_call_id: UUID | None = None,
    call_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Execute a code-registered tool after registry + binding checks.

    Models never get arbitrary HTTP — only handler_key entries in HANDLER_REGISTRY.
    """
    started = time.perf_counter()
    call_context = call_context or {}
    name = (tool_name or "").strip()

    if enabled_tools is not None and name not in enabled_tools:
        result = {"ok": False, "error": f"Tool not enabled for this agent: {name}"}
        await _log_invocation(
            tenant_id=tenant_id,
            tool_name=name or "unknown",
            handler_key="",
            status="denied",
            arguments=arguments,
            result=result,
            error=result["error"],
            duration_ms=int((time.perf_counter() - started) * 1000),
            agent_id=agent_id,
            conversation_id=conversation_id,
            voice_call_id=voice_call_id,
        )
        return result

    async with db_session.AsyncSessionLocal() as session:
        row = await get_tool_row(session, name) if name else None
        if row is not None and not row.is_active:
            result = {"ok": False, "error": f"Tool is disabled: {name}"}
            await _write_log(
                session,
                tenant_id=tenant_id,
                tool_name=name or "unknown",
                handler_key=row.handler_key,
                status="denied",
                arguments=arguments,
                result=result,
                error=result["error"],
                duration_ms=int((time.perf_counter() - started) * 1000),
                agent_id=agent_id,
                conversation_id=conversation_id,
                voice_call_id=voice_call_id,
            )
            await session.commit()
            return result
        if row is None:
            # Allow code-catalog fallback if DB row missing (pre-migrate edge)
            if name not in HANDLER_REGISTRY:
                result = {"ok": False, "error": f"Unknown or unavailable tool: {name}"}
                await _write_log(
                    session,
                    tenant_id=tenant_id,
                    tool_name=name or "unknown",
                    handler_key="",
                    status="denied",
                    arguments=arguments,
                    result=result,
                    error=result["error"],
                    duration_ms=int((time.perf_counter() - started) * 1000),
                    agent_id=agent_id,
                    conversation_id=conversation_id,
                    voice_call_id=voice_call_id,
                )
                await session.commit()
                return result
            handler_key = name
        else:
            handler_key = row.handler_key

        handler = HANDLER_REGISTRY.get(handler_key)
        if handler is None:
            result = {
                "ok": False,
                "error": f"No code handler registered for tool: {name}",
            }
            await _write_log(
                session,
                tenant_id=tenant_id,
                tool_name=name,
                handler_key=handler_key,
                status="failed",
                arguments=arguments,
                result=result,
                error=result["error"],
                duration_ms=int((time.perf_counter() - started) * 1000),
                agent_id=agent_id,
                conversation_id=conversation_id,
                voice_call_id=voice_call_id,
            )
            await session.commit()
            return result

        missing = [
            p for p in required_params(name) if not str(arguments.get(p) or "").strip()
        ]
        if missing:
            result = {
                "ok": False,
                "error": f"Missing required arguments: {', '.join(missing)}",
            }
            await _write_log(
                session,
                tenant_id=tenant_id,
                tool_name=name,
                handler_key=handler_key,
                status="failed",
                arguments=arguments,
                result=result,
                error=result["error"],
                duration_ms=int((time.perf_counter() - started) * 1000),
                agent_id=agent_id,
                conversation_id=conversation_id,
                voice_call_id=voice_call_id,
            )
            await session.commit()
            return result

        try:
            if handler_key == "search_knowledge":
                result = await handler(
                    tenant_id=tenant_id,
                    query=str(arguments.get("query") or ""),
                    settings=settings,
                )
            elif handler_key == "lookup_caller":
                result = await handler(
                    tenant_id=tenant_id,
                    arguments=arguments,
                    call_row_id=call_context.get("call_row_id") or voice_call_id,
                    provider_call_id=str(
                        call_context.get("provider_call_id") or ""
                    ),
                    settings=settings,
                )
            elif handler_key == "create_lead":
                result = await handler(
                    tenant_id=tenant_id,
                    arguments=arguments,
                    call_row_id=call_context.get("call_row_id") or voice_call_id,
                    provider_call_id=str(
                        call_context.get("provider_call_id") or ""
                    ),
                    settings=settings,
                )
            elif handler_key == "update_lead":
                result = await handler(
                    tenant_id=tenant_id,
                    arguments=arguments,
                    call_row_id=call_context.get("call_row_id") or voice_call_id,
                    provider_call_id=str(
                        call_context.get("provider_call_id") or ""
                    ),
                    settings=settings,
                )
            elif handler_key == "transfer_to_human":
                result = await handler(
                    provider_call_id=str(call_context.get("provider_call_id") or ""),
                    call_row_id=call_context.get("call_row_id"),
                    tenant_id=tenant_id,
                    reason=str(
                        arguments.get("reason") or "caller requested human"
                    ),
                    settings=settings,
                )
            else:
                result = {"ok": False, "error": f"Unhandled handler_key: {handler_key}"}
            if result.get("ok") is False or result.get("error"):
                status = "failed"
                error = str(result.get("error") or "tool reported failure")
            else:
                status = "success"
                error = None
        except Exception as exc:
            logger.exception("Tool execution failed tool=%s tenant=%s", name, tenant_id)
            result = {"ok": False, "error": str(exc)[:500]}
            status = "failed"
            error = result["error"]

        await _write_log(
            session,
            tenant_id=tenant_id,
            tool_name=name,
            handler_key=handler_key,
            status=status,
            arguments=arguments,
            result=result,
            error=error,
            duration_ms=int((time.perf_counter() - started) * 1000),
            agent_id=agent_id,
            conversation_id=conversation_id,
            voice_call_id=voice_call_id,
        )
        await session.commit()
        return result


async def _log_invocation(**kwargs: Any) -> None:
    async with db_session.AsyncSessionLocal() as session:
        await _write_log(session, **kwargs)
        await session.commit()


async def _write_log(
    session: AsyncSession,
    *,
    tenant_id: str,
    tool_name: str,
    handler_key: str,
    status: str,
    arguments: dict[str, Any],
    result: dict[str, Any],
    error: str | None,
    duration_ms: int | None,
    agent_id: UUID | None = None,
    conversation_id: UUID | None = None,
    voice_call_id: UUID | None = None,
) -> None:
    session.add(
        ToolInvocation(
            tenant_id=tenant_id,
            tool_name=tool_name,
            handler_key=handler_key,
            status=status,
            agent_id=agent_id,
            conversation_id=conversation_id,
            voice_call_id=voice_call_id,
            arguments_summary=_summarize(arguments),
            result_summary=_summarize(result),
            error=error,
            duration_ms=duration_ms,
        )
    )
    await session.flush()


# Re-exports for callers migrating off studio.filter_realtime_tools
__all__ = [
    "execute_registered_tool",
    "filter_active_tool_schemas",
    "list_active_tool_schemas",
    "schema_for_names",
]
