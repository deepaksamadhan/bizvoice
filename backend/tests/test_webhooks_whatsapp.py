from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app.config import Settings, clear_settings_cache
from app.main import app

client = TestClient(app)


SAMPLE_INBOUND = {
    "object": "whatsapp_business_account",
    "entry": [
        {
            "id": "1460033722139815",
            "changes": [
                {
                    "field": "messages",
                    "value": {
                        "messaging_product": "whatsapp",
                        "metadata": {
                            "display_phone_number": "918065354620",
                            "phone_number_id": "1393682180505778",
                        },
                        "contacts": [
                            {
                                "profile": {"name": "Test User"},
                                "wa_id": "916307363671",
                            }
                        ],
                        "messages": [
                            {
                                "from": "916307363671",
                                "id": "wamid.test.inbound.001",
                                "timestamp": "1749416383",
                                "type": "text",
                                "text": {"body": "Hello BizChat"},
                            }
                        ],
                    },
                }
            ],
        }
    ],
}


def test_whatsapp_verify_challenge(monkeypatch):
    monkeypatch.setenv("WHATSAPP_VERIFY_TOKEN", "bizvoice_wa_verify")
    clear_settings_cache()

    response = client.get(
        "/webhooks/whatsapp",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": "bizvoice_wa_verify",
            "hub.challenge": "12345",
        },
    )
    assert response.status_code == 200
    assert response.text == "12345"
    clear_settings_cache()


def test_whatsapp_verify_rejects_bad_token(monkeypatch):
    monkeypatch.setenv("WHATSAPP_VERIFY_TOKEN", "bizvoice_wa_verify")
    clear_settings_cache()

    response = client.get(
        "/webhooks/whatsapp",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": "wrong",
            "hub.challenge": "12345",
        },
    )
    assert response.status_code == 403
    clear_settings_cache()


def test_whatsapp_inbound_parses_and_acks(monkeypatch):
    # Explicit development skip — production requires WHATSAPP_APP_SECRET (M2.5).
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        app_env="development",
        whatsapp_app_secret="",
        whatsapp_skip_signature_validation=True,
        whatsapp_auto_reply=False,
        whatsapp_verify_token="bizvoice_wa_verify",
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
    body = response.json()
    assert body["ok"] is True
    assert body["inbound_count"] == 1
