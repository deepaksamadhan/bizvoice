"""M2.2 login / JWT tests on disposable DB ``bizvoice_m2_0002_login`` only."""

from __future__ import annotations

import asyncio
from datetime import timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.auth.jwt_tokens import TokenError, create_access_token, decode_access_token
from app.auth.passwords import hash_password, normalize_email, verify_password
from app.config import Settings, clear_settings_cache, get_settings
from app.db.disposable_guard import validate_disposable_db_name
from app.db.models import Membership, Tenant, User
from app.main import app
from tests.m1_disposable import (
    DB_0002_LOGIN,
    alembic,
    async_url,
    live_bizvoice_untouched,
    recreate_disposable_db,
)

TEST_JWT_SECRET = "test-jwt-secret-m2-2-not-for-production-use-32b"


@pytest.fixture(scope="module", autouse=True)
def _live_untouched():
    live_bizvoice_untouched()
    yield
    live_bizvoice_untouched()


@pytest.fixture(scope="module")
def login_db():
    assert DB_0002_LOGIN == "bizvoice_m2_0002_login"
    validate_disposable_db_name(DB_0002_LOGIN, allow_live=False)
    recreate_disposable_db(DB_0002_LOGIN)
    alembic("upgrade", "head", db_name=DB_0002_LOGIN)
    return DB_0002_LOGIN


@pytest.fixture
def auth_settings():
    clear_settings_cache()
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        jwt_secret=TEST_JWT_SECRET,
        jwt_algorithm="HS256",
        jwt_access_token_minutes=15,
        database_url=async_url(DB_0002_LOGIN),
    )


def _seed_users(login_db: str, password: str):
    async def _run():
        eng = create_async_engine(async_url(login_db), pool_pre_ping=True)
        Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)
        async with Session() as session:
            await session.execute(
                text(
                    "TRUNCATE api_keys, memberships, users, "
                    "whatsapp_messages, whatsapp_conversations, whatsapp_accounts, "
                    "tenants, organizations RESTART IDENTITY CASCADE"
                )
            )
            await session.commit()

            session.add_all(
                [
                    Tenant(
                        id="t_a",
                        name="Tenant A",
                        status="active",
                        voice_enabled=True,
                        whatsapp_enabled=True,
                    ),
                    Tenant(
                        id="t_b",
                        name="Tenant B",
                        status="active",
                        voice_enabled=True,
                        whatsapp_enabled=True,
                    ),
                    Tenant(
                        id="t_inactive",
                        name="Inactive Tenant",
                        status="suspended",
                        voice_enabled=True,
                        whatsapp_enabled=True,
                    ),
                ]
            )
            await session.flush()

            active = User(
                email="active@example.com",
                password_hash=hash_password(password),
                full_name="Active User",
                status="active",
            )
            inactive = User(
                email="inactive@example.com",
                password_hash=hash_password(password),
                full_name="Inactive User",
                status="disabled",
            )
            session.add_all([active, inactive])
            await session.flush()
            session.add_all(
                [
                    Membership(user_id=active.id, tenant_id="t_a", role="owner"),
                    Membership(
                        user_id=active.id, tenant_id="t_inactive", role="member"
                    ),
                    Membership(user_id=inactive.id, tenant_id="t_b", role="admin"),
                ]
            )
            await session.commit()
            active_id = active.id
        await eng.dispose()
        return active_id

    return asyncio.run(_run())


@pytest.fixture
def client(login_db, auth_settings):
    password = "CorrectHorseBattery!"
    _seed_users(login_db, password)

    eng = create_async_engine(async_url(login_db), pool_pre_ping=True)
    Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)

    async def _override_db():
        async with Session() as session:
            yield session

    def _override_settings():
        return auth_settings

    from app import deps as app_deps
    from app.api import auth as auth_api
    from app.db import session as db_session

    app.dependency_overrides[app_deps.get_db] = _override_db
    app.dependency_overrides[db_session.get_db] = _override_db
    app.dependency_overrides[get_settings] = _override_settings
    app.dependency_overrides[auth_api.get_settings] = _override_settings

    with TestClient(app, raise_server_exceptions=True) as c:
        c.password = password  # type: ignore[attr-defined]
        yield c

    app.dependency_overrides.clear()
    clear_settings_cache()
    asyncio.run(eng.dispose())


# --- unit helpers ---


def test_normalize_email():
    assert normalize_email("  Foo@Example.COM ") == "foo@example.com"


def test_password_hash_not_plaintext():
    raw = "secret-value-123"
    hashed = hash_password(raw)
    assert hashed != raw
    assert raw not in hashed
    assert verify_password(hashed, raw) is True
    assert verify_password(hashed, "wrong") is False


def test_jwt_valid_and_invalid(auth_settings):
    uid = uuid4()
    token = create_access_token(user_id=uid, settings=auth_settings)
    payload = decode_access_token(token, auth_settings)
    assert payload["sub"] == str(uid)

    bad_settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        jwt_secret="other-secret-also-long-enough-32b!!",
        jwt_algorithm="HS256",
    )
    with pytest.raises(TokenError):
        decode_access_token(token, bad_settings)

    expired = create_access_token(
        user_id=uid,
        settings=auth_settings,
        expires_delta=timedelta(seconds=-5),
    )
    with pytest.raises(TokenError, match="[Ee]xpired"):
        decode_access_token(expired, auth_settings)


# --- HTTP ---


def test_login_valid(client):
    r = client.post(
        "/v1/auth/login",
        json={"email": "  Active@Example.com ", "password": client.password},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert "password" not in body
    assert "password_hash" not in body


def test_login_invalid_password(client):
    r = client.post(
        "/v1/auth/login",
        json={"email": "active@example.com", "password": "wrong"},
    )
    assert r.status_code == 401
    assert r.json()["detail"] == "Invalid email or password"


def test_login_unknown_email(client):
    r = client.post(
        "/v1/auth/login",
        json={"email": "nobody@example.com", "password": client.password},
    )
    assert r.status_code == 401
    assert r.json()["detail"] == "Invalid email or password"


def test_login_inactive_user(client):
    r = client.post(
        "/v1/auth/login",
        json={"email": "inactive@example.com", "password": client.password},
    )
    assert r.status_code == 401


def test_me_requires_bearer(client):
    assert client.get("/v1/auth/me").status_code == 401


def test_me_safe_fields(client):
    token = client.post(
        "/v1/auth/login",
        json={"email": "active@example.com", "password": client.password},
    ).json()["access_token"]
    r = client.get("/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    body = r.json()
    assert body["email"] == "active@example.com"
    assert body["full_name"] == "Active User"
    assert body["status"] == "active"
    assert "password" not in body
    assert "password_hash" not in body


def test_me_rejects_bad_token(client):
    r = client.get(
        "/v1/auth/me",
        headers={"Authorization": "Bearer not-a-jwt"},
    )
    assert r.status_code == 401


def test_auth_tenants_only_active_memberships(client):
    token = client.post(
        "/v1/auth/login",
        json={"email": "active@example.com", "password": client.password},
    ).json()["access_token"]
    r = client.get(
        "/v1/auth/tenants",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 200
    items = r.json()["items"]
    ids = {i["tenant_id"] for i in items}
    assert ids == {"t_a"}
    assert items[0]["role"] == "owner"
    assert "t_b" not in ids
