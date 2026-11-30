"""Voxtral realtime ASR over Mistral WebSocket (utterance-at-a-time)."""

from __future__ import annotations

import asyncio
import base64
import json
import logging
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import websockets
from websockets.exceptions import InvalidStatus

from app.config import Settings

logger = logging.getLogger(__name__)


def _asr_key(settings: Settings) -> str:
    return (
        (getattr(settings, "voxtral_asr_api_key", None) or "").strip()
        or (getattr(settings, "mistral_api_key", None) or "").strip()
    )


def _ws_url(settings: Settings) -> str:
    raw = (getattr(settings, "voxtral_asr_base_url", None) or "").strip()
    model = (
        getattr(settings, "voxtral_asr_model", None) or "voxtral-mini-transcribe-realtime-3"
    ).strip()
    if not raw:
        raw = "wss://api.mistral.ai/v1/audio/transcriptions/realtime"
    if raw.startswith("https://"):
        raw = "wss://" + raw[len("https://") :]
    elif raw.startswith("http://"):
        raw = "ws://" + raw[len("http://") :]
    parsed = urlparse(raw)
    q = dict(parse_qsl(parsed.query, keep_blank_values=True))
    q.setdefault("model", model)
    return urlunparse(parsed._replace(query=urlencode(q)))


def _raise_billing_if_402(exc: BaseException) -> None:
    msg = str(exc)
    if "402" in msg or (
        isinstance(exc, InvalidStatus)
        and getattr(exc, "response", None) is not None
        and getattr(exc.response, "status_code", None) == 402
    ):
        raise RuntimeError(
            "Mistral Voxtral ASR rejected the connection with HTTP 402 "
            "(Payment Required). Check Mistral Admin → Billing: credits, "
            "pay-as-you-go, failed invoice, or spending limit."
        ) from exc


async def transcribe_pcm_voxtral(
    settings: Settings,
    pcm: bytes,
    *,
    sample_rate: int,
) -> str:
    """
    Open a short realtime ASR session, push one utterance, return final text.

    Protocol: session.created → session.update → input_audio.append* →
    input_audio.end → transcription.done
    """
    key = _asr_key(settings)
    if not key:
        raise ValueError("VOXTRAL_ASR_API_KEY or MISTRAL_API_KEY required")
    if not pcm:
        return ""
    url = _ws_url(settings)
    model = (
        getattr(settings, "voxtral_asr_model", None) or "voxtral-mini-transcribe-realtime-3"
    ).strip()
    headers = {"Authorization": f"Bearer {key}"}
    chunk_bytes = max(2, int(sample_rate * 0.1) * 2)  # ~100ms mono s16le
    text_parts: list[str] = []
    final_text = ""

    try:
        async with websockets.connect(
            url,
            additional_headers=headers,
            open_timeout=15,
            close_timeout=5,
            max_size=8 * 1024 * 1024,
        ) as ws:
            created = json.loads(await asyncio.wait_for(ws.recv(), timeout=15))
            if created.get("type") == "error":
                raise RuntimeError(
                    (created.get("error") or {}).get("message") or "ASR session error"
                )
            if created.get("type") != "session.created":
                logger.warning(
                    "Voxtral ASR unexpected first event=%s", created.get("type")
                )

            await ws.send(
                json.dumps(
                    {
                        "type": "session.update",
                        "session": {
                            "audio_format": {
                                "encoding": "pcm_s16le",
                                "sample_rate": int(sample_rate),
                            },
                            "target_streaming_delay_ms": 240,
                            "context_bias": [
                                "Hindi",
                                "English",
                                "Hinglish",
                                "Haan",
                                "Ji",
                                "Namaste",
                                "Priya",
                            ],
                        },
                    }
                )
            )

            for i in range(0, len(pcm), chunk_bytes):
                chunk = pcm[i : i + chunk_bytes]
                await ws.send(
                    json.dumps(
                        {
                            "type": "input_audio.append",
                            "audio": base64.b64encode(chunk).decode("ascii"),
                        }
                    )
                )
            await ws.send(json.dumps({"type": "input_audio.end"}))

            while True:
                raw = await asyncio.wait_for(ws.recv(), timeout=45)
                event: dict[str, Any] = json.loads(raw)
                et = event.get("type")
                if et == "transcription.text.delta":
                    piece = str(event.get("text") or "")
                    if piece:
                        text_parts.append(piece)
                elif et == "transcription.done":
                    final_text = str(event.get("text") or "").strip()
                    break
                elif et == "error":
                    msg = (event.get("error") or {}).get("message") or str(event)
                    raise RuntimeError(f"Voxtral ASR error: {msg}")
                elif et in {"session.updated", "session.created"}:
                    continue
    except Exception as exc:
        _raise_billing_if_402(exc)
        raise

    text = (final_text or "".join(text_parts)).strip()
    logger.info(
        "Cascade Voxtral ASR model=%s chars=%s text=%s",
        model,
        len(text),
        text[:80],
    )
    return text
