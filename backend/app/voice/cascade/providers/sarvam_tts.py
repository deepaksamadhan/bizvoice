"""Sarvam Bulbul TTS → PCM for Vobiz playAudio (HTTP stream, telephony 8 kHz)."""

from __future__ import annotations

import asyncio
import base64
import logging
import struct
from collections.abc import AsyncIterator

from sarvamai import AsyncSarvamAI

from app.config import Settings
from app.voice.cascade.openai_pipeline import clamp_spoken

logger = logging.getLogger(__name__)


def _api_key(settings: Settings) -> str:
    return (
        (getattr(settings, "sarvam_api_key", None) or "").strip()
        or (getattr(settings, "sarvam_ai_api_key", None) or "").strip()
    )


def _sample_rate(settings: Settings) -> int:
    # Prefer 8 kHz for Vobiz playAudio — avoids downsample delay.
    rate = int(getattr(settings, "sarvam_tts_sample_rate", None) or 8000)
    if rate not in {8000, 16000, 22050, 24000}:
        return 8000
    return rate


def _strip_wav_to_pcm(data: bytes) -> tuple[bytes, int | None]:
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


async def synthesize_speech_sarvam(
    settings: Settings,
    text: str,
) -> tuple[bytes, int]:
    chunks: list[bytes] = []
    rate = _sample_rate(settings)
    async for piece in synthesize_speech_stream_sarvam(settings, text):
        chunks.append(piece)
    return b"".join(chunks), rate


async def _rest_pcm(
    client: AsyncSarvamAI,
    *,
    spoken: str,
    language: str,
    model: str,
    speaker: str,
    sample_rate: int,
) -> tuple[bytes, int]:
    response = await client.text_to_speech.convert(
        text=spoken,
        language_code=language,  # type: ignore[arg-type]
        model=model,  # type: ignore[arg-type]
        speaker=speaker,  # type: ignore[arg-type]
        speech_sample_rate=sample_rate,
        output_audio_codec="linear16",
    )
    out = bytearray()
    rate = sample_rate
    for b64 in getattr(response, "audios", None) or []:
        raw = base64.b64decode(b64)
        pcm, r = _strip_wav_to_pcm(raw)
        if r:
            rate = r
        if pcm:
            out.extend(pcm)
    return bytes(out), rate


async def synthesize_speech_stream_sarvam(
    settings: Settings,
    text: str,
) -> AsyncIterator[bytes]:
    """
    Stream PCM16 from Bulbul. If the first stream byte is slow (>2.5s), fall
    back to REST so the caller is not left in silence after language choice.
    """
    # Session already clamps replies. Only a high safety cap here — the old
    # max_words=18 chopped mid-sentence on the phone (logs: 158→106 chars).
    spoken = clamp_spoken(text or "", max_words=55, first_sentence=False)
    if not spoken:
        return
    key = _api_key(settings)
    if not key:
        raise ValueError("SARVAM_API_KEY required for Bulbul TTS")

    model = (getattr(settings, "sarvam_tts_model", None) or "bulbul:v4-flash").strip()
    speaker = (
        getattr(settings, "sarvam_tts_speaker", None) or "simran_enhi_customer"
    ).strip()
    language = (getattr(settings, "sarvam_tts_language", None) or "hi-IN").strip()
    sample_rate = _sample_rate(settings)

    logger.info(
        "Cascade Sarvam TTS stream start model=%s chars=%s speaker=%s rate=%s",
        model,
        len(spoken),
        speaker,
        sample_rate,
    )
    client = AsyncSarvamAI(api_subscription_key=key)
    total = 0
    use_rest = False

    try:
        stream = client.text_to_speech.convert_stream(
            text=spoken,
            language_code=language,  # type: ignore[arg-type]
            model=model,  # type: ignore[arg-type]
            speaker=speaker,  # type: ignore[arg-type]
            speech_sample_rate=sample_rate,  # type: ignore[arg-type]
            output_audio_codec="linear16",
        )
        aiter = stream.__aiter__()
        try:
            first = await asyncio.wait_for(aiter.__anext__(), timeout=1.2)
        except asyncio.TimeoutError:
            logger.warning(
                "Cascade Sarvam TTS first-byte timeout — REST fallback chars=%s",
                len(spoken),
            )
            use_rest = True
            first = None
        except StopAsyncIteration:
            logger.warning("Cascade Sarvam TTS stream empty — REST fallback")
            use_rest = True
            first = None

        if not use_rest and first is not None:
            pcm, rate = _strip_wav_to_pcm(first)
            if rate:
                sample_rate = rate
            if pcm:
                total += len(pcm)
                yield pcm
            async for chunk in aiter:
                if not chunk:
                    continue
                pcm, rate = _strip_wav_to_pcm(chunk)
                if rate:
                    sample_rate = rate
                if pcm:
                    total += len(pcm)
                    yield pcm
    except Exception:
        logger.exception("Cascade Sarvam TTS stream failed — REST fallback")
        use_rest = True

    if use_rest or total == 0:
        try:
            pcm, sample_rate = await _rest_pcm(
                client,
                spoken=spoken,
                language=language,
                model=model,
                speaker=speaker,
                sample_rate=sample_rate,
            )
            if pcm:
                total = len(pcm)
                # Yield in ~100ms slices so playAudio can start sooner.
                frame = max(2, int(sample_rate * 0.1) * 2)
                for i in range(0, len(pcm), frame):
                    yield pcm[i : i + frame]
        except Exception:
            logger.exception("Cascade Sarvam TTS REST fallback failed")
            raise

    logger.info(
        "Cascade Sarvam TTS stream done bytes=%s rate=%s",
        total,
        sample_rate,
    )
