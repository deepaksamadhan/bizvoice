"""First-class agent helpers: versions, channel links, tool bindings, publish."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.agent import Agent
from app.db.models.agent_channel_link import AgentChannelLink
from app.db.models.agent_tool_binding import AgentToolBinding
from app.db.models.agent_version import AgentVersion
from app.tools.catalog import REGISTERED_TOOL_NAMES, schema_for_names

logger = logging.getLogger(__name__)

KNOWN_TOOL_NAMES: tuple[str, ...] = REGISTERED_TOOL_NAMES
EXECUTION_MODES: frozenset[str] = frozenset({"ai", "flow", "hybrid"})


def normalize_execution_mode(value: str | None) -> str:
    mode = (value or "ai").strip().lower()
    if mode not in EXECUTION_MODES:
        return "ai"
    return mode


def effective_reply_mode(execution_mode: str | None) -> str:
    """Runtime reply mode: ai | flow | hybrid (minimal keyword flow supported)."""
    return normalize_execution_mode(execution_mode)


def default_tool_names(tools_json: list | dict | None = None) -> list[str]:
    names: list[str] = []
    if isinstance(tools_json, list):
        for item in tools_json:
            if isinstance(item, str) and item.strip():
                names.append(item.strip())
            elif isinstance(item, dict) and item.get("name"):
                names.append(str(item["name"]))
    if not names:
        names = list(KNOWN_TOOL_NAMES) or ["search_knowledge", "transfer_to_human"]
    # Preserve order, unique
    seen: set[str] = set()
    out: list[str] = []
    for n in names:
        if n not in seen:
            seen.add(n)
            out.append(n)
    return out


def filter_realtime_tools(enabled_names: list[str] | set[str] | None) -> list[dict]:
    """Filter OpenAI Realtime tool schemas by enabled names (code catalog)."""
    return schema_for_names(enabled_names)


async def next_version_number(db: AsyncSession, agent_id: UUID) -> int:
    current = await db.scalar(
        select(func.coalesce(func.max(AgentVersion.version_number), 0)).where(
            AgentVersion.agent_id == agent_id
        )
    )
    return int(current or 0) + 1


async def create_version_with_bindings(
    db: AsyncSession,
    *,
    agent: Agent,
    version_number: int,
    status: str,
    system_prompt: str | None,
    greeting: str | None,
    voice: str | None,
    change_note: str | None,
    tool_names: list[str] | None = None,
    published: bool = False,
    execution_mode: str | None = None,
    config_json: dict[str, Any] | None = None,
    locale: str | None = None,
) -> AgentVersion:
    version = AgentVersion(
        agent_id=agent.id,
        tenant_id=agent.tenant_id,
        version_number=version_number,
        status=status,
        execution_mode=normalize_execution_mode(
            execution_mode or getattr(agent, "execution_mode", None) or "ai"
        ),
        config_json=config_json,
        system_prompt=system_prompt,
        greeting=greeting,
        voice=voice,
        locale=locale if locale is not None else getattr(agent, "locale", None),
        change_note=change_note,
        published_at=datetime.now(timezone.utc) if published else None,
    )
    db.add(version)
    await db.flush()
    for name in tool_names or default_tool_names(agent.tools_json):
        db.add(
            AgentToolBinding(
                agent_version_id=version.id,
                tenant_id=agent.tenant_id,
                tool_name=name,
                enabled=True,
            )
        )
    await db.flush()
    return version


async def ensure_channel_link(
    db: AsyncSession,
    *,
    agent: Agent,
    channel: str,
    is_primary: bool = True,
) -> AgentChannelLink:
    channel = (channel or "voice").strip() or "voice"
    existing = await db.scalar(
        select(AgentChannelLink).where(
            AgentChannelLink.agent_id == agent.id,
            AgentChannelLink.channel == channel,
        )
    )
    if existing:
        existing.is_primary = is_primary
        return existing
    link = AgentChannelLink(
        agent_id=agent.id,
        tenant_id=agent.tenant_id,
        channel=channel,
        is_primary=is_primary,
    )
    db.add(link)
    await db.flush()
    return link


async def sync_agent_from_version(
    db: AsyncSession,
    *,
    agent: Agent,
    version: AgentVersion,
) -> None:
    bindings = (
        await db.scalars(
            select(AgentToolBinding).where(
                AgentToolBinding.agent_version_id == version.id,
                AgentToolBinding.enabled.is_(True),
            )
        )
    ).all()
    agent.system_prompt = version.system_prompt
    agent.greeting = version.greeting
    agent.voice = version.voice
    agent.locale = version.locale
    agent.execution_mode = normalize_execution_mode(version.execution_mode)
    agent.tools_json = [b.tool_name for b in bindings]
    agent.published_version_id = version.id


async def publish_version(
    db: AsyncSession,
    *,
    agent: Agent,
    version: AgentVersion,
) -> AgentVersion:
    await db.execute(
        update(AgentVersion)
        .where(
            AgentVersion.agent_id == agent.id,
            AgentVersion.status == "published",
            AgentVersion.id != version.id,
        )
        .values(status="archived")
    )
    version.status = "published"
    version.published_at = datetime.now(timezone.utc)
    await sync_agent_from_version(db, agent=agent, version=version)
    await db.flush()
    return version


async def enabled_tool_names_for_version(
    db: AsyncSession, version_id: UUID
) -> list[str]:
    rows = (
        await db.scalars(
            select(AgentToolBinding).where(
                AgentToolBinding.agent_version_id == version_id,
                AgentToolBinding.enabled.is_(True),
            )
        )
    ).all()
    return [r.tool_name for r in rows]


async def resolve_channel_agent(
    db: AsyncSession,
    tenant_id: str,
    channel: str,
    *,
    preferred_agent_id: UUID | None = None,
) -> tuple[Agent | None, AgentVersion | None, list[str]]:
    """
    Resolve active agent for a channel → published version → enabled tools.

    Used by voice and WhatsApp. Optional preferred_agent_id (per WhatsApp number)
    wins when active and owned by the tenant. Else prefer default + channel link,
    then any primary link, then legacy shell.channel / default agent.
    """
    channel_norm = (channel or "voice").strip().lower() or "voice"

    agent: Agent | None = None
    if preferred_agent_id is not None:
        candidate = await db.get(Agent, preferred_agent_id)
        if (
            candidate is not None
            and candidate.tenant_id == tenant_id
            and candidate.is_active
        ):
            agent = candidate

    if agent is None:
        agent = await db.scalar(
            select(Agent)
            .join(AgentChannelLink, AgentChannelLink.agent_id == Agent.id)
            .where(
                Agent.tenant_id == tenant_id,
                Agent.is_active.is_(True),
                Agent.is_default.is_(True),
                AgentChannelLink.channel == channel_norm,
            )
        )
    if agent is None:
        agent = await db.scalar(
            select(Agent)
            .join(AgentChannelLink, AgentChannelLink.agent_id == Agent.id)
            .where(
                Agent.tenant_id == tenant_id,
                Agent.is_active.is_(True),
                AgentChannelLink.channel == channel_norm,
            )
            .order_by(AgentChannelLink.is_primary.desc(), Agent.created_at.desc())
        )
    # Legacy fallback: agents without channel links yet
    if agent is None:
        agent = await db.scalar(
            select(Agent).where(
                Agent.tenant_id == tenant_id,
                Agent.is_active.is_(True),
                Agent.is_default.is_(True),
            )
        )
    if agent is None:
        agent = await db.scalar(
            select(Agent).where(
                Agent.tenant_id == tenant_id,
                Agent.is_active.is_(True),
                Agent.channel == channel_norm,
            )
        )
    if agent is None:
        return None, None, list(KNOWN_TOOL_NAMES)

    version: AgentVersion | None = None
    if agent.published_version_id:
        version = await db.get(AgentVersion, agent.published_version_id)
        if version and version.tenant_id != tenant_id:
            version = None
    if version is None:
        version = await db.scalar(
            select(AgentVersion).where(
                AgentVersion.agent_id == agent.id,
                AgentVersion.status == "published",
            )
        )

    if version is None:
        tools = default_tool_names(agent.tools_json)
        return agent, None, tools

    tools = await enabled_tool_names_for_version(db, version.id)
    if not tools:
        tools = default_tool_names(agent.tools_json)
    return agent, version, tools


async def resolve_voice_agent(
    db: AsyncSession,
    tenant_id: str,
) -> tuple[Agent | None, AgentVersion | None, list[str]]:
    """Resolve active voice agent → published version → enabled tool names."""
    return await resolve_channel_agent(db, tenant_id, "voice")
