"""Phase-2 tenant/conversation routes now require JWT (M2.3)."""

from fastapi.testclient import TestClient

from app.config import clear_settings_cache
from app.main import app


def test_list_tenants_requires_auth():
    clear_settings_cache()
    with TestClient(app) as client:
        assert client.get("/v1/tenants").status_code == 401


def test_list_conversations_requires_auth():
    clear_settings_cache()
    with TestClient(app) as client:
        assert client.get("/v1/conversations").status_code == 401


def test_list_conversations_missing_tenant_header_still_needs_auth_first():
    """Without JWT, selection header is irrelevant — 401."""
    clear_settings_cache()
    with TestClient(app) as client:
        response = client.get(
            "/v1/conversations",
            headers={"X-BizVoice-Tenant": "t_local"},
        )
    assert response.status_code == 401


def test_whatsapp_accounts_requires_auth():
    clear_settings_cache()
    with TestClient(app) as client:
        assert client.get("/v1/tenants/t_local/whatsapp-accounts").status_code == 401
