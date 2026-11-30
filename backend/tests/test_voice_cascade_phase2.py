"""D3 Phase 2 — VAD + audio helpers + pipeline wiring (mocked OpenAI)."""

from __future__ import annotations

import struct
from unittest.mock import AsyncMock, patch

import pytest

from app.config import Settings
from app.voice.cascade.audio import pcm16_rms, pcm16_to_wav, ulaw_to_pcm16
from app.voice.cascade.openai_pipeline import CASCADE_RUNTIME, chat_reply, clamp_spoken
from app.voice.cascade.vad import EnergyVad


def _tone_pcm(sample_rate: int = 8000, ms: int = 40, amp: int = 8000) -> bytes:
    n = sample_rate * ms // 1000
    return b"".join(struct.pack("<h", amp if (i // 4) % 2 == 0 else -amp) for i in range(n))


def _silence_pcm(sample_rate: int = 8000, ms: int = 40) -> bytes:
    n = sample_rate * ms // 1000
    return b"\x00\x00" * n


def test_pcm16_to_wav_header() -> None:
    pcm = _tone_pcm(ms=20)
    wav = pcm16_to_wav(pcm, sample_rate=8000)
    assert wav[:4] == b"RIFF"
    assert wav[8:12] == b"WAVE"
    assert wav[44:] == pcm


def test_pcm16_rms_silence_vs_tone() -> None:
    assert pcm16_rms(_silence_pcm()) < 1.0
    assert pcm16_rms(_tone_pcm()) > 1000


def test_ulaw_roundtrip_nonzero() -> None:
    # μ-law byte 0xFF is often near-zero; 0x00 is large negative peak in common tables
    pcm = ulaw_to_pcm16(bytes([0x00, 0xFF, 0x7F]))
    assert len(pcm) == 6
    assert pcm != b"\x00" * 6


def test_energy_vad_emits_utterance_after_silence() -> None:
    vad = EnergyVad(
        sample_rate=8000,
        silence_threshold=500,
        end_silence_ms=200,
        min_speech_ms=80,
        calibrate_ms=0,
    )
    vad._calibrated = True
    vad._effective_threshold = 500
    utt, _rms, _peak = vad.push(_tone_pcm(ms=100))
    assert utt is None  # speech starts
    out = None
    for _ in range(8):
        out, _, _ = vad.push(_silence_pcm(ms=40))
        if out is not None:
            break
    assert out is not None
    assert len(out) > 800  # > 50ms


def test_energy_vad_ignores_short_noise() -> None:
    vad = EnergyVad(
        sample_rate=8000,
        silence_threshold=500,
        end_silence_ms=120,
        min_speech_ms=300,
        calibrate_ms=0,
    )
    vad._calibrated = True
    vad._effective_threshold = 500
    vad.push(_tone_pcm(ms=40))  # too short
    out = None
    for _ in range(6):
        out, _, _ = vad.push(_silence_pcm(ms=40))
        if out is not None:
            break
    assert out is None


@pytest.mark.asyncio
async def test_chat_reply_builds_phone_messages() -> None:
    settings = Settings(
        openai_api_key="sk-test",
        openai_project_id="proj_test",
        openai_responses_model="gpt-4.1-mini",
    )
    fake_resp = AsyncMock()
    fake_resp.status_code = 200
    fake_resp.content = b'{"choices":[{"message":{"content":"Namaste!"}}]}'
    fake_resp.json = lambda: {
        "choices": [{"message": {"content": "Namaste!"}}]
    }
    fake_resp.raise_for_status = lambda: None

    captured: dict = {}

    async def _post(url, headers=None, json=None):
        captured["url"] = url
        captured["json"] = json
        return fake_resp

    client = AsyncMock()
    client.post = AsyncMock(side_effect=_post)
    client.is_closed = False

    with patch("app.voice.cascade.openai_pipeline._client", return_value=client):
        text = await chat_reply(
            settings,
            instructions="You are Priya.",
            history=[{"role": "assistant", "content": "Hello"}],
            user_text="Hindi please",
        )

    assert text == "Namaste!"
    assert captured["url"].endswith("/chat/completions")
    msgs = captured["json"]["messages"]
    assert msgs[0]["role"] == "system"
    assert "Priya" in msgs[0]["content"]
    assert "PHONE RUNTIME" in msgs[0]["content"]
    assert msgs[-1] == {"role": "user", "content": "Hindi please"}


def test_clamp_spoken_caps_words() -> None:
    long = " ".join(["word"] * 30) + "."
    out = clamp_spoken(long, max_words=12)
    assert len(out.split()) <= 12
    assert "PHONE RUNTIME" in CASCADE_RUNTIME or CASCADE_RUNTIME.startswith("PHONE")


def test_clamp_spoken_keeps_greeting_language_question() -> None:
    greeting = (
        "Namaste, main Priya bol rahi hoon. "
        "Aap Hindi mein baat karenge ya English mein?"
    )
    # Default first_sentence=True was chopping the language question (dead air).
    clipped = clamp_spoken(greeting, max_words=40)
    assert "Hindi" not in clipped
    full = clamp_spoken(greeting, max_words=40, first_sentence=False)
    assert "Hindi" in full and "English" in full


@pytest.mark.asyncio
async def test_chat_reply_runs_tool_then_speaks() -> None:
    settings = Settings(
        openai_api_key="sk-test",
        openai_project_id="proj_test",
        openai_responses_model="gpt-4.1-mini",
    )
    calls: list[dict] = []

    async def _post(url, headers=None, json=None):
        calls.append(json or {})
        fake = AsyncMock()
        fake.status_code = 200
        fake.raise_for_status = lambda: None
        if len(calls) == 1:
            fake.json = lambda: {
                "choices": [
                    {
                        "message": {
                            "content": None,
                            "tool_calls": [
                                {
                                    "id": "call_1",
                                    "type": "function",
                                    "function": {
                                        "name": "lookup_caller",
                                        "arguments": "{}",
                                    },
                                }
                            ],
                        }
                    }
                ]
            }
        else:
            fake.json = lambda: {
                "choices": [{"message": {"content": "Theek hai, Hindi mein."}}]
            }
        return fake

    executed: list[tuple[str, dict]] = []

    async def _exec(name: str, args: dict) -> dict:
        executed.append((name, args))
        return {"ok": True, "found": False}

    client = AsyncMock()
    client.post = AsyncMock(side_effect=_post)
    client.is_closed = False

    schemas = [
        {
            "type": "function",
            "name": "lookup_caller",
            "description": "Lookup",
            "parameters": {"type": "object", "properties": {}},
        }
    ]
    with patch("app.voice.cascade.openai_pipeline._client", return_value=client):
        text = await chat_reply(
            settings,
            instructions="You are Priya.",
            history=[],
            user_text="Hindi",
            tool_schemas=schemas,
            execute_tool=_exec,
        )

    assert text.startswith("Theek hai")
    assert executed == [("lookup_caller", {})]
    assert "tools" in calls[0]
    roles = [m.get("role") for m in calls[1]["messages"]]
    assert "tool" in roles
    assert roles[-1] == "user"  # speak-short nudge after tools
