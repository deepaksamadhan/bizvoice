"""Realtime tool: search_knowledge — thresholded hybrid KB retrieval."""

from __future__ import annotations

import logging
import time
from typing import Any

from app.config import Settings, get_settings
from app.db.session import AsyncSessionLocal
from app.knowledge.search import retrieve_for_voice

logger = logging.getLogger(__name__)

TOOL_SCHEMA: dict[str, Any] = {
    "type": "function",
    "name": "search_knowledge",
    "description": (
        "Search the IID website FAQ knowledge base (membership, DPR, schemes, "
        "contact, franchise, EDP, subscriptions). Use for how/what/when questions "
        "about IID. Answer ONLY from returned hits; if hits is empty, say you do "
        "not have confirmed details — never invent prices, fees, eligibility, "
        "or contact details."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Natural language question or keywords",
            }
        },
        "required": ["query"],
    },
}


async def run_search_knowledge(
    *,
    tenant_id: str,
    query: str,
    settings: Settings | None = None,
    top_k: int = 5,
    source_ids: list | None = None,
) -> dict[str, Any]:
    cfg = settings or get_settings()
    started = time.perf_counter()
    try:
        async with AsyncSessionLocal() as db:
            hits = await retrieve_for_voice(
                db,
                cfg,
                tenant_id=tenant_id,
                query=query,
                top_k=top_k,
                allow_embed=True,
                source_ids=source_ids,
            )
        latency_ms = int((time.perf_counter() - started) * 1000)
        logger.info(
            "tool=search_knowledge tenant=%s hits=%s grounded=%s latency_ms=%s",
            tenant_id,
            len(hits),
            bool(hits),
            latency_ms,
        )
        return {
            "ok": True,
            "grounded": bool(hits),
            "hits": [
                {
                    "title": h.get("title"),
                    "content": h.get("content"),
                    "source": h.get("source"),
                    "method": h.get("method"),
                    "score": h.get("score"),
                    "distance": h.get("distance"),
                }
                for h in hits
            ],
            "instruction": (
                "Answer only from hits. If hits is empty, say confirmed details "
                "are not available and offer IID team follow-up — never invent."
                if not hits
                else "Answer only from these hits; do not add outside facts."
            ),
        }
    except Exception as exc:
        logger.exception("tool=search_knowledge failed tenant=%s", tenant_id)
        return {
            "ok": False,
            "grounded": False,
            "hits": [],
            "error": str(exc)[:200],
            "instruction": (
                "No knowledge retrieved. Do not invent IID facts; say confirmed "
                "details are unavailable."
            ),
        }
