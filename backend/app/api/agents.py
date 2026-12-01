"""AI agent studio APIs: shell, versions, publish, channel links, tool bindings."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.studio import (
    KNOWN_TOOL_NAMES,
    create_version_with_bindings,
    default_tool_names,
    ensure_channel_link,
    next_version_number,
    normalize_execution_mode,
    publish_version,
)
from app.auth.deps import AuthContext, get_auth_context
from app.auth.rbac import require_permission
from app.db.models.agent import Agent
from app.db.models.agent_channel_link import AgentChannelLink
from app.db.models.agent_tool_binding import AgentToolBinding
from app.db.models.agent_version import AgentVersion
from app.deps import get_db
from app.tools.catalog import REALTIME_TOOLS
from app.tools.registry import list_active_tool_schemas

router = APIRouter(prefix="/v1/agents", tags=["agents"])


class AgentCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    channel: str = Field(default="voice", max_length=32)
    execution_mode: str = Field(default="ai", max_length=32)
    system_prompt: str | None = None
    greeting: str | None = None
    voice: str | None = Field(default=None, max_length=64)
    tools_json: list | dict | None = None
    config_json: dict | None = None
    is_default: bool = False
    is_active: bool = True
    publish: bool = True


class AgentUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=128)
    channel: str | None = Field(default=None, max_length=32)
    execution_mode: str | None = Field(default=None, max_length=32)
    system_prompt: str | None = None
    greeting: str | None = None
    voice: str | None = Field(default=None, max_length=64)
    tools_json: list | dict | None = None
    is_default: bool | None = None
    is_active: bool | None = None


class VersionCreate(BaseModel):
    system_prompt: str | None = None
    greeting: str | None = None
    voice: str | None = Field(default=None, max_length=64)
    change_note: str | None = Field(default=None, max_length=512)
    execution_mode: str | None = Field(default=None, max_length=32)
    config_json: dict | None = None
    locale: str | None = Field(default=None, max_length=16)
    tools: list[str] | None = None
    copy_from_published: bool = True


class VersionUpdate(BaseModel):
    system_prompt: str | None = None
    greeting: str | None = None
    voice: str | None = Field(default=None, max_length=64)
    change_note: str | None = Field(default=None, max_length=512)
    execution_mode: str | None = Field(default=None, max_length=32)
    config_json: dict | None = None
    locale: str | None = Field(default=None, max_length=16)


class ChannelLinkIn(BaseModel):
    channel: str = Field(..., min_length=1, max_length=32)
    is_primary: bool = True


class ChannelsReplace(BaseModel):
    channels: list[ChannelLinkIn] = Field(default_factory=list)


class ToolBindingIn(BaseModel):
    tool_name: str = Field(..., min_length=1, max_length=128)
    enabled: bool = True


class ToolsReplace(BaseModel):
    tools: list[ToolBindingIn] = Field(default_factory=list)


def _agent_item(a: Agent) -> dict:
    return {
        "id": str(a.id),
        "name": a.name,
        "description": getattr(a, "description", None),
        "category": getattr(a, "category", None),
        "objective": getattr(a, "objective", None),
        "agent_kind": getattr(a, "agent_kind", None) or "studio",
        "hub_status": getattr(a, "hub_status", None) or "draft",
        "channel": a.channel,
        "execution_mode": normalize_execution_mode(
            getattr(a, "execution_mode", None)
        ),
        "system_prompt": a.system_prompt,
        "greeting": a.greeting,
        "voice": a.voice,
        "locale": getattr(a, "locale", None),
        "tools_json": a.tools_json,
        "is_default": a.is_default,
        "is_active": a.is_active,
        "published_version_id": (
            str(a.published_version_id) if a.published_version_id else None
        ),
        "created_at": a.created_at.isoformat() if a.created_at else None,
    }


def _version_item(v: AgentVersion) -> dict:
    return {
        "id": str(v.id),
        "agent_id": str(v.agent_id),
        "version_number": v.version_number,
        "status": v.status,
        "execution_mode": normalize_execution_mode(
            getattr(v, "execution_mode", None)
        ),
        "config_json": v.config_json,
        "system_prompt": v.system_prompt,
        "greeting": v.greeting,
        "voice": v.voice,
        "locale": getattr(v, "locale", None),
        "change_note": v.change_note,
        "created_at": v.created_at.isoformat() if v.created_at else None,
        "published_at": v.published_at.isoformat() if v.published_at else None,
    }


def _link_item(link: AgentChannelLink) -> dict:
    return {
        "id": str(link.id),
        "agent_id": str(link.agent_id),
        "channel": link.channel,
        "is_primary": link.is_primary,
        "created_at": link.created_at.isoformat() if link.created_at else None,
    }


def _binding_item(b: AgentToolBinding) -> dict:
    return {
        "id": str(b.id),
        "agent_version_id": str(b.agent_version_id),
        "tool_name": b.tool_name,
        "enabled": b.enabled,
    }


async def _get_agent(
    db: AsyncSession, agent_id: UUID, tenant_id: str
) -> Agent:
    row = await db.get(Agent, agent_id)
    if row is None or row.tenant_id != tenant_id:
        raise HTTPException(status_code=404, detail="Agent not found")
    return row


async def _get_version(
    db: AsyncSession, agent: Agent, version_id: UUID
) -> AgentVersion:
    row = await db.get(AgentVersion, version_id)
    if (
        row is None
        or row.agent_id != agent.id
        or row.tenant_id != agent.tenant_id
    ):
        raise HTTPException(status_code=404, detail="Version not found")
    return row


@router.get("/tools")
async def list_available_tools(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "agents.read")
    items = await list_active_tool_schemas(db)
    return {"items": items or REALTIME_TOOLS}


@router.get("")
async def list_agents(
    ctx: AuthContext = Depends(get_auth_context),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "agents.read")
    rows = (
        await db.scalars(
            select(Agent)
            .where(Agent.tenant_id == ctx.tenant_id)
            .order_by(Agent.created_at.desc())
            .limit(limit)
        )
    ).all()
    return {"items": [_agent_item(a) for a in rows]}


@router.post("")
async def create_agent(
    payload: AgentCreate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "agents.write")
    if payload.is_default:
        await db.execute(
            update(Agent)
            .where(Agent.tenant_id == ctx.tenant_id)
            .values(is_default=False)
        )
    tools = default_tool_names(payload.tools_json)
    mode = normalize_execution_mode(payload.execution_mode)
    row = Agent(
        tenant_id=ctx.tenant_id,
        name=payload.name.strip(),
        channel=payload.channel or "voice",
        execution_mode=mode,
        system_prompt=payload.system_prompt,
        greeting=payload.greeting,
        voice=payload.voice,
        tools_json=tools,
        is_default=payload.is_default,
        is_active=payload.is_active,
    )
    db.add(row)
    await db.flush()

    version = await create_version_with_bindings(
        db,
        agent=row,
        version_number=1,
        status="draft",
        system_prompt=payload.system_prompt,
        greeting=payload.greeting,
        voice=payload.voice,
        change_note="Initial version",
        tool_names=tools,
        published=False,
        execution_mode=mode,
        config_json=payload.config_json,
    )
    await ensure_channel_link(
        db, agent=row, channel=row.channel or "voice", is_primary=True
    )
    if payload.publish:
        await publish_version(db, agent=row, version=version)

    await db.commit()
    await db.refresh(row)
    return _agent_item(row)


@router.patch("/{agent_id}")
async def update_agent(
    agent_id: UUID,
    payload: AgentUpdate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "agents.write")
    row = await _get_agent(db, agent_id, ctx.tenant_id)
    data = payload.model_dump(exclude_unset=True)
    if data.get("is_default"):
        await db.execute(
            update(Agent)
            .where(Agent.tenant_id == ctx.tenant_id, Agent.id != row.id)
            .values(is_default=False)
        )

    content_keys = {
        "system_prompt",
        "greeting",
        "voice",
        "tools_json",
        "execution_mode",
    }
    content_updates = {k: data.pop(k) for k in list(data.keys()) if k in content_keys}
    if "execution_mode" in content_updates:
        content_updates["execution_mode"] = normalize_execution_mode(
            content_updates["execution_mode"]
        )
    for key, value in data.items():
        setattr(row, key, value)
        if key == "channel" and value:
            await ensure_channel_link(
                db, agent=row, channel=str(value), is_primary=True
            )

    if content_updates:
        draft = await db.scalar(
            select(AgentVersion)
            .where(
                AgentVersion.agent_id == row.id,
                AgentVersion.status == "draft",
            )
            .order_by(AgentVersion.version_number.desc())
        )
        if draft is None:
            draft = await create_version_with_bindings(
                db,
                agent=row,
                version_number=await next_version_number(db, row.id),
                status="draft",
                system_prompt=content_updates.get(
                    "system_prompt", row.system_prompt
                ),
                greeting=content_updates.get("greeting", row.greeting),
                voice=content_updates.get("voice", row.voice),
                change_note="Edited from agent shell",
                tool_names=(
                    default_tool_names(content_updates["tools_json"])
                    if "tools_json" in content_updates
                    else default_tool_names(row.tools_json)
                ),
                execution_mode=content_updates.get(
                    "execution_mode", row.execution_mode
                ),
            )
        else:
            if "system_prompt" in content_updates:
                draft.system_prompt = content_updates["system_prompt"]
            if "greeting" in content_updates:
                draft.greeting = content_updates["greeting"]
            if "voice" in content_updates:
                draft.voice = content_updates["voice"]
            if "execution_mode" in content_updates:
                draft.execution_mode = content_updates["execution_mode"]
            if "tools_json" in content_updates:
                names = default_tool_names(content_updates["tools_json"])
                existing = (
                    await db.scalars(
                        select(AgentToolBinding).where(
                            AgentToolBinding.agent_version_id == draft.id
                        )
                    )
                ).all()
                for b in existing:
                    await db.delete(b)
                for name in names:
                    db.add(
                        AgentToolBinding(
                            agent_version_id=draft.id,
                            tenant_id=row.tenant_id,
                            tool_name=name,
                            enabled=True,
                        )
                    )
        # Keep denormalized fields in sync for console display (live traffic uses publish)
        for key, value in content_updates.items():
            if key == "tools_json":
                row.tools_json = default_tool_names(value)
            else:
                setattr(row, key, value)

    await db.commit()
    await db.refresh(row)
    return _agent_item(row)


@router.delete("/{agent_id}")
async def delete_agent(
    agent_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "agents.write")
    row = await _get_agent(db, agent_id, ctx.tenant_id)
    # Clear published_version_id before delete to avoid FK cycles
    row.published_version_id = None
    await db.flush()
    await db.delete(row)
    await db.commit()
    return {"ok": True}


@router.get("/{agent_id}/versions")
async def list_versions(
    agent_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "agents.read")
    agent = await _get_agent(db, agent_id, ctx.tenant_id)
    rows = (
        await db.scalars(
            select(AgentVersion)
            .where(AgentVersion.agent_id == agent.id)
            .order_by(AgentVersion.version_number.desc())
        )
    ).all()
    return {"items": [_version_item(v) for v in rows]}


@router.post("/{agent_id}/versions")
async def create_version(
    agent_id: UUID,
    payload: VersionCreate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "agents.write")
    agent = await _get_agent(db, agent_id, ctx.tenant_id)

    system_prompt = payload.system_prompt
    greeting = payload.greeting
    voice = payload.voice
    tools = payload.tools
    execution_mode = payload.execution_mode
    config_json = payload.config_json
    locale = payload.locale
    if payload.copy_from_published and agent.published_version_id:
        published = await db.get(AgentVersion, agent.published_version_id)
        if published:
            if system_prompt is None:
                system_prompt = published.system_prompt
            if greeting is None:
                greeting = published.greeting
            if voice is None:
                voice = published.voice
            if execution_mode is None:
                execution_mode = published.execution_mode
            if config_json is None:
                config_json = published.config_json
            if locale is None:
                locale = published.locale
            if tools is None:
                tools = [
                    b.tool_name
                    for b in (
                        await db.scalars(
                            select(AgentToolBinding).where(
                                AgentToolBinding.agent_version_id == published.id,
                                AgentToolBinding.enabled.is_(True),
                            )
                        )
                    ).all()
                ]

    version = await create_version_with_bindings(
        db,
        agent=agent,
        version_number=await next_version_number(db, agent.id),
        status="draft",
        system_prompt=system_prompt if system_prompt is not None else agent.system_prompt,
        greeting=greeting if greeting is not None else agent.greeting,
        voice=voice if voice is not None else agent.voice,
        change_note=payload.change_note or "New draft",
        tool_names=tools or default_tool_names(agent.tools_json),
        execution_mode=execution_mode,
        config_json=config_json,
        locale=locale,
    )
    await db.commit()
    await db.refresh(version)
    return _version_item(version)


@router.get("/{agent_id}/versions/{version_id}")
async def get_version(
    agent_id: UUID,
    version_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "agents.read")
    agent = await _get_agent(db, agent_id, ctx.tenant_id)
    version = await _get_version(db, agent, version_id)
    bindings = (
        await db.scalars(
            select(AgentToolBinding).where(
                AgentToolBinding.agent_version_id == version.id
            )
        )
    ).all()
    item = _version_item(version)
    item["tools"] = [_binding_item(b) for b in bindings]
    return item


@router.patch("/{agent_id}/versions/{version_id}")
async def update_version(
    agent_id: UUID,
    version_id: UUID,
    payload: VersionUpdate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "agents.write")
    agent = await _get_agent(db, agent_id, ctx.tenant_id)
    version = await _get_version(db, agent, version_id)
    if version.status != "draft":
        raise HTTPException(
            status_code=400, detail="Only draft versions can be edited"
        )
    data = payload.model_dump(exclude_unset=True)
    if "execution_mode" in data:
        data["execution_mode"] = normalize_execution_mode(data["execution_mode"])
    for key, value in data.items():
        setattr(version, key, value)
    await db.commit()
    await db.refresh(version)
    return _version_item(version)


@router.post("/{agent_id}/versions/{version_id}/publish")
async def publish_agent_version(
    agent_id: UUID,
    version_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "agents.write")
    agent = await _get_agent(db, agent_id, ctx.tenant_id)
    version = await _get_version(db, agent, version_id)
    if version.status == "archived":
        raise HTTPException(
            status_code=400, detail="Archived versions cannot be published"
        )
    await publish_version(db, agent=agent, version=version)
    await db.commit()
    await db.refresh(agent)
    await db.refresh(version)
    return {"agent": _agent_item(agent), "version": _version_item(version)}


@router.get("/{agent_id}/channels")
async def list_channels(
    agent_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "agents.read")
    agent = await _get_agent(db, agent_id, ctx.tenant_id)
    rows = (
        await db.scalars(
            select(AgentChannelLink)
            .where(AgentChannelLink.agent_id == agent.id)
            .order_by(AgentChannelLink.channel.asc())
        )
    ).all()
    return {"items": [_link_item(r) for r in rows]}


@router.put("/{agent_id}/channels")
async def replace_channels(
    agent_id: UUID,
    payload: ChannelsReplace,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "agents.write")
    agent = await _get_agent(db, agent_id, ctx.tenant_id)
    if not payload.channels:
        raise HTTPException(status_code=400, detail="At least one channel required")

    existing = (
        await db.scalars(
            select(AgentChannelLink).where(AgentChannelLink.agent_id == agent.id)
        )
    ).all()
    for link in existing:
        await db.delete(link)
    await db.flush()

    seen: set[str] = set()
    primary_set = False
    for item in payload.channels:
        channel = item.channel.strip().lower()
        if not channel or channel in seen:
            continue
        seen.add(channel)
        is_primary = item.is_primary and not primary_set
        if is_primary:
            primary_set = True
        db.add(
            AgentChannelLink(
                agent_id=agent.id,
                tenant_id=agent.tenant_id,
                channel=channel,
                is_primary=is_primary,
            )
        )
    if not seen:
        raise HTTPException(status_code=400, detail="At least one channel required")
    if not primary_set:
        # First channel becomes primary
        first = await db.scalar(
            select(AgentChannelLink).where(AgentChannelLink.agent_id == agent.id)
        )
        if first:
            first.is_primary = True
    # Keep denormalized channel as primary / first
    primary = await db.scalar(
        select(AgentChannelLink).where(
            AgentChannelLink.agent_id == agent.id,
            AgentChannelLink.is_primary.is_(True),
        )
    )
    if primary:
        agent.channel = primary.channel

    await db.commit()
    rows = (
        await db.scalars(
            select(AgentChannelLink)
            .where(AgentChannelLink.agent_id == agent.id)
            .order_by(AgentChannelLink.channel.asc())
        )
    ).all()
    return {"items": [_link_item(r) for r in rows]}


@router.get("/{agent_id}/versions/{version_id}/tools")
async def list_version_tools(
    agent_id: UUID,
    version_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "agents.read")
    agent = await _get_agent(db, agent_id, ctx.tenant_id)
    version = await _get_version(db, agent, version_id)
    rows = (
        await db.scalars(
            select(AgentToolBinding).where(
                AgentToolBinding.agent_version_id == version.id
            )
        )
    ).all()
    return {
        "items": [_binding_item(b) for b in rows],
        "available": list(KNOWN_TOOL_NAMES),
    }


@router.put("/{agent_id}/versions/{version_id}/tools")
async def replace_version_tools(
    agent_id: UUID,
    version_id: UUID,
    payload: ToolsReplace,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "agents.write")
    agent = await _get_agent(db, agent_id, ctx.tenant_id)
    version = await _get_version(db, agent, version_id)
    if version.status != "draft":
        raise HTTPException(
            status_code=400, detail="Only draft version tools can be edited"
        )

    existing = (
        await db.scalars(
            select(AgentToolBinding).where(
                AgentToolBinding.agent_version_id == version.id
            )
        )
    ).all()
    for b in existing:
        await db.delete(b)
    await db.flush()

    seen: set[str] = set()
    for item in payload.tools:
        name = item.tool_name.strip()
        if not name or name in seen:
            continue
        if name not in KNOWN_TOOL_NAMES:
            raise HTTPException(status_code=400, detail=f"Unknown tool: {name}")
        seen.add(name)
        db.add(
            AgentToolBinding(
                agent_version_id=version.id,
                tenant_id=agent.tenant_id,
                tool_name=name,
                enabled=item.enabled,
            )
        )
    await db.commit()
    rows = (
        await db.scalars(
            select(AgentToolBinding).where(
                AgentToolBinding.agent_version_id == version.id
            )
        )
    ).all()
    return {"items": [_binding_item(b) for b in rows]}
