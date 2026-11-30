"""Economy A/B provider routing (mocked; no live Sarvam/DeepSeek calls)."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from app.config import Settings
from app.voice.cascade.providers.pipeline import (
    chat_reply_for_engine,
    transcribe_for_engine,
)
from app.voice.cascade.providers.voxtral_tts import strip_wav_to_pcm
from app.voice.engines import ENGINE_ECONOMY, ENGINE_ECONOMY_A, ENGINE_ECONOMY_B


def test_strip_wav_to_pcm_extracts_payload() -> None:
    # Minimal WAV: 8 zero samples at 8 kHz mono s16le
    import struct

    pcm = b"\x00\x00" * 8
    header = b"RIFF" + struct.pack("<I", 36 + len(pcm)) + b"WAVEfmt "
    header += struct.pack("<IHHIIHH", 16, 1, 1, 8000, 16000, 2, 16)
    header += b"data" + struct.pack("<I", len(pcm))
    out, rate = strip_wav_to_pcm(header + pcm)
    assert out == pcm
    assert rate == 8000


@pytest.mark.asyncio
async def test_transcribe_routes_economy_a_to_sarvam() -> None:
    settings = Settings()
    with patch(
        "app.voice.cascade.providers.pipeline.transcribe_pcm_sarvam",
        new_callable=AsyncMock,
        return_value="Hindi",
    ) as mock_s:
        with patch(
            "app.voice.cascade.providers.pipeline.openai_transcribe",
            new_callable=AsyncMock,
            return_value="OpenAI",
        ) as mock_o:
            text = await transcribe_for_engine(
                settings, ENGINE_ECONOMY_A, b"\x00\x00", sample_rate=8000
            )
            assert text == "Hindi"
            mock_s.assert_awaited_once()
            mock_o.assert_not_awaited()


@pytest.mark.asyncio
async def test_transcribe_routes_openai_economy_to_openai() -> None:
    settings = Settings()
    with patch(
        "app.voice.cascade.providers.pipeline.transcribe_pcm_sarvam",
        new_callable=AsyncMock,
        return_value="Sarvam",
    ) as mock_s:
        with patch(
            "app.voice.cascade.providers.pipeline.openai_transcribe",
            new_callable=AsyncMock,
            return_value="OpenAI",
        ) as mock_o:
            text = await transcribe_for_engine(
                settings, ENGINE_ECONOMY, b"\x00\x00", sample_rate=8000
            )
            assert text == "OpenAI"
            mock_o.assert_awaited_once()
            mock_s.assert_not_awaited()


@pytest.mark.asyncio
async def test_chat_routes_a_sarvam_b_deepseek() -> None:
    settings = Settings()
    with patch(
        "app.voice.cascade.providers.pipeline.chat_reply_sarvam",
        new_callable=AsyncMock,
        return_value="Namaste",
    ) as mock_s:
        with patch(
            "app.voice.cascade.providers.pipeline.chat_reply_deepseek",
            new_callable=AsyncMock,
            return_value="Hello",
        ) as mock_d:
            a = await chat_reply_for_engine(
                settings,
                ENGINE_ECONOMY_A,
                instructions="x",
                history=[],
                user_text="hi",
            )
            b = await chat_reply_for_engine(
                settings,
                ENGINE_ECONOMY_B,
                instructions="x",
                history=[],
                user_text="hi",
            )
            assert a == "Namaste"
            assert b == "Hello"
            mock_s.assert_awaited_once()
            mock_d.assert_awaited_once()
