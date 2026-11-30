"""M6 Tool Registry: schema, APIs, execute + audit log."""

from __future__ import annotations

import asyncio

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.auth.passwords import hash_password
from app.auth.rbac import assign_user_system_role
from app.config import Settings, clear_settings_cache, get_settings
from app.db.disposable_guard import validate_disposable_db_name
from app.db.models import Membership, Tenant, ToolInvocation, User
from app.db.session import expected_alembic_head
from app.main import app
from app.tools.registry import execute_registered_tool
from tests.m1_disposable import (
    DB_M6_TOOLS,
    alembic,
    async_url,
    live_bizvoice_untouched,
    psql_scalar,
    recreate_disposable_db,
)

TEST_JWT = "test-jwt-secret-m6-tool-registry-not-prod!"
PASSWORD = "ToolRegistryPass99!"


@pytest.fixture(scope="module", autouse=True)
def _live_untouched():
    live_bizvoice_untouched()
    yield
    live_bizvoice_untouched()


@pytest.fixture(scope="module")
def tools_db():
    assert DB_M6_TOOLS == "bizvoice_m6_tools"
    validate_disposable_db_name(DB_M6_TOOLS, allow_live=False)
    recreate_disposable_db(DB_M6_TOOLS)
    alembic("upgrade", "head", db_name=DB_M6_TOOLS)
    return DB_M6_TOOLS


def test_head_is_0010(tools_db):
    assert expected_alembic_head() == "0027_whatsapp_bot_completion"
    assert psql_scalar(tools_db, "SELECT version_num FROM alembic_version;") == (
        "0027_whatsapp_bot_completion"
    )


def test_tools_seeded(tools_db):
    assert (
        psql_scalar(tools_db, "SELECT to_regclass('public.tools') IS NOT NULL;")
        == "t"
    )
    assert (
        psql_scalar(
            tools_db, "SELECT to_regclass('public.tool_invocations') IS NOT NULL;"
        )
        == "t"
    )
    names = psql_scalar(
        tools_db,
        "SELECT string_agg(name, ',' ORDER BY name) FROM tools;",
    )
    assert "search_knowledge" in names
    assert "transfer_to_human" in names
    assert (
        psql_scalar(tools_db, "SELECT code FROM permissions WHERE code='tools.read';")
        == "tools.read"
    )


def _seed(db_name: str) -> None:
    async def _run():
        eng = create_async_engine(async_url(db_name), pool_pre_ping=True)
        Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)
        async with Session() as session:
            await session.execute(
                text(
                    "TRUNCATE tool_invocations, "
                    "user_roles, role_permissions, roles, "
                    "api_keys, memberships, users, "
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
def client(tools_db):
    _seed(tools_db)
    eng = create_async_engine(async_url(tools_db), pool_pre_ping=True)
    Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)

    async def _override_db():
        async with Session() as session:
            yield session

    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        jwt_secret=TEST_JWT,
        jwt_algorithm="HS256",
        jwt_access_token_minutes=15,
        api_key_pepper="test-pepper-m6-tools-ok!!",
        database_url=async_url(tools_db),
        app_env="test",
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


def test_list_and_disable_tool(client):
    token = _login(client)
    listed = client.get("/v1/tools", headers=_auth(token))
    assert listed.status_code == 200, listed.text
    items = listed.json()["items"]
    assert len(items) >= 2
    assert all("schema_json" in t for t in items)

    patched = client.patch(
        "/v1/tools/search_knowledge",
        headers=_auth(token),
        json={"is_active": False},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["is_active"] is False

    client.patch(
        "/v1/tools/search_knowledge",
        headers=_auth(token),
        json={"is_active": True},
    )


def _with_registry_db(db_name: str, coro_fn):
    async def _run():
        from app.db import session as db_session

        eng = create_async_engine(async_url(db_name), pool_pre_ping=True)
        Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)
        old_factory = db_session.AsyncSessionLocal
        db_session.AsyncSessionLocal = Session
        settings = Settings(
            _env_file=None,  # type: ignore[call-arg]
            jwt_secret=TEST_JWT,
            jwt_algorithm="HS256",
            jwt_access_token_minutes=15,
            api_key_pepper="test-pepper-m6-tools-ok!!",
            database_url=async_url(db_name),
            app_env="test",
        )
        try:
            return await coro_fn(settings, Session)
        finally:
            db_session.AsyncSessionLocal = old_factory
            await eng.dispose()

    return asyncio.run(_run())


def test_execute_logs_invocation(tools_db):
    _seed(tools_db)

    async def _body(settings, Session):
        from app.tools import catalog
        from app.tools.search_knowledge import run_search_knowledge

        async def _fake(**kwargs):
            return {"ok": True, "hits": []}

        catalog.HANDLER_REGISTRY["search_knowledge"] = _fake
        try:
            result = await execute_registered_tool(
                settings=settings,
                tenant_id="t_a",
                tool_name="search_knowledge",
                arguments={"query": "hours"},
            )
        finally:
            catalog.HANDLER_REGISTRY["search_knowledge"] = run_search_knowledge

        assert result.get("ok") is True
        async with Session() as session:
            rows = (
                await session.scalars(
                    select(ToolInvocation).where(
                        ToolInvocation.tenant_id == "t_a",
                        ToolInvocation.tool_name == "search_knowledge",
                    )
                )
            ).all()
            assert any(r.status == "success" for r in rows)

    _with_registry_db(tools_db, _body)


def test_execute_denied_when_not_enabled(tools_db):
    _seed(tools_db)

    async def _body(settings, _Session):
        result = await execute_registered_tool(
            settings=settings,
            tenant_id="t_a",
            tool_name="transfer_to_human",
            arguments={"reason": "test"},
            enabled_tools={"search_knowledge"},
        )
        assert result["ok"] is False
        assert "not enabled" in result["error"]

    _with_registry_db(tools_db, _body)


def test_missing_required_args(tools_db):
    _seed(tools_db)

    async def _body(settings, _Session):
        result = await execute_registered_tool(
            settings=settings,
            tenant_id="t_a",
            tool_name="search_knowledge",
            arguments={},
        )
        assert result["ok"] is False
        assert "Missing required" in result["error"]

    _with_registry_db(tools_db, _body)


def test_list_invocations_api(client):
    token = _login(client)
    r = client.get("/v1/tools/invocations", headers=_auth(token))
    assert r.status_code == 200, r.text
    assert "items" in r.json()
