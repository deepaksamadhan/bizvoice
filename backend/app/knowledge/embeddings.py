"""OpenAI embedding helpers for knowledge chunks."""

from __future__ import annotations

import logging

import httpx

from app.config import Settings
from app.integrations.openai_client import OPENAI_API_BASE

logger = logging.getLogger(__name__)


async def embed_texts(settings: Settings, texts: list[str]) -> list[list[float]]:
    """Return one embedding vector per input text (order preserved)."""
    cleaned = [(t or "").strip() for t in texts]
    if not cleaned or all(not t for t in cleaned):
        return [[] for _ in cleaned]
    if not settings.openai_api_key:
        raise RuntimeError("OPENAI_API_KEY is not set")

    url = f"{OPENAI_API_BASE}/embeddings"
    headers = {
        "Authorization": f"Bearer {settings.openai_api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": settings.openai_embedding_model or "text-embedding-3-small",
        "input": cleaned,
    }
    # Keep embedding latency bounded — voice FAQ uses keyword search instead.
    async with httpx.AsyncClient(timeout=httpx.Timeout(12.0, connect=5.0)) as client:
        response = await client.post(url, headers=headers, json=payload)
        if response.status_code >= 400:
            logger.error(
                "embeddings failed status=%s body=%s",
                response.status_code,
                response.text[:400],
            )
            response.raise_for_status()
        data = response.json()
    items = sorted(data.get("data") or [], key=lambda row: row.get("index", 0))
    return [list(row.get("embedding") or []) for row in items]


async def embed_query(settings: Settings, query: str) -> list[float]:
    vectors = await embed_texts(settings, [query])
    return vectors[0] if vectors else []
