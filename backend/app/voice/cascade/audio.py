"""Raw mono L16 helpers for Vobiz playAudio (no container headers)."""

from __future__ import annotations

import base64
import math
import struct
from typing import Any, Iterator

# G.711 μ-law bias (ITU-T)
_ULAW_BIAS = 0x84


def ulaw_to_pcm16(ulaw: bytes) -> bytes:
    """Decode μ-law bytes to signed 16-bit little-endian PCM (no audioop)."""
    out = bytearray(len(ulaw) * 2)
    for i, b in enumerate(ulaw):
        u = (~b) & 0xFF
        sign = u & 0x80
        exponent = (u >> 4) & 0x07
        mantissa = u & 0x0F
        sample = ((mantissa << 3) + _ULAW_BIAS) << exponent
        sample -= _ULAW_BIAS
        if sign:
            sample = -sample
        struct.pack_into("<h", out, i * 2, max(-32768, min(32767, sample)))
    return bytes(out)


def pcm16_rms(pcm: bytes) -> float:
    """Root-mean-square energy of L16 mono PCM."""
    if len(pcm) < 2:
        return 0.0
    n = len(pcm) // 2
    if n <= 0:
        return 0.0
    acc = 0.0
    for i in range(n):
        sample = struct.unpack_from("<h", pcm, i * 2)[0]
        acc += float(sample) * float(sample)
    return math.sqrt(acc / n)


def pcm16_to_wav(pcm: bytes, *, sample_rate: int) -> bytes:
    """Wrap raw L16 mono PCM in a minimal WAV container for OpenAI transcriptions."""
    channels = 1
    bits = 16
    byte_rate = sample_rate * channels * bits // 8
    block_align = channels * bits // 8
    data_size = len(pcm)
    header = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF",
        36 + data_size,
        b"WAVE",
        b"fmt ",
        16,  # PCM fmt chunk size
        1,  # audio format PCM
        channels,
        sample_rate,
        byte_rate,
        block_align,
        bits,
        b"data",
        data_size,
    )
    return header + pcm


def generate_tone_pcm(
    *,
    sample_rate: int = 8000,
    frequency_hz: float = 440.0,
    duration_ms: int = 250,
    amplitude: float = 0.28,
) -> bytes:
    """Generate a short sine tone as signed 16-bit little-endian mono PCM."""
    n = max(1, int(sample_rate * duration_ms / 1000))
    peak = int(32767 * max(0.0, min(1.0, amplitude)))
    out = bytearray(n * 2)
    for i in range(n):
        # Soft attack/release to avoid clicks
        env = 1.0
        fade = int(sample_rate * 0.01)
        if i < fade:
            env = i / fade
        elif i > n - fade:
            env = (n - i) / fade
        sample = int(peak * env * math.sin(2.0 * math.pi * frequency_hz * i / sample_rate))
        struct.pack_into("<h", out, i * 2, max(-32768, min(32767, sample)))
    return bytes(out)


def generate_phase1_greeting_pcm(*, sample_rate: int = 8000) -> bytes:
    """Two-tone attention chime — proves playAudio without TTS (Phase 1)."""
    silence = b"\x00\x00" * int(sample_rate * 0.08)
    a = generate_tone_pcm(
        sample_rate=sample_rate, frequency_hz=523.25, duration_ms=180
    )  # C5
    b = generate_tone_pcm(
        sample_rate=sample_rate, frequency_hz=659.25, duration_ms=280
    )  # E5
    tail = b"\x00\x00" * int(sample_rate * 0.12)
    return silence + a + silence + b + tail


def downsample_pcm16(pcm: bytes, *, src_rate: int, dst_rate: int) -> bytes:
    """Naive integer-factor downsample (e.g. 24 kHz → 8 kHz) for PSTN playAudio."""
    if src_rate == dst_rate or not pcm:
        return pcm
    if src_rate < dst_rate or src_rate % dst_rate != 0:
        return pcm
    step = src_rate // dst_rate
    n = len(pcm) // 2
    out = bytearray((n // step) * 2)
    j = 0
    for i in range(0, n - (n % step), step):
        out[j : j + 2] = pcm[i * 2 : i * 2 + 2]
        j += 2
    return bytes(out)


def chunk_pcm(pcm: bytes, *, sample_rate: int, chunk_ms: int = 20) -> Iterator[bytes]:
    """Yield ~chunk_ms frames of L16 (2 bytes/sample)."""
    frame = max(2, int(sample_rate * chunk_ms / 1000) * 2)
    for offset in range(0, len(pcm), frame):
        yield pcm[offset : offset + frame]


def play_audio_event(
    *,
    stream_id: str,
    pcm_chunk: bytes,
    sample_rate: int = 8000,
    content_type: str = "audio/x-l16",
) -> dict[str, Any]:
    return {
        "event": "playAudio",
        "streamId": stream_id,
        "media": {
            "contentType": content_type,
            "sampleRate": sample_rate,
            "payload": base64.b64encode(pcm_chunk).decode("ascii"),
        },
    }


def checkpoint_event(*, stream_id: str, name: str) -> dict[str, Any]:
    return {"event": "checkpoint", "streamId": stream_id, "name": name}


def clear_audio_event(*, stream_id: str) -> dict[str, Any]:
    return {"event": "clearAudio", "streamId": stream_id}
