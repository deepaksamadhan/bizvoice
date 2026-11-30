"""Dispatch ASR / LLM / TTS by tenant voice engine."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from app.config import Settings
from app.voice.cascade.openai_pipeline import (
    ToolExecutor,
    chat_reply as openai_chat_reply,
    synthesize_speech as openai_synthesize,
    synthesize_speech_stream as openai_synthesize_stream,
    transcribe_pcm as openai_transcribe,
)
from app.voice.cascade.providers.openai_compat_llm import (
    chat_reply_deepseek,
    chat_reply_sarvam,
)
from app.voice.cascade.providers.sarvam_asr import transcribe_pcm_sarvam
from app.voice.cascade.providers.sarvam_tts import (
    synthesize_speech_sarvam,
    synthesize_speech_stream_sarvam,
)
from app.voice.engines import (
    ENGINE_ECONOMY_A,
    ENGINE_ECONOMY_B,
    normalize_voice_engine,
)


async def transcribe_for_engine(
    settings: Settings,
    engine: str | None,
    pcm: bytes,
    *,
    sample_rate: int,
) -> str:
    key = normalize_voice_engine(engine)
    if key in {ENGINE_ECONOMY_A, ENGINE_ECONOMY_B}:
        return await transcribe_pcm_sarvam(settings, pcm, sample_rate=sample_rate)
    return await openai_transcribe(settings, pcm, sample_rate=sample_rate)


async def chat_reply_for_engine(
    settings: Settings,
    engine: str | None,
    *,
    instructions: str,
    history: list[dict[str, str]],
    user_text: str,
    tool_schemas: list[dict[str, Any]] | None = None,
    execute_tool: ToolExecutor | None = None,
) -> str:
    key = normalize_voice_engine(engine)
    if key == ENGINE_ECONOMY_A:
        return await chat_reply_sarvam(
            settings,
            instructions=instructions,
            history=history,
            user_text=user_text,
            tool_schemas=tool_schemas,
            execute_tool=execute_tool,
        )
    if key == ENGINE_ECONOMY_B:
        return await chat_reply_deepseek(
            settings,
            instructions=instructions,
            history=history,
            user_text=user_text,
            tool_schemas=tool_schemas,
            execute_tool=execute_tool,
        )
    return await openai_chat_reply(
        settings,
        instructions=instructions,
        history=history,
        user_text=user_text,
        tool_schemas=tool_schemas,
        execute_tool=execute_tool,
    )


async def synthesize_for_engine(
    settings: Settings,
    engine: str | None,
    text: str,
) -> tuple[bytes, int]:
    key = normalize_voice_engine(engine)
    if key in {ENGINE_ECONOMY_A, ENGINE_ECONOMY_B}:
        return await synthesize_speech_sarvam(settings, text)
    return await openai_synthesize(settings, text)


async def synthesize_stream_for_engine(
    settings: Settings,
    engine: str | None,
    text: str,
) -> AsyncIterator[bytes]:
    key = normalize_voice_engine(engine)
    if key in {ENGINE_ECONOMY_A, ENGINE_ECONOMY_B}:
        async for chunk in synthesize_speech_stream_sarvam(settings, text):
            yield chunk
        return
    async for chunk in openai_synthesize_stream(settings, text):
        yield chunk
