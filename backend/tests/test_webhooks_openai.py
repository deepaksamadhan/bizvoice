from fastapi.testclient import TestClient

from app.config import clear_settings_cache, get_settings
from app.main import app

client = TestClient(app)


def test_realtime_webhook_test_event_without_signature_when_skipped(monkeypatch):
    monkeypatch.setenv("SKIP_SIGNATURE_VALIDATION", "true")
    clear_settings_cache()

    response = client.post(
        "/webhooks/openai/realtime",
        json={"type": "realtime.call.incoming", "data": {}},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["accepted"] is False

    clear_settings_cache()


def test_realtime_webhook_skips_synthetic_call_id(monkeypatch):
    monkeypatch.setenv("SKIP_SIGNATURE_VALIDATION", "true")
    clear_settings_cache()

    response = client.post(
        "/webhooks/openai/realtime",
        json={"type": "realtime.call.incoming", "data": {"call_id": "rtc_u0_abc123"}},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["accepted"] is False
    assert body["reason"] == "synthetic_test_call_id"

    clear_settings_cache()


def test_realtime_webhook_schedules_accept_when_call_id_present(monkeypatch):
    monkeypatch.setenv("SKIP_SIGNATURE_VALIDATION", "true")
    clear_settings_cache()

    async def _noop(call_id: str, event=None):
        return None

    monkeypatch.setattr("app.api.webhooks_openai.handle_incoming_call", _noop)

    response = client.post(
        "/webhooks/openai/realtime",
        json={"type": "realtime.call.incoming", "data": {"call_id": "rtc_01Jrealcall9xyz"}},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["accepted"] is True
    assert body["call_id"] == "rtc_01Jrealcall9xyz"

    clear_settings_cache()


def test_settings_still_load():
    clear_settings_cache()
    settings = get_settings()
    assert settings.app_name == "BizVoice"
