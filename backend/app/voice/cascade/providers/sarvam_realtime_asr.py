"""Sarvam Realtime Streaming STT — server VAD + final transcripts for phone agents."""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any

from sarvamai import AsyncSarvamAI, RealtimeAudioInput, RealtimeEnd, RealtimePing

from app.config import Settings
from app.integrations.ssl_util import configure_process_truststore

logger = logging.getLogger(__name__)

FinalHandler = Callable[[str], Awaitable[None]]


def _api_key(settings: Settings) -> str:
    return (
        (getattr(settings, "sarvam_api_key", None) or "").strip()
        or (getattr(settings, "sarvam_ai_api_key", None) or "").strip()
    )


class SarvamRealtimeAsr:
    """
    Persistent Saaras realtime WebSocket for one phone call.

    Important: never await long turn handlers inside the recv loop — that blocks
    reading the socket and Sarvam closes with BrokenPipe / ConnectionClosed.
    """

    def __init__(
        self,
        settings: Settings,
        *,
        on_final: FinalHandler,
        sample_rate: int = 8000,
    ) -> None:
        self.settings = settings
        self.on_final = on_final
        self.sample_rate = 8000 if sample_rate not in (8000, 16000) else sample_rate
        self._listening = False
        self._closed = False
        self._ready = False
        self._ws: Any = None
        self._cm: Any = None
        self._recv_task: asyncio.Task[Any] | None = None
        self._ping_task: asyncio.Task[Any] | None = None
        self._sender_task: asyncio.Task[Any] | None = None
        self._audio_q: asyncio.Queue[bytes | None] = asyncio.Queue(maxsize=64)
        self._connect_lock = asyncio.Lock()
        self._reconnect_scheduled = False
        self._last_final_at = 0.0
        self._partial = ""
        self._generation = 0

    @property
    def ready(self) -> bool:
        return self._ready and not self._closed

    def set_listening(self, listening: bool) -> None:
        self._listening = bool(listening)

    async def start(self) -> bool:
        if self._closed:
            return False
        async with self._connect_lock:
            if self._ready:
                return True
            return await self._connect()

    async def stop(self) -> None:
        self._closed = True
        self._listening = False
        self._ready = False
        try:
            self._audio_q.put_nowait(None)
        except Exception:
            pass
        for task in (self._recv_task, self._ping_task, self._sender_task):
            if task and not task.done():
                task.cancel()
        self._recv_task = None
        self._ping_task = None
        self._sender_task = None
        ws = self._ws
        self._ws = None
        cm = self._cm
        self._cm = None
        if ws is not None:
            try:
                await ws.send_realtime_end(RealtimeEnd())
            except Exception:
                pass
        if cm is not None:
            try:
                await cm.__aexit__(None, None, None)
            except Exception:
                logger.debug("Sarvam realtime ASR context exit failed", exc_info=True)

    def push_pcm(self, pcm: bytes) -> None:
        """Non-blocking enqueue from the media thread (no per-frame tasks)."""
        if (
            self._closed
            or not self._listening
            or not self._ready
            or not pcm
        ):
            return
        try:
            self._audio_q.put_nowait(pcm)
        except asyncio.QueueFull:
            # Drop oldest to keep latency low on PSTN bursts.
            try:
                _ = self._audio_q.get_nowait()
            except Exception:
                pass
            try:
                self._audio_q.put_nowait(pcm)
            except Exception:
                pass

    async def _connect(self) -> bool:
        configure_process_truststore()
        key = _api_key(self.settings)
        if not key:
            logger.error("Sarvam realtime ASR missing API key")
            return False
        mode = (getattr(self.settings, "sarvam_asr_mode", None) or "codemix").strip()
        if mode not in {"transcribe", "translate", "verbatim", "translit", "codemix"}:
            mode = "codemix"
        silence_ms = int(
            getattr(self.settings, "sarvam_realtime_silence_ms", None) or 700
        )
        silence_ms = max(400, min(silence_ms, 1500))
        min_speech = int(
            getattr(self.settings, "sarvam_realtime_min_speech_ms", None) or 200
        )
        threshold = str(
            getattr(self.settings, "sarvam_realtime_vad_threshold", None) or "0.35"
        )
        keyterms = json.dumps(
            [
                "IID",
                "Namaste",
                "Haan",
                "Ji",
                "membership",
                "PMEGP",
                "Udyam",
                "MSME",
                "DPR",
                "EDP",
                "project report",
            ]
        )
        client = AsyncSarvamAI(api_subscription_key=key)
        cm = None
        ws = None
        last_err: BaseException | None = None
        # Sarvam WS open_timeout is ~10s; a single blip used to abort the call
        # onto REST. Retry a couple times before giving up.
        for attempt in range(3):
            if self._closed:
                return False
            try:
                cm = client.speech_to_text_realtime_streaming.connect(
                    language_code="auto",
                    model="saaras:v4",
                    stream_type="fast",
                    mode=mode,  # type: ignore[arg-type]
                    endpointing="vad",
                    encoding="linear16",
                    sample_rate=str(self.sample_rate),
                    threshold=threshold,
                    silence_duration_ms=str(silence_ms),
                    min_speech_duration_ms=str(min_speech),
                    prefix_padding_ms="300",
                    keyterms=keyterms,
                )
                ws = await cm.__aenter__()
                last_err = None
                break
            except asyncio.CancelledError:
                raise
            except (TimeoutError, asyncio.TimeoutError, OSError) as exc:
                last_err = exc
                logger.warning(
                    "Sarvam realtime ASR connect timeout attempt=%s/%s err=%s",
                    attempt + 1,
                    3,
                    type(exc).__name__,
                )
                if cm is not None:
                    try:
                        await cm.__aexit__(None, None, None)
                    except Exception:
                        pass
                    cm = None
                if attempt < 2:
                    await asyncio.sleep(0.35 * (attempt + 1))
            except Exception as exc:
                last_err = exc
                logger.warning(
                    "Sarvam realtime ASR connect failed attempt=%s/%s err=%s",
                    attempt + 1,
                    3,
                    type(exc).__name__,
                )
                if cm is not None:
                    try:
                        await cm.__aexit__(None, None, None)
                    except Exception:
                        pass
                    cm = None
                if attempt < 2:
                    await asyncio.sleep(0.35 * (attempt + 1))
        if ws is None or cm is None:
            logger.error(
                "Sarvam realtime ASR connect failed after retries: %s",
                type(last_err).__name__ if last_err else "unknown",
            )
            return False

        self._generation += 1
        gen = self._generation
        self._cm = cm
        self._ws = ws
        self._ready = True
        self._reconnect_scheduled = False
        # Drain stale audio from previous socket.
        while not self._audio_q.empty():
            try:
                self._audio_q.get_nowait()
            except Exception:
                break
        self._recv_task = asyncio.create_task(self._recv_loop(gen))
        self._ping_task = asyncio.create_task(self._ping_loop(gen))
        self._sender_task = asyncio.create_task(self._sender_loop(gen))
        logger.info(
            "Sarvam realtime ASR connected rate=%s silence_ms=%s mode=%s gen=%s",
            self.sample_rate,
            silence_ms,
            mode,
            gen,
        )
        return True

    def _spawn_reconnect(self) -> None:
        if self._closed or self._reconnect_scheduled:
            return
        self._reconnect_scheduled = True
        self._ready = False

        async def _re() -> None:
            try:
                await asyncio.sleep(0.4)
                if self._closed:
                    return
                async with self._connect_lock:
                    await self._teardown_socket()
                    ok = await self._connect()
                    logger.info("Sarvam realtime ASR reconnect ok=%s", ok)
            finally:
                self._reconnect_scheduled = False

        asyncio.create_task(_re())

    async def _teardown_socket(self) -> None:
        self._ready = False
        for task in (self._recv_task, self._ping_task, self._sender_task):
            if task and not task.done():
                task.cancel()
        self._recv_task = None
        self._ping_task = None
        self._sender_task = None
        ws = self._ws
        self._ws = None
        cm = self._cm
        self._cm = None
        if ws is not None:
            try:
                await ws.send_realtime_end(RealtimeEnd())
            except Exception:
                pass
        if cm is not None:
            try:
                await cm.__aexit__(None, None, None)
            except Exception:
                pass

    async def _sender_loop(self, gen: int) -> None:
        frame = 1600 if self.sample_rate == 8000 else 3200
        try:
            while not self._closed and gen == self._generation:
                item = await self._audio_q.get()
                if item is None or self._closed or gen != self._generation:
                    return
                if not self._listening or not self._ready:
                    continue
                ws = self._ws
                if ws is None:
                    continue
                try:
                    for i in range(0, len(item), frame):
                        chunk = item[i : i + frame]
                        if len(chunk) < 2:
                            continue
                        if len(chunk) % 2:
                            chunk = chunk[:-1]
                        await ws.send_realtime_audio_input(
                            RealtimeAudioInput(
                                audio=base64.b64encode(chunk).decode("ascii")
                            )
                        )
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    logger.warning(
                        "Sarvam realtime ASR send failed: %s — reconnecting",
                        type(exc).__name__,
                    )
                    self._spawn_reconnect()
                    return
        except asyncio.CancelledError:
            return

    async def _ping_loop(self, gen: int) -> None:
        try:
            while not self._closed and gen == self._generation:
                await asyncio.sleep(20.0)
                if self._closed or gen != self._generation or not self._ready:
                    continue
                ws = self._ws
                if ws is None:
                    continue
                try:
                    await ws.send_realtime_ping(RealtimePing())
                except Exception as exc:
                    logger.warning(
                        "Sarvam realtime ASR ping failed: %s", type(exc).__name__
                    )
                    self._spawn_reconnect()
                    return
        except asyncio.CancelledError:
            return

    def _dispatch_final(self, text: str) -> None:
        """Fire-and-forget — must not block the recv loop."""

        async def _run() -> None:
            try:
                await self.on_final(text)
            except Exception:
                logger.exception("Sarvam realtime ASR on_final failed")

        asyncio.create_task(_run())

    async def _recv_loop(self, gen: int) -> None:
        ws = self._ws
        if ws is None:
            return
        try:
            async for message in ws:
                if self._closed or gen != self._generation:
                    return
                event = getattr(message, "event", None) or ""
                if event == "transcript.partial":
                    self._partial = str(getattr(message, "text", "") or "").strip()
                elif event == "transcript.final":
                    text = str(getattr(message, "text", "") or "").strip()
                    if not text and self._partial:
                        text = self._partial
                    self._partial = ""
                    if not text:
                        continue
                    if not self._listening:
                        logger.info(
                            "Sarvam realtime ASR final ignored (not listening): %s",
                            text[:80],
                        )
                        continue
                    now = time.monotonic()
                    if now - self._last_final_at < 0.35:
                        continue
                    self._last_final_at = now
                    logger.info(
                        "Sarvam realtime ASR final chars=%s text=%s",
                        len(text),
                        text[:120],
                    )
                    self._dispatch_final(text)
                elif event == "error":
                    code = getattr(message, "code", "")
                    fatal = bool(getattr(message, "is_fatal", False))
                    msg = getattr(message, "message", "")
                    logger.error(
                        "Sarvam realtime ASR error code=%s fatal=%s msg=%s",
                        code,
                        fatal,
                        msg,
                    )
                    if fatal:
                        self._spawn_reconnect()
                        return
                elif event == "session.end":
                    logger.info("Sarvam realtime ASR session.end")
                    self._spawn_reconnect()
                    return
                elif event == "vad.speech_start":
                    logger.debug("Sarvam realtime ASR speech_start")
                elif event == "vad.speech_end":
                    logger.debug("Sarvam realtime ASR speech_end")
        except asyncio.CancelledError:
            return
        except Exception as exc:
            # ConnectionClosed / BrokenPipe while agent was busy — reconnect quietly.
            logger.warning(
                "Sarvam realtime ASR recv ended: %s — reconnecting",
                type(exc).__name__,
            )
            if not self._closed and gen == self._generation:
                self._spawn_reconnect()
