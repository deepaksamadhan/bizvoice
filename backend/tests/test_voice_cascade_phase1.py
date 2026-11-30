"""D3 Phase 1 — Stream answer XML + playAudio helpers (no live Vobiz)."""

from __future__ import annotations

import base64
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app
from app.voice.cascade.audio import (
    chunk_pcm,
    generate_phase1_greeting_pcm,
    play_audio_event,
)
from app.voice.cascade.xml import build_stream_answer_xml, http_to_ws_url


def test_http_to_ws_url() -> None:
    assert http_to_ws_url("https://ex.ngrok-free.app") == "wss://ex.ngrok-free.app"
    assert http_to_ws_url("http://localhost:8000") == "ws://localhost:8000"
    assert http_to_ws_url("wss://already") == "wss://already"


def test_build_stream_answer_xml_contains_bidirectional_stream() -> None:
    xml = build_stream_answer_xml(
        public_base_url="https://ex.ngrok-free.app",
        call_uuid="call-abc",
        voice_call_id="11111111-1111-1111-1111-111111111111",
        from_e164="919876543210",
        to_e164="918064264485",
    )
    assert 'bidirectional="true"' in xml
    assert 'keepCallAlive="true"' in xml
    assert "wss://ex.ngrok-free.app/ws/voice/cascade?" in xml
    assert "call_uuid=call-abc" in xml
    assert "vcid=11111111-1111-1111-1111-111111111111" in xml
    assert "statusCallbackUrl=" in xml
    assert "/webhooks/vobiz/stream-status" in xml
    assert "<Record" in xml
    assert 'recordSession="true"' in xml
    assert 'redirect="false"' in xml
    assert 'callbackUrl="https://ex.ngrok-free.app/webhooks/vobiz"' in xml
    assert xml.index("<Record") < xml.index("<Stream")
    assert "<Hangup" not in xml


def test_greeting_pcm_and_play_audio_chunks() -> None:
    pcm = generate_phase1_greeting_pcm(sample_rate=8000)
    assert len(pcm) > 800  # > 50ms at 8kHz L16
    assert len(pcm) % 2 == 0
    chunks = list(chunk_pcm(pcm, sample_rate=8000, chunk_ms=20))
    assert len(chunks) >= 2
    evt = play_audio_event(stream_id="stream-1", pcm_chunk=chunks[0], sample_rate=8000)
    assert evt["event"] == "playAudio"
    assert evt["streamId"] == "stream-1"
    assert evt["media"]["contentType"] == "audio/x-l16"
    assert evt["media"]["sampleRate"] == 8000
    raw = base64.b64decode(evt["media"]["payload"])
    assert raw == chunks[0]


def test_answer_webhook_returns_stream_xml() -> None:
    vcid = uuid4()

    async def _fake_resolve(_settings, *, to_e164=None):
        return "t_local", None

    async def _fake_create(**_kwargs):
        return vcid

    with (
        patch(
            "app.api.webhooks_vobiz_answer.resolve_voice_tenant",
            new=AsyncMock(side_effect=_fake_resolve),
        ),
        patch(
            "app.api.webhooks_vobiz_answer.create_inbound_call",
            new=AsyncMock(side_effect=_fake_create),
        ),
        patch(
            "app.api.webhooks_vobiz_answer.get_settings",
        ) as gs,
    ):
        settings = gs.return_value
        settings.public_base_url = "https://ex.ngrok-free.app"
        settings.voice_cascade_content_type = "audio/x-l16;rate=8000"
        settings.default_tenant_id = "t_local"

        with TestClient(app, raise_server_exceptions=True) as client:
            resp = client.post(
                "/webhooks/vobiz/answer",
                data={
                    "CallUUID": "vobiz-uuid-1",
                    "From": "919876543210",
                    "To": "918064264485",
                    "Direction": "inbound",
                },
            )
    assert resp.status_code == 200
    assert "application/xml" in resp.headers.get("content-type", "")
    body = resp.text
    assert "<Stream" in body
    assert 'bidirectional="true"' in body
    assert "wss://ex.ngrok-free.app/ws/voice/cascade" in body
    assert "vobiz-uuid-1" in body
    assert str(vcid) in body


def test_stream_status_ok() -> None:
    with TestClient(app, raise_server_exceptions=True) as client:
        resp = client.post(
            "/webhooks/vobiz/stream-status",
            data={
                "Event": "StartStream",
                "CallUUID": "c1",
                "StreamID": "s1",
            },
        )
    assert resp.status_code == 200
    assert resp.json().get("ok") == "true"
