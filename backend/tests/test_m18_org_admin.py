"""M18 Org / team admin: organization read/update, tenants list, add member."""

from __future__ import annotations

import asyncio

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.auth.passwords import hash_password
from app.auth.rbac import assign_user_system_role
from app.config import Settings, clear_settings_cache, get_settings
from app.db.disposable_guard import validate_disposable_db_name
from app.db.models import Membership, Organization, Tenant, User
from app.db.session import expected_alembic_head
from app.main import app
from app.security.rate_limit import reset_rate_limiter_for_tests
from tests.m1_disposable import (
    DB_M18_ORGADMIN,
    alembic,
    async_url,
    live_bizvoice_untouched,
    psql_scalar,
    recreate_disposable_db,
)

TEST_JWT = "test-jwt-secret-m18-orgadmin-not-prod!"
PASSWORD = "OrgAdminPass99!"


@pytest.fixture(scope="module", autouse=True)
def _live_untouched():
    live_bizvoice_untouched()
    yield
    live_bizvoice_untouched()


@pytest.fixture(scope="module")
def org_db():
    assert DB_M18_ORGADMIN == "bizvoice_m18_orgadmin"
    validate_disposable_db_name(DB_M18_ORGADMIN, allow_live=False)
    recreate_disposable_db(DB_M18_ORGADMIN)
    alembic("upgrade", "head", db_name=DB_M18_ORGADMIN)
    return DB_M18_ORGADMIN


def _seed(db_name: str) -> None:
    async def _run():
        eng = create_async_engine(async_url(db_name), pool_pre_ping=True)
        Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)
        async with Session() as session:
            await session.execute(
                text(
                    "TRUNCATE user_roles, role_permissions, roles, "
                    "api_keys, memberships, users, "
                    "tenants, organizations RESTART IDENTITY CASCADE"
                )
            )
            await session.commit()
            session.add(Organization(id="org_a", name="Org A", status="active"))
            session.add(Organization(id="org_b", name="Org B", status="active"))
            await session.flush()
            for tid, org in (("t_a", "org_a"), ("t_b", "org_a"), ("t_c", "org_b")):
                session.add(
                    Tenant(
                        id=tid,
                        name=tid.upper(),
                        status="active",
                        voice_enabled=True,
                        whatsapp_enabled=True,
                        organization_id=org,
                    )
                )
            await session.flush()
            users = {}
            for email in (
                "owner@example.com",
                "admin@example.com",
                "member@example.com",
                "other@example.com",
            ):
                u = User(
                    email=email,
                    password_hash=hash_password(PASSWORD),
                    status="active",
                )
                session.add(u)
                await session.flush()
                users[email] = u
            plan = (
                ("owner@example.com", "t_a", "owner"),
                ("owner@example.com", "t_b", "owner"),
                ("admin@example.com", "t_a", "admin"),
                ("member@example.com", "t_a", "member"),
                ("other@example.com", "t_c", "owner"),
            )
            for email, tid, role in plan:
                session.add(
                    Membership(user_id=users[email].id, tenant_id=tid, role=role)
                )
                await assign_user_system_role(
                    session, user_id=users[email].id, tenant_id=tid, role_name=role
                )
            await session.commit()
        await eng.dispose()

    asyncio.run(_run())


@pytest.fixture
def client(org_db):
    _seed(org_db)
    eng = create_async_engine(async_url(org_db), pool_pre_ping=True)
    Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)

    async def _override_db():
        async with Session() as session:
            yield session

    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        jwt_secret=TEST_JWT,
        jwt_algorithm="HS256",
        jwt_access_token_minutes=15,
        api_key_pepper="test-pepper-m18-orgadmin-ok!",
        database_url=async_url(org_db),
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

    reset_rate_limiter_for_tests()
    with TestClient(app, raise_server_exceptions=True) as c:
        yield c

    reset_rate_limiter_for_tests()
    app.dependency_overrides.clear()
    clear_settings_cache()
    asyncio.run(eng.dispose())


def _login(client: TestClient, email: str = "owner@example.com", password: str = PASSWORD) -> str:
    r = client.post("/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def _auth(token: str, tenant: str = "t_a") -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "X-BizVoice-Tenant": tenant}


def test_head_is_0021(org_db):
    assert expected_alembic_head() == "0027_whatsapp_bot_completion"
    assert psql_scalar(org_db, "SELECT version_num FROM alembic_version;") == (
        "0027_whatsapp_bot_completion"
    )


def test_org_permissions_seeded(org_db):
    for code in ("organizations.read", "organizations.write"):
        assert (
            psql_scalar(
                org_db, f"SELECT count(*) FROM permissions WHERE code = '{code}';"
            )
            == "1"
        )


def test_owner_reads_and_updates_org(client):
    token = _login(client)
    r = client.get("/v1/organizations/org_a", headers=_auth(token))
    assert r.status_code == 200, r.text
    assert r.json()["name"] == "Org A"
    assert r.json()["tenant_count"] == 2

    u = client.patch(
        "/v1/organizations/org_a", headers=_auth(token), json={"name": "Org A Renamed"}
    )
    assert u.status_code == 200, u.text
    assert u.json()["name"] == "Org A Renamed"
    assert client.get("/v1/organizations/org_a", headers=_auth(token)).json()["name"] == (
        "Org A Renamed"
    )


def test_org_of_other_tenant_is_404(client):
    token = _login(client)
    r = client.get("/v1/organizations/org_b", headers=_auth(token))
    assert r.status_code == 404, r.text
    r2 = client.patch(
        "/v1/organizations/org_b", headers=_auth(token), json={"name": "hijack"}
    )
    assert r2.status_code == 404, r2.text


def test_member_reads_but_cannot_write_org(client):
    member = _login(client, "member@example.com")
    assert client.get("/v1/organizations/org_a", headers=_auth(member)).status_code == 200
    r = client.patch(
        "/v1/organizations/org_a", headers=_auth(member), json={"name": "nope"}
    )
    assert r.status_code == 403, r.text


def test_org_tenants_only_memberships_in_org(client):
    owner = _login(client)
    r = client.get("/v1/organizations/org_a/tenants", headers=_auth(owner))
    assert r.status_code == 200, r.text
    ids = {t["id"] for t in r.json()["items"]}
    assert ids == {"t_a", "t_b"}
    admin = _login(client, "admin@example.com")
    r2 = client.get("/v1/organizations/org_a/tenants", headers=_auth(admin))
    assert {t["id"] for t in r2.json()["items"]} == {"t_a"}


def test_add_new_member_with_password_can_login(client):
    owner = _login(client)
    r = client.post(
        "/v1/tenants/t_a/members",
        headers=_auth(owner),
        json={"email": "New.Hire@Example.com", "role": "member", "password": "NewHirePass1!"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["created_user"] is True
    assert body["email"] == "new.hire@example.com"
    assert "temporary_password" not in body
    token = _login(client, "new.hire@example.com", "NewHirePass1!")
    me = client.get("/v1/organizations/org_a", headers=_auth(token))
    assert me.status_code == 200, me.text
    # member role: cannot add members
    denied = client.post(
        "/v1/tenants/t_a/members",
        headers=_auth(token),
        json={"email": "x@example.com", "role": "member"},
    )
    assert denied.status_code == 403, denied.text
    listing = client.get("/v1/tenants/t_a/members", headers=_auth(owner))
    emails = {m["email"] for m in listing.json()["items"]}
    assert "new.hire@example.com" in emails


def test_add_member_without_password_returns_temp_once(client):
    owner = _login(client)
    r = client.post(
        "/v1/tenants/t_a/members",
        headers=_auth(owner),
        json={"email": "temp@example.com", "role": "admin"},
    )
    assert r.status_code == 200, r.text
    temp = r.json()["temporary_password"]
    assert temp
    _login(client, "temp@example.com", temp)


def test_add_existing_user_and_duplicate(client):
    owner = _login(client, "owner@example.com")
    r = client.post(
        "/v1/tenants/t_a/members",
        headers=_auth(owner),
        json={"email": "other@example.com", "role": "member"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["created_user"] is False
    dup = client.post(
        "/v1/tenants/t_a/members",
        headers=_auth(owner),
        json={"email": "other@example.com", "role": "member"},
    )
    assert dup.status_code == 409, dup.text


def test_admin_cannot_grant_owner_and_bad_role(client):
    admin = _login(client, "admin@example.com")
    r = client.post(
        "/v1/tenants/t_a/members",
        headers=_auth(admin),
        json={"email": "boss@example.com", "role": "owner"},
    )
    assert r.status_code == 403, r.text
    bad = client.post(
        "/v1/tenants/t_a/members",
        headers=_auth(admin),
        json={"email": "bad@example.com", "role": "superuser"},
    )
    assert bad.status_code == 400, bad.text
    ok = client.post(
        "/v1/tenants/t_a/members",
        headers=_auth(admin),
        json={"email": "okay@example.com", "role": "member", "password": "OkayPass123!"},
    )
    assert ok.status_code == 200, ok.text


def test_member_cannot_add_member(client):
    member = _login(client, "member@example.com")
    r = client.post(
        "/v1/tenants/t_a/members",
        headers=_auth(member),
        json={"email": "z@example.com", "role": "member"},
    )
    assert r.status_code == 403, r.text


def test_tenant_detail_exposes_organization_id(client):
    owner = _login(client)
    r = client.get("/v1/tenants/t_a", headers=_auth(owner))
    assert r.status_code == 200, r.text
    assert r.json()["organization_id"] == "org_a"


def test_tenant_detail_exposes_organization_id(client):
    owner = _login(client)
    r = client.get("/v1/tenants/t_a", headers=_auth(owner))
    assert r.status_code == 200, r.text
    assert r.json()["organization_id"] == "org_a"
