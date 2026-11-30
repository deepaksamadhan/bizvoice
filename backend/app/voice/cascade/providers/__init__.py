"""Pluggable ASR / LLM / TTS for Vobiz Stream cascade engines.

OpenAI Economy uses ``app.voice.cascade.openai_pipeline`` today.
Economy A/B bind Saaras ASR + (Sarvam | DeepSeek) LLM + Bulbul TTS here
without changing the Stream media gateway.
"""

from __future__ import annotations

from app.voice.cascade.providers.base import AsrProvider, LlmProvider, TtsProvider
from app.voice.cascade.providers.pipeline import (
    chat_reply_for_engine,
    synthesize_for_engine,
    synthesize_stream_for_engine,
    transcribe_for_engine,
)

__all__ = [
    "AsrProvider",
    "LlmProvider",
    "TtsProvider",
    "transcribe_for_engine",
    "chat_reply_for_engine",
    "synthesize_for_engine",
    "synthesize_stream_for_engine",
]
