"""M7 Knowledge/RAG: sources schema, ingest/search with mocked embeddings."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.auth.passwords import hash_password
from app.auth.rbac import assign_user_system_role
from app.config import Settings, clear_settings_cache, get_settings
from app.db.disposable_guard import validate_disposable_db_name
from app.db.models import KnowledgeChunk, KnowledgeSource, Membership, Tenant, User
from app.db.session import expected_alembic_head
from app.main import app
from tests.m1_disposable import (
    DB_M7_KNOWLEDGE,
    alembic,
    async_url,
    live_bizvoice_untouched,
    psql_scalar,
    recreate_disposable_db,
)

TEST_JWT = "test-jwt-secret-m7-knowledge-rag-not-prod!"
PASSWORD = "KnowledgeRagPass99!"
FAKE_VEC = [0.01] * 1536


@pytest.fixture(scope="module", autouse=True)
def _live_untouched():
    live_bizvoice_untouched()
    yield
    live_bizvoice_untouched()


@pytest.fixture(scope="module")
def knowledge_db():
    assert DB_M7_KNOWLEDGE == "bizvoice_m7_knowledge"
    validate_disposable_db_name(DB_M7_KNOWLEDGE, allow_live=False)
    recreate_disposable_db(DB_M7_KNOWLEDGE)
    alembic("upgrade", "head", db_name=DB_M7_KNOWLEDGE)
    return DB_M7_KNOWLEDGE


def test_head_is_0011(knowledge_db):
    assert expected_alembic_head() == "0027_whatsapp_bot_completion"
    assert psql_scalar(knowledge_db, "SELECT version_num FROM alembic_version;") == (
        "0027_whatsapp_bot_completion"
    )


def test_knowledge_sources_table(knowledge_db):
    assert (
        psql_scalar(
            knowledge_db,
            "SELECT to_regclass('public.knowledge_sources') IS NOT NULL;",
        )
        == "t"
    )
    assert (
        psql_scalar(
            knowledge_db,
            "SELECT COUNT(*) FROM information_schema.columns "
            "WHERE table_name='knowledge_chunks' AND column_name='source_id';",
        )
        == "1"
    )


def _seed(db_name: str) -> None:
    async def _run():
        eng = create_async_engine(async_url(db_name), pool_pre_ping=True)
        Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)
        async with Session() as session:
            await session.execute(
                text(
                    "TRUNCATE knowledge_chunks, knowledge_sources, "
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
def client(knowledge_db):
    _seed(knowledge_db)
    eng = create_async_engine(async_url(knowledge_db), pool_pre_ping=True)
    Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)

    async def _override_db():
        async with Session() as session:
            yield session

    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        jwt_secret=TEST_JWT,
        jwt_algorithm="HS256",
        jwt_access_token_minutes=15,
        api_key_pepper="test-pepper-m7-knowledge-ok!!",
        database_url=async_url(knowledge_db),
        openai_api_key="sk-test-not-used",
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


def test_source_crud_and_ingest_search(client, knowledge_db):
    token = _login(client)
    created = client.post(
        "/v1/knowledge/sources",
        headers=_auth(token),
        json={"name": "FAQ", "source_type": "faq", "description": "Main FAQ"},
    )
    assert created.status_code == 200, created.text
    source = created.json()
    source_id = source["id"]

    with patch(
        "app.knowledge.ingest.embed_texts",
        new=AsyncMock(return_value=[FAKE_VEC]),
    ):
        ingested = client.post(
            f"/v1/knowledge/sources/{source_id}/ingest",
            headers=_auth(token),
            json={
                "replace": True,
                "documents": [
                    {
                        "title": "Hours",
                        "text": "We are open Monday to Friday 9 to 5.",
                    }
                ],
            },
        )
    assert ingested.status_code == 200, ingested.text
    assert ingested.json()["count"] == 1

    listed = client.get("/v1/knowledge/sources", headers=_auth(token))
    assert listed.status_code == 200
    assert listed.json()["items"][0]["chunk_count"] == 1

    chunks = client.get(
        "/v1/knowledge",
        headers=_auth(token),
        params={"source_id": source_id},
    )
    assert chunks.status_code == 200
    assert len(chunks.json()["items"]) == 1
    assert chunks.json()["items"][0]["source_id"] == source_id

    with patch(
        "app.knowledge.search.embed_query",
        new=AsyncMock(return_value=FAKE_VEC),
    ):
        searched = client.post(
            "/v1/knowledge/search",
            headers=_auth(token),
            json={"query": "hours", "top_k": 3, "source_ids": [source_id]},
        )
    assert searched.status_code == 200, searched.text
    hits = searched.json()["hits"]
    assert len(hits) >= 1
    assert hits[0]["source_id"] == source_id


def test_replace_source_clears_old_chunks(client, knowledge_db):
    token = _login(client)
    source = client.post(
        "/v1/knowledge/sources",
        headers=_auth(token),
        json={"name": "SOP", "source_type": "sop"},
    ).json()
    sid = source["id"]

    with patch(
        "app.knowledge.ingest.embed_texts",
        new=AsyncMock(side_effect=lambda *_a, **_k: [FAKE_VEC]),
    ):
        client.post(
            f"/v1/knowledge/sources/{sid}/ingest",
            headers=_auth(token),
            json={
                "replace": True,
                "documents": [{"title": "Old", "text": "Old content"}],
            },
        )
        client.post(
            f"/v1/knowledge/sources/{sid}/ingest",
            headers=_auth(token),
            json={
                "replace": True,
                "documents": [{"title": "New", "text": "New content only"}],
            },
        )

    chunks = client.get(
        "/v1/knowledge", headers=_auth(token), params={"source_id": sid}
    ).json()["items"]
    assert len(chunks) == 1
    assert chunks[0]["title"] == "New"


def test_delete_source_cascades(client, knowledge_db):
    token = _login(client)
    source = client.post(
        "/v1/knowledge/sources",
        headers=_auth(token),
        json={"name": "Temp", "source_type": "document"},
    ).json()
    sid = source["id"]
    with patch(
        "app.knowledge.ingest.embed_texts",
        new=AsyncMock(return_value=[FAKE_VEC]),
    ):
        client.post(
            f"/v1/knowledge/sources/{sid}/ingest",
            headers=_auth(token),
            json={
                "replace": True,
                "documents": [{"title": "X", "text": "Y"}],
            },
        )
    deleted = client.delete(
        f"/v1/knowledge/sources/{sid}", headers=_auth(token)
    )
    assert deleted.status_code == 200

    async def _check():
        eng = create_async_engine(async_url(knowledge_db), pool_pre_ping=True)
        Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)
        async with Session() as session:
            assert await session.get(KnowledgeSource, sid) is None
            left = (
                await session.scalars(
                    select(KnowledgeChunk).where(KnowledgeChunk.source_id == sid)
                )
            ).all()
            assert left == []
        await eng.dispose()

    asyncio.run(_check())
