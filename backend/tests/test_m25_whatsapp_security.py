"""M2.5 Secure WhatsApp: signatures, credential scoping, kill switch, RBAC deny."""

from __future__ import annotations

import hashlib
import hmac
import json
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.auth.deps import AuthContext, get_auth_context
from app.config import Settings, clear_settings_cache
from app.deps import get_db
from app.integrations.whatsapp_credentials import resolve_tenant_whatsapp_credentials
from app.integrations.whatsapp_client import WhatsAppConfigError
from app.integrations.whatsapp_redact import public_send_result, redact_secrets
from app.main import app
from tests.m1_disposable import (
    DB_0004_KEYS,
    alembic,
    async_url,
    live_bizvoice_untouched,
    recreate_disposable_db,
)
from app.db.disposable_guard import validate_disposable_db_name
from app.db.models import Tenant, WhatsAppAccount

client = TestClient(app)

SAMPLE_INBOUND = {
    "object": "whatsapp_business_account",
    "entry": [
        {
            "id": "1",
            "changes": [
                {
                    "field": "messages",
                    "value": {
                        "metadata": {
                            "display_phone_number": "918065354620",
                            "phone_number_id": "1393682180505778",
                        },
                        "contacts": [{"profile": {"name": "T"}, "wa_id": "916307363671"}],
                        "messages": [
                            {
                                "from": "916307363671",
                                "id": "wamid.m25.sig.001",
                                "timestamp": "1",
                                "type": "text",
                                "text": {"body": "hi"},
                            }
                        ],
                    },
                }
            ],
        }
    ],
}


def _sign(secret: str, body: bytes) -> str:
    digest = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def test_redact_secrets_strips_bearer_and_tokens():
    raw = 'Bearer EAABverysecrettoken123 {"access_token":"abcXYZ"}'
    out = redact_secrets(raw)
    assert "EAABverysecrettoken123" not in out
    assert "abcXYZ" not in out
    assert "[REDACTED]" in out


def test_public_send_result_keeps_message_ids_only():
    result = public_send_result(
        {
            "messaging_product": "whatsapp",
            "messages": [{"id": "wamid.x", "message_status": "accepted"}],
            "contacts": [{"input": "91", "wa_id": "91"}],
            "extra_secret": "nope",
        }
    )
    assert result["messages"] == [{"id": "wamid.x"}]
    assert "extra_secret" not in result


def test_webhook_rejects_when_secret_missing(monkeypatch):
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        app_env="production",
        whatsapp_app_secret="",
        whatsapp_skip_signature_validation=False,
    )
    monkeypatch.setattr("app.api.webhooks_whatsapp.get_settings", lambda: settings)
    response = client.post("/webhooks/whatsapp", json=SAMPLE_INBOUND)
    assert response.status_code == 503


def test_webhook_rejects_bad_signature(monkeypatch):
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        app_env="production",
        whatsapp_app_secret="meta-app-secret-m25",
        whatsapp_skip_signature_validation=False,
    )
    monkeypatch.setattr("app.api.webhooks_whatsapp.get_settings", lambda: settings)
    response = client.post(
        "/webhooks/whatsapp",
        json=SAMPLE_INBOUND,
        headers={"X-Hub-Signature-256": "sha256=deadbeef"},
    )
    assert response.status_code == 403


def test_webhook_accepts_valid_signature(monkeypatch):
    secret = "meta-app-secret-m25"
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        app_env="production",
        whatsapp_app_secret=secret,
        whatsapp_skip_signature_validation=False,
        whatsapp_auto_reply=False,
    )
    monkeypatch.setattr("app.api.webhooks_whatsapp.get_settings", lambda: settings)
    body = json.dumps(SAMPLE_INBOUND).encode("utf-8")

    async def _noop(item, settings):
        return None

    with patch(
        "app.api.webhooks_whatsapp._process_inbound_message",
        new=AsyncMock(side_effect=_noop),
    ):
        response = client.post(
            "/webhooks/whatsapp",
            content=body,
            headers={
                "Content-Type": "application/json",
                "X-Hub-Signature-256": _sign(secret, body),
            },
        )
    assert response.status_code == 200
    assert response.json()["inbound_count"] == 1


def test_webhook_dev_skip_allows_unsigned(monkeypatch):
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        app_env="development",
        whatsapp_app_secret="",
        whatsapp_skip_signature_validation=True,
        whatsapp_auto_reply=False,
    )
    monkeypatch.setattr("app.api.webhooks_whatsapp.get_settings", lambda: settings)

    async def _noop(item, settings):
        return None

    with patch(
        "app.api.webhooks_whatsapp._process_inbound_message",
        new=AsyncMock(side_effect=_noop),
    ):
        response = client.post("/webhooks/whatsapp", json=SAMPLE_INBOUND)
    assert response.status_code == 200


@pytest.fixture(scope="module", autouse=True)
def _live_untouched():
    live_bizvoice_untouched()
    yield
    live_bizvoice_untouched()


@pytest.fixture(scope="module")
def creds_db():
    validate_disposable_db_name(DB_0004_KEYS, allow_live=False)
    recreate_disposable_db(DB_0004_KEYS)
    alembic("upgrade", "head", db_name=DB_0004_KEYS)
    return DB_0004_KEYS


@pytest.mark.asyncio
async def test_env_token_fallback_only_for_default_tenant(creds_db):
    eng = create_async_engine(async_url(creds_db), pool_pre_ping=True)
    Session = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        default_tenant_id="t_default",
        whatsapp_access_token="env-shared-token",
    )
    try:
        async with Session() as session:
            session.add_all(
                [
                    Tenant(
                        id="t_default",
                        name="Default",
                        status="active",
                        voice_enabled=True,
                        whatsapp_enabled=True,
                    ),
                    Tenant(
                        id="t_other",
                        name="Other",
                        status="active",
                        voice_enabled=True,
                        whatsapp_enabled=True,
                    ),
                ]
            )
            await session.flush()
            session.add_all(
                [
                    WhatsAppAccount(
                        tenant_id="t_default",
                        phone_number_id="phone_default",
                        access_token=None,
                        is_active=True,
                    ),
                    WhatsAppAccount(
                        tenant_id="t_other",
                        phone_number_id="phone_other",
                        access_token=None,
                        is_active=True,
                    ),
                ]
            )
            await session.commit()

            ok = await resolve_tenant_whatsapp_credentials(
                session, tenant_id="t_default", settings=settings
            )
            assert ok.source == "account+env_token"
            assert ok.access_token == "env-shared-token"

            with pytest.raises(WhatsAppConfigError):
                await resolve_tenant_whatsapp_credentials(
                    session, tenant_id="t_other", settings=settings
                )
    finally:
        await eng.dispose()


def test_send_denied_when_whatsapp_disabled():
    async def _auth():
        return AuthContext(
            user_id=uuid4(),
            tenant_id="t_off",
            role="owner",
            principal="user",
        )

    tenant = MagicMock()
    tenant.status = "active"
    tenant.whatsapp_enabled = False

    db = MagicMock()
    db.get = AsyncMock(return_value=tenant)

    async def _override_db():
        yield db

    async def _allow(*_a, **_k):
        return None

    app.dependency_overrides[get_auth_context] = _auth
    app.dependency_overrides[get_db] = _override_db
    try:
        with patch("app.api.whatsapp.require_permission", new=_allow):
            response = client.post(
                "/v1/whatsapp/messages",
                json={
                    "type": "template",
                    "to": "916307363671",
                    "template_name": "hello_world",
                },
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 403
    assert "disabled" in response.json()["detail"].lower()


def test_send_rbac_permission_denied_propagates():
    async def _auth():
        return AuthContext(
            user_id=uuid4(),
            tenant_id="t_test",
            role="member",
            principal="user",
        )

    async def _deny(*_a, **_k):
        raise HTTPException(status_code=403, detail="Missing permission: whatsapp.send")

    async def _override_db():
        yield MagicMock()

    app.dependency_overrides[get_auth_context] = _auth
    app.dependency_overrides[get_db] = _override_db
    try:
        with patch("app.api.whatsapp.require_permission", new=_deny):
            response = client.post(
                "/v1/whatsapp/messages",
                json={
                    "type": "template",
                    "to": "916307363671",
                    "template_name": "hello_world",
                },
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 403
