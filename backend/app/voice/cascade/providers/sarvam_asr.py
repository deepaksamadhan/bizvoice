"""Sarvam Saaras ASR — utterance-at-a-time REST (WAV-wrapped PCM)."""

from __future__ import annotations

import logging
import time

from sarvamai import AsyncSarvamAI

from app.config import Settings
from app.voice.cascade.audio import pcm16_to_wav

logger = logging.getLogger(__name__)


def _api_key(settings: Settings) -> str:
    return (
        (getattr(settings, "sarvam_api_key", None) or "").strip()
        or (getattr(settings, "sarvam_ai_api_key", None) or "").strip()
    )


async def transcribe_pcm_sarvam(
    settings: Settings,
    pcm: bytes,
    *,
    sample_rate: int,
) -> str:
    key = _api_key(settings)
    if not key:
        raise ValueError("SARVAM_API_KEY required for Saaras ASR")
    if not pcm:
        return ""

    model = (getattr(settings, "sarvam_asr_model", None) or "saaras:v4").strip()
    mode = (getattr(settings, "sarvam_asr_mode", None) or "codemix").strip()
    wav = pcm16_to_wav(pcm, sample_rate=sample_rate)

    client = AsyncSarvamAI(api_subscription_key=key)
    t0 = time.monotonic()
    # Pass raw WAV bytes (fastest / most reliable with the SDK).
    response = await client.speech_to_text.transcribe(
        file=("utterance.wav", wav, "audio/wav"),
        model=model,  # type: ignore[arg-type]
        mode=mode,  # type: ignore[arg-type]
        language_code="unknown",
        keyterms=[
            "Hindi",
            "English",
            "Hinglish",
            "Haan",
            "Ji",
            "Namaste",
            "IID",
            "membership",
            "PMEGP",
            "Udyam",
            "MSME",
            "DPR",
            "project report",
            "EDP",
        ],
    )
    text = str(getattr(response, "transcript", None) or "").strip()
    logger.info(
        "Cascade Sarvam ASR model=%s mode=%s chars=%s sec=%.2f text=%s",
        model,
        mode,
        len(text),
        time.monotonic() - t0,
        text[:80],
    )
    return text
