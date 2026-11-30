"""Provider protocols for Economy Stream cascades (OpenAI or Voxtral/DeepSeek/TTS)."""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any, Protocol


ToolExecutor = Callable[[str, dict[str, Any]], Awaitable[dict[str, Any]]]


class AsrProvider(Protocol):
    async def transcribe(
        self, pcm: bytes, *, sample_rate: int
    ) -> str: ...


class LlmProvider(Protocol):
    async def chat_reply(
        self,
        *,
        instructions: str,
        history: list[dict[str, str]],
        user_text: str,
        tool_schemas: list[dict[str, Any]] | None = None,
        execute_tool: ToolExecutor | None = None,
    ) -> str: ...


class TtsProvider(Protocol):
    async def synthesize(self, text: str) -> tuple[bytes, int]:
        """Return (pcm_bytes, sample_rate_hz)."""
        ...

    def synthesize_stream(self, text: str) -> AsyncIterator[bytes]:
        """Yield raw PCM chunks (provider sample rate)."""
        ...
