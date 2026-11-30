"""M3 first-class agents: schema + versions/publish/channels/tools on disposable DB."""

from __future__ import annotations

import asyncio

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.agents.studio import (
    effective_reply_mode,
    filter_realtime_tools,
    normalize_execution_mode,
    resolve_channel_agent,
    resolve_voice_agent,
)
from app.auth.passwords import hash_password
from app.auth.rbac import assign_user_system_role
from app.config import Settings, clear_settings_cache, get_settings
from app.db.disposable_guard import validate_disposable_db_name
from app.db.models import Agent, AgentChannelLink, AgentToolBinding, AgentVersion, Membership, Tenant, User
from app.db.session import expected_alembic_head
from app.main import app
from tests.m1_disposable import (
    DB_M3_AGENTS,
    alembic,
    async_url,
    live_bizvoice_untouched,
    psql_scalar,
    recreate_disposable_db,
)

TEST_JWT = "test-jwt-secret-m3-agents-not-prod-32b!!"
PASSWORD = "AgentStudioPass99!"


@pytest.fixture(scope="module", autouse=True)
def _live_untouched():
    live_bizvoice_untouched()
    yield
    live_bizvoice_untouched()


@pytest.fixture(scope="module")
def agents_db():
    assert DB_M3_AGENTS == "bizvoice_m3_agents"
    validate_disposable_db_name(DB_M3_AGENTS, allow_live=False)
    recreate_disposable_db(DB_M3_AGENTS)
    alembic("upgrade", "head", db_name=DB_M3_AGENTS)
    return DB_M3_AGENTS


def test_head_is_0007(agents_db):
    assert expected_alembic_head() == "0027_whatsapp_bot_completion"
    assert psql_scalar(agents_db, "SELECT version_num FROM alembic_version;") == (
        "0027_whatsapp_bot_completion"
    )


def test_agent_studio_tables_exist(agents_db):
    for table in (
        "agents",
        "agent_versions",
        "agent_channel_links",
        "agent_tool_bindings",
    ):
        assert (
            psql_scalar(
                agents_db,
                f"SELECT to_regclass('public.{table}') IS NOT NULL;",
            )
            == "t"
        )
    assert (
        psql_scalar(
            agents_db,
            "SELECT COUNT(*) FROM information_schema.columns "
            "WHERE table_name='agents' AND column_name='published_version_id';",
        )
        == "1"
    )
    assert (
        psql_scalar(
            agents_db,
            "SELECT COUNT(*) FROM information_schema.columns "
            "WHERE table_name='agent_versions' AND column_name='execution_mode';",
        )
        == "1"
    )
    assert (
        psql_scalar(
            agents_db,
            "SELECT COUNT(*) FROM information_schema.columns "
            "WHERE table_name='agent_versions' AND column_name='config_json';",
        )
        == "1"
    )


def test_normalize_execution_mode():
    assert normalize_execution_mode(None) == "ai"
    assert normalize_execution_mode("AI") == "ai"
    assert normalize_execution_mode("flow") == "flow"
    assert normalize_execution_mode("hybrid") == "hybrid"
    assert normalize_execution_mode("nope") == "ai"
    assert effective_reply_mode("flow") == "flow"
    assert effective_reply_mode("hybrid") == "hybrid"
    assert effective_reply_mode("ai") == "ai"


def test_filter_realtime_tools():
    assert len(filter_realtime_tools(None)) >= 2
    only = filter_realtime_tools(["search_knowledge"])
    assert len(only) == 1
    assert only[0]["name"] == "search_knowledge"
    assert filter_realtime_tools([]) == []


def _seed(db_name: str) -> None:
    async def _run():
        eng = create_async_engine(async_url(db_name), pool_pre_ping=True)
        Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)
        async with Session() as session:
            await session.execute(
                text(
                    "TRUNCATE agent_tool_bindings, agent_channel_links, agent_versions, "
                    "agents, user_roles, role_permissions, roles, "
                    "api_keys, memberships, users, "
                    "whatsapp_messages, whatsapp_conversations, whatsapp_accounts, "
                    "tenants, organizations RESTART IDENTITY CASCADE"
                )
            )
            await session.commit()

            session.add(
                Tenant(
                    id="t_a",
                    name="A",
                    status="active",
                    voice_enabled=True,
                    whatsapp_enabled=True,
                )
            )
            await session.flush()
            owner = User(
                email="owner@example.com",
                password_hash=hash_password(PASSWORD),
                status="active",
            )
            session.add(owner)
            await session.flush()
            session.add(Membership(user_id=owner.id, tenant_id="t_a", role="owner"))
            await assign_user_system_role(
                session, user_id=owner.id, tenant_id="t_a", role_name="owner"
            )
            await session.commit()
        await eng.dispose()

    asyncio.run(_run())


@pytest.fixture
def client(agents_db):
    _seed(agents_db)
    eng = create_async_engine(async_url(agents_db), pool_pre_ping=True)
    Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)

    async def _override_db():
        async with Session() as session:
            yield session

    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        jwt_secret=TEST_JWT,
        jwt_algorithm="HS256",
        jwt_access_token_minutes=15,
        api_key_pepper="test-pepper-m3-agents-ok!!",
        database_url=async_url(agents_db),
    )

    def _override_settings():
        return settings

    from app import deps as app_deps
    from app.api import auth as auth_api
    from app.db import session as db_session

    clear_settings_cache()
    app.dependency_overrides[app_deps.get_db] = _override_db
    app.dependency_overrides[db_session.get_db] = _override_db
    app.dependency_overrides[get_settings] = _override_settings
    app.dependency_overrides[auth_api.get_settings] = _override_settings

    with TestClient(app, raise_server_exceptions=True) as c:
        yield c

    app.dependency_overrides.clear()
    clear_settings_cache()
    asyncio.run(eng.dispose())


def _login(client: TestClient) -> str:
    r = client.post(
        "/v1/auth/login",
        json={"email": "owner@example.com", "password": PASSWORD},
    )
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "X-BizVoice-Tenant": "t_a"}


def test_create_publishes_v1_with_channel_and_tools(client, agents_db):
    token = _login(client)
    r = client.post(
        "/v1/agents",
        headers=_auth(token),
        json={
            "name": "Front desk",
            "system_prompt": "Be helpful",
            "greeting": "Hello",
            "voice": "alloy",
            "is_default": True,
        },
    )
    assert r.status_code == 200, r.text
    agent = r.json()
    assert agent["published_version_id"]
    assert agent["system_prompt"] == "Be helpful"

    versions = client.get(
        f"/v1/agents/{agent['id']}/versions", headers=_auth(token)
    ).json()["items"]
    assert len(versions) == 1
    assert versions[0]["status"] == "published"
    assert versions[0]["version_number"] == 1

    channels = client.get(
        f"/v1/agents/{agent['id']}/channels", headers=_auth(token)
    ).json()["items"]
    assert any(c["channel"] == "voice" for c in channels)

    tools = client.get(
        f"/v1/agents/{agent['id']}/versions/{versions[0]['id']}/tools",
        headers=_auth(token),
    ).json()["items"]
    names = {t["tool_name"] for t in tools}
    assert "search_knowledge" in names
    assert "transfer_to_human" in names


def test_draft_edit_publish_and_voice_resolve(client, agents_db):
    token = _login(client)
    created = client.post(
        "/v1/agents",
        headers=_auth(token),
        json={
            "name": "Voice bot",
            "system_prompt": "v1 prompt",
            "greeting": "Hi v1",
            "is_default": True,
        },
    ).json()
    agent_id = created["id"]

    draft = client.post(
        f"/v1/agents/{agent_id}/versions",
        headers=_auth(token),
        json={"change_note": "Tighten prompt", "system_prompt": "v2 prompt"},
    ).json()
    assert draft["status"] == "draft"
    assert draft["version_number"] == 2
    assert draft["system_prompt"] == "v2 prompt"

    # Disable transfer on draft
    put_tools = client.put(
        f"/v1/agents/{agent_id}/versions/{draft['id']}/tools",
        headers=_auth(token),
        json={
            "tools": [
                {"tool_name": "search_knowledge", "enabled": True},
                {"tool_name": "transfer_to_human", "enabled": False},
            ]
        },
    )
    assert put_tools.status_code == 200, put_tools.text

    published = client.post(
        f"/v1/agents/{agent_id}/versions/{draft['id']}/publish",
        headers=_auth(token),
    )
    assert published.status_code == 200, published.text
    body = published.json()
    assert body["version"]["status"] == "published"
    assert body["agent"]["system_prompt"] == "v2 prompt"
    assert body["agent"]["tools_json"] == ["search_knowledge"]

    # Previous published archived
    versions = client.get(
        f"/v1/agents/{agent_id}/versions", headers=_auth(token)
    ).json()["items"]
    statuses = {v["version_number"]: v["status"] for v in versions}
    assert statuses[1] == "archived"
    assert statuses[2] == "published"

    async def _resolve():
        eng = create_async_engine(async_url(agents_db), pool_pre_ping=True)
        Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)
        async with Session() as session:
            agent, version, tools = await resolve_voice_agent(session, "t_a")
            assert agent is not None
            assert version is not None
            assert version.system_prompt == "v2 prompt"
            assert tools == ["search_knowledge"]
        await eng.dispose()

    asyncio.run(_resolve())


def test_replace_channels(client):
    token = _login(client)
    agent = client.post(
        "/v1/agents",
        headers=_auth(token),
        json={"name": "Omni", "channel": "voice"},
    ).json()
    r = client.put(
        f"/v1/agents/{agent['id']}/channels",
        headers=_auth(token),
        json={
            "channels": [
                {"channel": "voice", "is_primary": True},
                {"channel": "whatsapp", "is_primary": False},
            ]
        },
    )
    assert r.status_code == 200, r.text
    channels = {c["channel"]: c["is_primary"] for c in r.json()["items"]}
    assert channels["voice"] is True
    assert channels["whatsapp"] is False


def test_execution_mode_and_whatsapp_resolve(client, agents_db):
    token = _login(client)
    created = client.post(
        "/v1/agents",
        headers=_auth(token),
        json={
            "name": "WA agent",
            "channel": "whatsapp",
            "execution_mode": "flow",
            "system_prompt": "WhatsApp prompt from agent",
            "is_default": True,
            "config_json": {"flow_id": "placeholder"},
        },
    ).json()
    assert created["execution_mode"] == "flow"
    agent_id = created["id"]

    versions = client.get(
        f"/v1/agents/{agent_id}/versions", headers=_auth(token)
    ).json()["items"]
    assert versions[0]["execution_mode"] == "flow"
    assert versions[0]["config_json"] == {"flow_id": "placeholder"}

    client.put(
        f"/v1/agents/{agent_id}/channels",
        headers=_auth(token),
        json={
            "channels": [
                {"channel": "whatsapp", "is_primary": True},
                {"channel": "voice", "is_primary": False},
            ]
        },
    )

    draft = client.post(
        f"/v1/agents/{agent_id}/versions",
        headers=_auth(token),
        json={
            "execution_mode": "hybrid",
            "system_prompt": "Hybrid WA prompt",
            "config_json": {"nodes": []},
            "change_note": "hybrid draft",
        },
    ).json()
    assert draft["execution_mode"] == "hybrid"
    pub = client.post(
        f"/v1/agents/{agent_id}/versions/{draft['id']}/publish",
        headers=_auth(token),
    )
    assert pub.status_code == 200, pub.text
    assert pub.json()["agent"]["execution_mode"] == "hybrid"
    assert pub.json()["version"]["execution_mode"] == "hybrid"

    async def _resolve():
        eng = create_async_engine(async_url(agents_db), pool_pre_ping=True)
        Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)
        async with Session() as session:
            agent, version, _tools = await resolve_channel_agent(
                session, "t_a", "whatsapp"
            )
            assert agent is not None
            assert version is not None
            assert version.system_prompt == "Hybrid WA prompt"
            assert version.execution_mode == "hybrid"
            assert effective_reply_mode(version.execution_mode) == "hybrid"
        await eng.dispose()

    asyncio.run(_resolve())


def test_backfill_on_existing_agent_row(agents_db):
    """Upgrade path: agent inserted pre-studio gets version/link/bindings via migration.

    Fresh DB already at 0007; simulate by inserting agent then verifying helpers
    still create studio rows on API create (covered above). Here assert ORM can
    round-trip published_version_id.
    """

    async def _run():
        eng = create_async_engine(async_url(agents_db), pool_pre_ping=True)
        Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)
        async with Session() as session:
            if await session.get(Tenant, "t_orm") is None:
                session.add(
                    Tenant(
                        id="t_orm",
                        name="ORM",
                        status="active",
                        voice_enabled=True,
                        whatsapp_enabled=True,
                    )
                )
                await session.flush()
            agent = Agent(
                tenant_id="t_orm",
                name="Legacy",
                channel="voice",
                system_prompt="hi",
                is_default=True,
                is_active=True,
                tools_json=["search_knowledge"],
            )
            session.add(agent)
            await session.flush()
            version = AgentVersion(
                agent_id=agent.id,
                tenant_id="t_orm",
                version_number=1,
                status="published",
                system_prompt="hi",
            )
            session.add(version)
            await session.flush()
            agent.published_version_id = version.id
            session.add(
                AgentChannelLink(
                    agent_id=agent.id,
                    tenant_id="t_orm",
                    channel="voice",
                    is_primary=True,
                )
            )
            session.add(
                AgentToolBinding(
                    agent_version_id=version.id,
                    tenant_id="t_orm",
                    tool_name="search_knowledge",
                    enabled=True,
                )
            )
            await session.commit()

            loaded = await session.scalar(
                select(Agent).where(Agent.id == agent.id)
            )
            assert loaded is not None
            assert loaded.published_version_id == version.id
            links = (
                await session.scalars(
                    select(AgentChannelLink).where(
                        AgentChannelLink.agent_id == agent.id
                    )
                )
            ).all()
            assert len(links) == 1
        await eng.dispose()

    asyncio.run(_run())
