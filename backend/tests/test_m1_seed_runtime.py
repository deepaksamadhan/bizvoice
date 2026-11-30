"""M1 Step 5: readiness + org-aware seed on disposable DB only.

Uses allowlisted ``bizvoice_m1_0005_seed``. Never touches ``bizvoice``.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import pytest_asyncio
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import Settings
from app.db.disposable_guard import validate_disposable_db_name
from app.db.models import Tenant, WhatsAppAccount
from app.db.seed import ORG_LOCAL_ID, seed_defaults
from app.db.session import DatabaseNotReadyError, check_db_ready, expected_alembic_head
from tests.m1_disposable import (
    DB_0005_SEED,
    alembic,
    async_url,
    live_bizvoice_untouched,
    recreate_disposable_db,
)


@pytest.fixture(scope="module", autouse=True)
def _live_untouched():
    live_bizvoice_untouched()
    yield
    live_bizvoice_untouched()


@pytest.fixture(scope="module")
def seed_db_name():
    assert DB_0005_SEED == "bizvoice_m1_0005_seed"
    validate_disposable_db_name(DB_0005_SEED, allow_live=False)
    return DB_0005_SEED


@pytest_asyncio.fixture
async def engine_at_head(seed_db_name):
    recreate_disposable_db(seed_db_name)
    alembic("upgrade", "head", db_name=seed_db_name)
    eng = create_async_engine(async_url(seed_db_name), pool_pre_ping=True)
    yield eng
    await eng.dispose()


@pytest_asyncio.fixture
async def session_factory(engine_at_head):
    return async_sessionmaker(
        engine_at_head, class_=AsyncSession, expire_on_commit=False
    )


def _settings(**kwargs) -> Settings:
    base = dict(
        _env_file=None,
        default_tenant_id="t_local",
        whatsapp_phone_number_id="seed_phone_0005",
        whatsapp_access_token="tok",
        whatsapp_verify_token="ver",
        whatsapp_app_secret="",
        ai_instructions="test prompt",
        ai_greeting="hi",
    )
    base.update(kwargs)
    return Settings(**base)  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_readiness_fails_without_alembic_version(seed_db_name):
    recreate_disposable_db(seed_db_name)
    eng = create_async_engine(async_url(seed_db_name), pool_pre_ping=True)
    try:
        with pytest.raises(DatabaseNotReadyError, match="alembic_version"):
            await check_db_ready(bind=eng)
    finally:
        await eng.dispose()


@pytest.mark.asyncio
async def test_readiness_fails_when_not_at_head(seed_db_name):
    recreate_disposable_db(seed_db_name)
    alembic("upgrade", "0001_baseline", db_name=seed_db_name)
    eng = create_async_engine(async_url(seed_db_name), pool_pre_ping=True)
    try:
        with pytest.raises(DatabaseNotReadyError, match="not at Alembic head"):
            await check_db_ready(bind=eng)
    finally:
        await eng.dispose()


@pytest.mark.asyncio
async def test_readiness_passes_at_head(engine_at_head):
    head = await check_db_ready(bind=engine_at_head)
    assert head == expected_alembic_head()
    assert head == "0027_whatsapp_bot_completion"


@pytest.mark.asyncio
async def test_seed_idempotent_org_and_tenant_link(session_factory):
    settings = _settings()
    await seed_defaults(settings, session_factory=session_factory)
    await seed_defaults(settings, session_factory=session_factory)

    async with session_factory() as session:
        n_orgs = await session.scalar(
            text("SELECT COUNT(*) FROM organizations WHERE id = 'org_local'")
        )
        assert int(n_orgs) == 1

        tenant = await session.get(Tenant, "t_local")
        assert tenant is not None
        linked = await session.scalar(
            text("SELECT organization_id FROM tenants WHERE id = 't_local'")
        )
        assert linked == ORG_LOCAL_ID

        n_accounts = await session.scalar(
            text(
                "SELECT COUNT(*) FROM whatsapp_accounts "
                "WHERE phone_number_id = 'seed_phone_0005'"
            )
        )
        assert int(n_accounts) == 1
        account = await session.scalar(
            select(WhatsAppAccount).where(
                WhatsAppAccount.phone_number_id == "seed_phone_0005"
            )
        )
        assert account is not None
        assert account.tenant_id == "t_local"


@pytest.mark.asyncio
async def test_seed_does_not_link_arbitrary_tenant(session_factory):
    """Other tenants must not receive org_local just because default is configured."""
    async with session_factory() as session:
        session.add(
            Tenant(
                id="t_other",
                name="Other",
                status="active",
                voice_enabled=True,
                whatsapp_enabled=True,
            )
        )
        await session.commit()

    await seed_defaults(_settings(), session_factory=session_factory)

    async with session_factory() as session:
        other_org = await session.scalar(
            text("SELECT organization_id FROM tenants WHERE id = 't_other'")
        )
        assert other_org is None
        local_org = await session.scalar(
            text("SELECT organization_id FROM tenants WHERE id = 't_local'")
        )
        assert local_org == ORG_LOCAL_ID
        assert await session.get(Tenant, "t_other") is not None
        assert await session.get(Tenant, "t_local") is not None


def test_no_create_all_in_app_session_module():
    src = Path(__file__).resolve().parents[1] / "app" / "db" / "session.py"
    text_src = src.read_text()
    assert "create_all" not in text_src
    assert "drop_all" not in text_src
    assert "ALTER TABLE" not in text_src
