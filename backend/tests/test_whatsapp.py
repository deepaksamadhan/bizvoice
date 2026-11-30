from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from fastapi.testclient import TestClient

from app.auth.deps import AuthContext, get_auth_context
from app.config import clear_settings_cache
from app.deps import get_db
from app.integrations.whatsapp_client import WhatsAppConfigError
from app.integrations.whatsapp_credentials import TenantWhatsAppCredentials
from app.main import app

client = TestClient(app)


def _override_auth():
    return AuthContext(
        user_id=uuid4(),
        tenant_id="t_test",
        role="owner",
        principal="user",
    )


def _mock_db_session():
    db = MagicMock()
    account = MagicMock()
    account.display_phone_number = "918065354620"
    tenant = MagicMock()
    tenant.status = "active"
    tenant.whatsapp_enabled = True

    async def _get(model, _id):
        name = getattr(model, "__name__", "")
        if name == "Tenant":
            return tenant
        return account

    db.get = AsyncMock(side_effect=_get)
    db.add = MagicMock()
    db.commit = AsyncMock()
    db.refresh = AsyncMock()
    return db


async def _override_db():
    yield _mock_db_session()


def _install_overrides():
    app.dependency_overrides[get_auth_context] = _override_auth
    app.dependency_overrides[get_db] = _override_db


def _clear_overrides():
    app.dependency_overrides.pop(get_auth_context, None)
    app.dependency_overrides.pop(get_db, None)


def _fake_creds(**kwargs):
    base = dict(
        account_id=uuid4(),
        phone_number_id="1393682180505778",
        access_token="test-token",
        source="account",
    )
    base.update(kwargs)
    return TenantWhatsAppCredentials(**base)


def test_send_template_message_success(monkeypatch):
    monkeypatch.setenv("WHATSAPP_GRAPH_VERSION", "v25.0")
    clear_settings_cache()

    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.content = b'{"messages":[{"id":"wamid.test"}]}'
    mock_response.json.return_value = {"messages": [{"id": "wamid.test"}]}

    mock_client = AsyncMock()
    mock_client.__aenter__.return_value = mock_client
    mock_client.__aexit__.return_value = None
    mock_client.post = AsyncMock(return_value=mock_response)

    async def _resolve(*_a, **_k):
        return _fake_creds()

    async def _allow_perm(*_a, **_k):
        return None

    conversation = MagicMock()
    conversation.id = uuid4()

    async def _get_or_create(*_a, **_k):
        return conversation

    _install_overrides()
    try:
        with (
            patch(
                "app.api.whatsapp.require_permission",
                new=_allow_perm,
            ),
            patch(
                "app.api.whatsapp.resolve_tenant_whatsapp_credentials",
                new=_resolve,
            ),
            patch(
                "app.api.whatsapp.get_or_create_conversation",
                new=_get_or_create,
            ),
            patch(
                "app.integrations.whatsapp_client.httpx.AsyncClient",
                return_value=mock_client,
            ),
        ):
            response = client.post(
                "/v1/whatsapp/messages",
                json={
                    "type": "template",
                    "to": "916307363671",
                    "template_name": "hello_world",
                    "language_code": "en_US",
                },
            )
    finally:
        _clear_overrides()

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["ok"] is True
    assert body["tenant_id"] == "t_test"
    assert body["conversation_id"] == str(conversation.id)
    assert body["result"]["messages"][0]["id"] == "wamid.test"

    call_args = mock_client.post.call_args
    assert "1393682180505778/messages" in call_args.args[0]
    assert call_args.kwargs["json"]["type"] == "template"
    assert call_args.kwargs["json"]["template"]["name"] == "hello_world"

    clear_settings_cache()


def test_send_requires_credentials():
    async def _resolve(*_a, **_k):
        raise WhatsAppConfigError("No active WhatsApp account for tenant 't_test'")

    async def _allow_perm(*_a, **_k):
        return None

    _install_overrides()
    try:
        with (
            patch("app.api.whatsapp.require_permission", new=_allow_perm),
            patch(
                "app.api.whatsapp.resolve_tenant_whatsapp_credentials",
                new=_resolve,
            ),
        ):
            response = client.post(
                "/v1/whatsapp/messages",
                json={
                    "type": "template",
                    "to": "916307363671",
                    "template_name": "hello_world",
                },
            )
    finally:
        _clear_overrides()

    assert response.status_code == 503


def test_send_unauthenticated_401():
    response = client.post(
        "/v1/whatsapp/messages",
        json={
            "type": "template",
            "to": "916307363671",
            "template_name": "hello_world",
        },
    )
    assert response.status_code == 401
