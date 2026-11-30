"""Voxtral realtime TTS over Mistral WebSocket → PCM for Vobiz playAudio."""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import struct
from collections.abc import AsyncIterator
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import websockets
from websockets.exceptions import InvalidStatus

from app.config import Settings
from app.voice.cascade.openai_pipeline import clamp_spoken

logger = logging.getLogger(__name__)


def _tts_key(settings: Settings) -> str:
    return (
        (getattr(settings, "voxtral_tts_api_key", None) or "").strip()
        or (getattr(settings, "mistral_api_key", None) or "").strip()
    )


def _ws_url(settings: Settings) -> str:
    raw = (getattr(settings, "voxtral_tts_base_url", None) or "").strip()
    model = (
        getattr(settings, "voxtral_tts_model", None) or "voxtral-mini-tts-3-0"
    ).strip()
    if not raw:
        raw = "wss://api.mistral.ai/v1/audio/speech/realtime"
    if raw.startswith("https://"):
        raw = "wss://" + raw[len("https://") :]
    elif raw.startswith("http://"):
        raw = "ws://" + raw[len("http://") :]
    parsed = urlparse(raw)
    q = dict(parse_qsl(parsed.query, keep_blank_values=True))
    q.setdefault("model", model)
    return urlunparse(parsed._replace(query=urlencode(q)))


def _pcm_sample_rate(settings: Settings) -> int:
    return int(
        getattr(settings, "voxtral_tts_sample_rate", None)
        or getattr(settings, "economy_ws_tts_sample_rate", None)
        or 24000
    )


def strip_wav_to_pcm(data: bytes) -> tuple[bytes, int | None]:
    """If ``data`` is RIFF/WAVE, return PCM payload + sample rate; else unchanged."""
    if len(data) < 44 or data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        return data, None
    rate: int | None = None
    offset = 12
    pcm = b""
    while offset + 8 <= len(data):
        chunk_id = data[offset : offset + 4]
        chunk_size = struct.unpack_from("<I", data, offset + 4)[0]
        data_start = offset + 8
        data_end = data_start + chunk_size
        if chunk_id == b"fmt " and chunk_size >= 16:
            rate = struct.unpack_from("<I", data, data_start + 4)[0]
        elif chunk_id == b"data":
            pcm = data[data_start:data_end]
            break
        offset = data_end + (chunk_size % 2)
    return (pcm or data), rate


def _raise_billing_if_402(exc: BaseException) -> None:
    msg = str(exc)
    if "402" in msg or (
        isinstance(exc, InvalidStatus) and getattr(exc, "response", None) is not None
        and getattr(exc.response, "status_code", None) == 402
    ):
        raise RuntimeError(
            "Mistral Voxtral TTS rejected the connection with HTTP 402 "
            "(Payment Required). This is a Mistral billing issue, not BizVoice. "
            "In Mistral Admin → Subscriptions → Billing: add credits, enable "
            "pay-as-you-go, fix a failed invoice, or raise the spending limit. "
            "See https://docs.mistral.ai/resources/error-glossary"
        ) from exc


async def synthesize_speech_voxtral(
    settings: Settings,
    text: str,
) -> tuple[bytes, int]:
    """Return full PCM16 + sample rate for one spoken turn."""
    chunks: list[bytes] = []
    async for piece in synthesize_speech_stream_voxtral(settings, text):
        chunks.append(piece)
    pcm = b"".join(chunks)
    return pcm, _pcm_sample_rate(settings)


async def synthesize_speech_stream_voxtral(
    settings: Settings,
    text: str,
) -> AsyncIterator[bytes]:
    """
    Stream PCM16 chunks from Voxtral realtime TTS.

    Uses response_format=pcm so deltas are raw audio (no WAV headers per chunk).
    """
    spoken = clamp_spoken(text or "", max_words=40, first_sentence=False)
    if not spoken:
        return
    key = _tts_key(settings)
    if not key:
        raise ValueError("VOXTRAL_TTS_API_KEY or MISTRAL_API_KEY required")
    url = _ws_url(settings)
    model = (
        getattr(settings, "voxtral_tts_model", None) or "voxtral-mini-tts-3-0"
    ).strip()
    voice = (getattr(settings, "voxtral_tts_voice", None) or "voice_447").strip()
    headers = {"Authorization": f"Bearer {key}"}
    sample_rate = _pcm_sample_rate(settings)

    logger.info(
        "Cascade Voxtral TTS stream start model=%s chars=%s voice=%s",
        model,
        len(spoken),
        voice,
    )
    total = 0
    try:
        async with websockets.connect(
            url,
            additional_headers=headers,
            open_timeout=15,
            close_timeout=5,
            max_size=16 * 1024 * 1024,
        ) as ws:
            created = json.loads(await asyncio.wait_for(ws.recv(), timeout=15))
            if created.get("type") == "error":
                raise RuntimeError(
                    (created.get("error") or {}).get("message") or "TTS session error"
                )

            await ws.send(
                json.dumps(
                    {
                        "type": "session.update",
                        "session": {
                            "voice": voice,
                            "streaming_mode": "responsive",
                            "response_format": "pcm",
                        },
                    }
                )
            )
            while True:
                msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=15))
                et = msg.get("type")
                if et == "session.updated":
                    break
                if et == "error":
                    raise RuntimeError(
                        (msg.get("error") or {}).get("message") or "TTS update error"
                    )
                if et == "session.created":
                    continue

            await ws.send(json.dumps({"type": "input_text.append", "text": spoken}))
            await ws.send(json.dumps({"type": "input_text.end"}))

            while True:
                raw = await asyncio.wait_for(ws.recv(), timeout=60)
                event: dict[str, Any] = json.loads(raw)
                et = event.get("type")
                if et == "speech.audio.delta":
                    b64 = event.get("audio_data") or event.get("audio") or ""
                    if not b64:
                        continue
                    chunk = base64.b64decode(b64)
                    if chunk[:4] == b"RIFF":
                        chunk, rate = strip_wav_to_pcm(chunk)
                        if rate:
                            sample_rate = rate
                    if chunk:
                        total += len(chunk)
                        yield chunk
                elif et == "speech.audio.done":
                    break
                elif et == "error":
                    raise RuntimeError(
                        (event.get("error") or {}).get("message") or "TTS stream error"
                    )
    except Exception as exc:
        _raise_billing_if_402(exc)
        raise

    logger.info(
        "Cascade Voxtral TTS stream done bytes=%s rate=%s", total, sample_rate
    )
