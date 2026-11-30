"""Energy-based VAD for cascade inbound PCM (Phase 2)."""

from __future__ import annotations

import logging
import struct
from dataclasses import dataclass, field

from app.voice.cascade.audio import pcm16_rms

logger = logging.getLogger(__name__)


def pcm16_peak(pcm: bytes) -> int:
    if len(pcm) < 2:
        return 0
    peak = 0
    for i in range(0, len(pcm) - 1, 2):
        sample = abs(struct.unpack_from("<h", pcm, i)[0])
        if sample > peak:
            peak = sample
    return peak


@dataclass
class EnergyVad:
    """
    RMS/peak voice-activity detector with noise-floor calibration.

    Emits a completed utterance when speech is followed by trailing silence,
    or when ``max_utterance_ms`` is hit.

    Hangover / hysteresis: once speech is active, brief quiet dips (common on
    PSTN Hindi) do not start the end-silence clock until hangover expires.
    Short bursts that would otherwise be dropped are held briefly and merged
    if speech resumes — this was the main "agent silent" failure mode.
    """

    sample_rate: int = 8000
    silence_threshold: float = 280.0
    end_silence_ms: float = 520.0
    min_speech_ms: float = 180.0
    max_utterance_ms: float = 14_000.0
    calibrate_ms: float = 250.0
    threshold_floor: float = 180.0
    threshold_ceil: float = 800.0
    noise_multiplier: float = 2.6
    # Brief grace before end-silence starts (PSTN syllable gaps).
    # Keep small — large values delay turn end (hangover + end_silence).
    hangover_ms: float = 120.0
    # Keep rejected short bursts this long for merge with the next burst.
    merge_window_ms: float = 500.0
    prering_ms: float = 200.0

    _buf: bytearray = field(default_factory=bytearray, init=False, repr=False)
    _prering: bytearray = field(default_factory=bytearray, init=False, repr=False)
    _speech_ms: float = field(default=0.0, init=False)
    _silence_ms: float = field(default=0.0, init=False)
    _hang_ms: float = field(default=0.0, init=False)
    _active: bool = field(default=False, init=False)
    _calib_ms: float = field(default=0.0, init=False)
    _calib_rms_sum: float = field(default=0.0, init=False)
    _calib_n: int = field(default=0, init=False)
    _calibrated: bool = field(default=False, init=False)
    _effective_threshold: float = field(default=220.0, init=False)
    _pending: bytearray = field(default_factory=bytearray, init=False, repr=False)
    _pending_speech_ms: float = field(default=0.0, init=False)
    _pending_age_ms: float = field(default=0.0, init=False)
    _peak_in_utt: int = field(default=0, init=False)
    _loud_ms: float = field(default=0.0, init=False)

    def __post_init__(self) -> None:
        self._effective_threshold = float(self.silence_threshold)

    def reset(self) -> None:
        self._buf.clear()
        self._speech_ms = 0.0
        self._silence_ms = 0.0
        self._hang_ms = 0.0
        self._loud_ms = 0.0
        self._active = False
        self._peak_in_utt = 0

    def reset_calibration(self) -> None:
        """Re-learn noise floor when listening resumes after TTS."""
        self.reset()
        self._pending.clear()
        self._pending_speech_ms = 0.0
        self._pending_age_ms = 0.0
        self._prering.clear()
        self._calib_ms = 0.0
        self._calib_rms_sum = 0.0
        self._calib_n = 0
        self._calibrated = False
        self._effective_threshold = float(self.silence_threshold)

    @property
    def is_speech_active(self) -> bool:
        return self._active

    @property
    def threshold(self) -> float:
        return self._effective_threshold

    def _prering_cap_bytes(self) -> int:
        return max(320, int(self.sample_rate * 2 * self.prering_ms / 1000.0))

    def _emit_if_ready(self, rms: float, peak: int, reason: str) -> tuple[bytes | None, float, int]:
        speech_ms = self._speech_ms + self._pending_speech_ms
        loud_ms = self._loud_ms
        utterance = bytes(self._pending) + bytes(self._buf)
        peak_u = max(self._peak_in_utt, peak)
        self.reset()
        self._pending.clear()
        self._pending_speech_ms = 0.0
        self._pending_age_ms = 0.0

        # Accept short-but-real bursts (haan / ji) — require actual loud frames,
        # not hangover padding, so clicks/noise still drop.
        min_ms = self.min_speech_ms
        if peak_u >= 2000 and loud_ms >= 90:
            min_ms = min(min_ms, 100.0)
        if loud_ms >= min_ms and len(utterance) >= 320:
            logger.info(
                "Cascade VAD utterance reason=%s speech_ms=%.0f bytes=%s peak=%s",
                reason,
                speech_ms,
                len(utterance),
                peak_u,
            )
            return utterance, rms, peak
        # Hold as pending for merge instead of hard-drop (silence bug).
        if utterance and speech_ms > 40:
            self._pending = bytearray(utterance)
            self._pending_speech_ms = speech_ms
            self._pending_age_ms = 0.0
            logger.info(
                "Cascade VAD hold short speech_ms=%.0f bytes=%s (merge window)",
                speech_ms,
                len(utterance),
            )
        else:
            logger.info(
                "Cascade VAD drop short speech_ms=%.0f bytes=%s",
                speech_ms,
                len(utterance),
            )
        return None, rms, peak

    def push(self, pcm: bytes) -> tuple[bytes | None, float, int]:
        """
        Feed L16 PCM.

        Returns ``(utterance_or_none, rms, peak)`` for logging.
        """
        if not pcm:
            return None, 0.0, 0
        chunk_ms = len(pcm) * 1000.0 / (self.sample_rate * 2)
        rms = pcm16_rms(pcm)
        peak = pcm16_peak(pcm)

        # Age out unmerged short pending bursts.
        if self._pending and not self._active:
            self._pending_age_ms += chunk_ms
            if self._pending_age_ms >= self.merge_window_ms:
                # Emit pending if it was somewhat substantial, else discard.
                held = bytes(self._pending)
                held_ms = self._pending_speech_ms
                self._pending.clear()
                self._pending_speech_ms = 0.0
                self._pending_age_ms = 0.0
                # Pending is only flushed if it looked like real speech when held.
                if held_ms >= self.min_speech_ms and len(held) >= 320:
                    logger.info(
                        "Cascade VAD flush pending speech_ms=%.0f bytes=%s",
                        held_ms,
                        len(held),
                    )
                    return held, rms, peak

        if not self._calibrated:
            self._calib_ms += chunk_ms
            self._calib_rms_sum += rms
            self._calib_n += 1
            if self._calib_ms >= self.calibrate_ms and self._calib_n > 0:
                noise = self._calib_rms_sum / self._calib_n
                adapted = noise * self.noise_multiplier
                configured = float(self.silence_threshold)
                floor = max(self.threshold_floor, configured * 0.55)
                self._effective_threshold = max(
                    floor,
                    min(self.threshold_ceil, max(adapted, floor)),
                )
                self._calibrated = True
                logger.info(
                    "Cascade VAD calibrated noise_rms=%.1f threshold=%.1f",
                    noise,
                    self._effective_threshold,
                )

        thr = self._effective_threshold
        # Hysteresis: once talking, stay sensitive so soft syllables aren't cut.
        active_thr = thr * 0.62 if self._active else thr
        is_loud = rms >= active_thr or peak >= max(1400, int(thr * 5))

        if not self._active:
            # Keep a short pre-roll so utterance start isn't clipped.
            self._prering.extend(pcm)
            cap = self._prering_cap_bytes()
            if len(self._prering) > cap:
                del self._prering[: len(self._prering) - cap]

        if is_loud:
            if not self._active:
                logger.info(
                    "Cascade VAD speech_start rms=%.1f peak=%s thr=%.1f",
                    rms,
                    peak,
                    thr,
                )
                self._buf.extend(self._prering)
                self._prering.clear()
                if self._pending:
                    self._buf[0:0] = self._pending
                    self._speech_ms += self._pending_speech_ms
                    self._pending.clear()
                    self._pending_speech_ms = 0.0
                    self._pending_age_ms = 0.0
            self._active = True
            self._speech_ms += chunk_ms
            self._loud_ms += chunk_ms
            self._silence_ms = 0.0
            self._hang_ms = 0.0
            self._buf.extend(pcm)
            if peak > self._peak_in_utt:
                self._peak_in_utt = peak
        elif self._active:
            # Hangover: bridge brief quiet gaps before end-silence clock.
            self._buf.extend(pcm)
            if self._hang_ms < self.hangover_ms:
                self._hang_ms += chunk_ms
            else:
                self._silence_ms += chunk_ms

        if not self._active:
            return None, rms, peak

        total_ms = self._speech_ms + self._silence_ms
        if self._silence_ms >= self.end_silence_ms or total_ms >= self.max_utterance_ms:
            reason = (
                "silence"
                if self._silence_ms >= self.end_silence_ms
                else "max_len"
            )
            return self._emit_if_ready(rms, peak, reason)
        return None, rms, peak
