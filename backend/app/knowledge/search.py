"""Tenant-scoped hybrid knowledge retrieval (keyword + thresholded embeddings)."""

from __future__ import annotations

import asyncio
import logging
import re
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.db.models.knowledge_chunk import KnowledgeChunk
from app.knowledge.embeddings import embed_query

logger = logging.getLogger(__name__)

_STOP = {
    "a",
    "an",
    "the",
    "is",
    "are",
    "what",
    "kya",
    "hai",
    "ke",
    "ki",
    "ka",
    "mein",
    "me",
    "se",
    "and",
    "or",
    "for",
    "to",
    "of",
    "ji",
    "please",
    "batao",
    "bataye",
    "batayiye",
    "bare",
    "baare",
    "about",
    "tell",
    "के",
    "की",
    "का",
    "में",
    "से",
    "है",
    "क्या",
    "बारे",
    "बताओ",
    "बताइए",
    "बतायीये",
}


# Hindi / Hinglish ASR → English FAQ terms (voice keyword search).
_ALIASES: dict[str, list[str]] = {
    "membership": [
        "membership",
        "member",
        "सदस्यता",
        "मेंबरशिप",
        "मेंबरशिप",
        "मेम्बरशिप",
        "sadasyata",
    ],
    # Only explicit PMEGP ASR forms — never map generic "scheme" → PMEGP
    # (that made every subsidy/scheme question push PMEGP).
    "pmegp": [
        "pmegp",
        "pm us",
        "pmus",
        "p m e g p",
        "पीएमईजीपी",
    ],
    "scheme": ["scheme", "subsidy", "योजना", "स्कीम", "सब्सिडी"],
    "dpr": [
        "dpr",
        "project",
        "report",
        "प्रोजेक्ट",
        "रिपोर्ट",
        "परियोजना",
    ],
    "project": ["project", "report", "dpr", "प्रोजेक्ट", "रिपोर्ट"],
    "franchise": ["franchise", "फ्रैंचाइज़", "फ्रेंचाइजी", "फ्रेंचाइजी"],
    "edp": ["edp", "training", "entrepreneurship", "ट्रेनिंग", "उद्यमिता"],
    "udyam": ["udyam", "msme", "registration", "उद्यम"],
    "gst": ["gst", "registration", "compliance", "जीएसटी"],
    "iid": ["iid", "institute", "industrial", "आईआईडी"],
    "contact": [
        "contact",
        "phone",
        "office",
        "address",
        "संपर्क",
        "पता",
        "number",
        "नंबर",
        "office",
    ],
    "price": [
        "price",
        "fees",
        "cost",
        "charges",
        "कीमत",
        "फीस",
        "प्राइस",
        "किलना",
        "kitna",
        "charge",
    ],
    "loan": ["loan", "finance", "लोन", "कर्ज", "ऋण"],
    "workshop": ["workshop", "webinar", "कार्यशाला", "वेबिनार"],
    "course": ["course", "training", "कोर्स", "पाठ्यक्रम"],
    "executive": ["executive", "एग्जीक्यूटिव"],
    "associate": ["associate", "एसोसिएट"],
    "enterprise": ["enterprise", "एंटरप्राइज"],
    "corporate": ["corporate", "कॉर्पोरेट"],
}


def _keywords(query: str) -> list[str]:
    raw = (query or "").lower()
    # Normalize common ASR mangling
    raw = raw.replace("pm us", "pmegp").replace("pmus", "pmegp")
    raw = raw.replace("प्रोजेक्ट रिपोर्ट", "project report")
    raw = raw.replace("सदस्यता", "membership")
    parts = re.findall(r"[a-zA-Z0-9\u0900-\u097F]{2,}", raw)
    out: list[str] = []

    def _add(term: str) -> None:
        t = (term or "").strip().lower()
        if t and t not in _STOP and t not in out:
            out.append(t)

    # Whole-query alias boost (Hindi phrase → English FAQ keys).
    for canon, alts in _ALIASES.items():
        if any(a in raw for a in [canon, *alts] if len(a) >= 3):
            _add(canon)
            for a in alts[:4]:
                _add(a)

    for p in parts:
        if p in _STOP:
            continue
        expanded = False
        for canon, alts in _ALIASES.items():
            if p == canon or p in alts:
                _add(canon)
                for a in alts[:4]:
                    _add(a)
                expanded = True
                break
        if not expanded:
            _add(p)
    return out[:12]


def keyword_hit_passes(hit: dict, *, min_score: float) -> bool:
    """Accept keyword hits with title match or strong multi-token score."""
    score = hit.get("score")
    if score is None:
        score = hit.get("distance")  # legacy keyword shape stored score in distance
    try:
        s = float(score) if score is not None else 0.0
    except (TypeError, ValueError):
        s = 0.0
    return s >= float(min_score)


def embed_hit_passes(hit: dict, *, max_distance: float) -> bool:
    """Accept embedding hits only under cosine-distance threshold."""
    dist = hit.get("distance")
    try:
        d = float(dist) if dist is not None else 999.0
    except (TypeError, ValueError):
        d = 999.0
    return d <= float(max_distance)


def _normalize_hit(hit: dict, *, method: str) -> dict:
    score = hit.get("score")
    distance = hit.get("distance")
    if method == "keyword":
        # Keyword path historically stuffed score into `distance`.
        if score is None and distance is not None:
            score = distance
        return {
            "id": hit.get("id"),
            "title": hit.get("title"),
            "content": hit.get("content"),
            "source": hit.get("source"),
            "source_id": hit.get("source_id"),
            "score": float(score) if score is not None else None,
            "distance": None,
            "method": "keyword",
        }
    return {
        "id": hit.get("id"),
        "title": hit.get("title"),
        "content": hit.get("content"),
        "source": hit.get("source"),
        "source_id": hit.get("source_id"),
        "score": float(score) if score is not None else None,
        "distance": float(distance) if distance is not None else None,
        "method": "embed",
    }


async def search_knowledge_fast(
    db: AsyncSession,
    *,
    tenant_id: str,
    query: str,
    top_k: int = 5,
) -> list[dict]:
    """Voice-safe keyword-only search (no embeddings). Prefer retrieve_for_voice."""
    return await keyword_search_knowledge(
        db, tenant_id=tenant_id, query=query, top_k=top_k
    )


async def keyword_search_knowledge(
    db: AsyncSession,
    *,
    tenant_id: str,
    query: str,
    top_k: int = 5,
) -> list[dict]:
    """Fast ILIKE search — used on voice so callers are not stuck on embeddings."""
    keys = _keywords(query)
    if not keys:
        return []
    limit = max(1, min(int(top_k or 5), 20))
    params: dict = {"tenant_id": tenant_id, "limit": limit}
    clauses: list[str] = []
    score_parts: list[str] = []
    for i, key in enumerate(keys):
        pk = f"k{i}"
        params[pk] = f"%{key}%"
        clauses.append(f"(title ILIKE :{pk} OR content ILIKE :{pk})")
        # Title matches weigh more than body matches.
        score_parts.append(
            f"(CASE WHEN title ILIKE :{pk} THEN 3 ELSE 0 END) + "
            f"(CASE WHEN content ILIKE :{pk} THEN 1 ELSE 0 END)"
        )
    score_expr = " + ".join(score_parts) if score_parts else "0"
    sql = text(
        f"""
        SELECT id, title, content, source, source_id,
               ({score_expr})::float AS score
        FROM knowledge_chunks
        WHERE tenant_id = :tenant_id
          AND ({' OR '.join(clauses)})
        ORDER BY ({score_expr}) DESC, created_at DESC
        LIMIT :limit
        """
    )
    rows = (await db.execute(sql, params)).mappings().all()
    return [
        {
            "id": str(row["id"]),
            "title": row["title"],
            "content": row["content"],
            "source": row["source"],
            "source_id": str(row["source_id"]) if row["source_id"] else None,
            "score": float(row["score"]) if row["score"] is not None else None,
            # Back-compat: older callers treated this as keyword score.
            "distance": float(row["score"]) if row["score"] is not None else None,
        }
        for row in rows
    ]


async def _embed_search_knowledge(
    db: AsyncSession,
    settings: Settings,
    *,
    tenant_id: str,
    query: str,
    top_k: int = 5,
    source_ids: list[UUID] | None = None,
) -> list[dict]:
    try:
        vector = await embed_query(settings, query)
    except Exception:
        logger.exception("embed_query failed")
        vector = []
    if not vector:
        return []

    emb_literal = "[" + ",".join(str(float(x)) for x in vector) + "]"
    params: dict = {
        "tenant_id": tenant_id,
        "emb": emb_literal,
        "limit": max(1, min(int(top_k or 5), 20)),
    }
    source_filter = ""
    if source_ids:
        placeholders = []
        for i, sid in enumerate(source_ids):
            key = f"sid_{i}"
            placeholders.append(f"CAST(:{key} AS uuid)")
            params[key] = str(sid)
        source_filter = f"AND source_id IN ({', '.join(placeholders)})"

    sql = text(
        f"""
        SELECT id, title, content, source, source_id,
               (embedding <=> CAST(:emb AS vector)) AS distance
        FROM knowledge_chunks
        WHERE tenant_id = :tenant_id
          AND embedding IS NOT NULL
          {source_filter}
        ORDER BY embedding <=> CAST(:emb AS vector)
        LIMIT :limit
        """
    )
    rows = (await db.execute(sql, params)).mappings().all()
    return [
        {
            "id": str(row["id"]),
            "title": row["title"],
            "content": row["content"],
            "source": row["source"],
            "source_id": str(row["source_id"]) if row["source_id"] else None,
            "score": None,
            "distance": float(row["distance"]) if row["distance"] is not None else None,
        }
        for row in rows
    ]


async def retrieve_for_voice(
    db: AsyncSession,
    settings: Settings,
    *,
    tenant_id: str,
    query: str,
    top_k: int = 3,
    keyword_min_score: float | None = None,
    embed_max_distance: float | None = None,
    embed_timeout_ms: float | None = None,
    allow_embed: bool = True,
    source_ids: list[UUID] | None = None,
) -> list[dict]:
    """
    Hybrid retrieve-then-speak helper.

    1) Keyword (+ aliases). Keep hits with score >= min.
    2) If none/weak, try embeddings within timeout; keep distance <= max.
    3) Return [] when nothing passes — never nearest-garbage.
    """
    q = (query or "").strip()
    if not q or not tenant_id:
        return []

    min_score = float(
        keyword_min_score
        if keyword_min_score is not None
        else getattr(settings, "voice_kb_keyword_min_score", 3.0) or 3.0
    )
    max_dist = float(
        embed_max_distance
        if embed_max_distance is not None
        else getattr(settings, "voice_kb_embed_max_distance", 0.45) or 0.45
    )
    emb_timeout_ms = float(
        embed_timeout_ms
        if embed_timeout_ms is not None
        else getattr(settings, "voice_kb_embed_timeout_ms", 600.0) or 600.0
    )
    limit = max(1, min(int(top_k or 3), 10))

    # Source-filtered searches skip keyword preference (API parity).
    if not source_ids:
        try:
            kw_raw = await keyword_search_knowledge(
                db, tenant_id=tenant_id, query=q, top_k=max(limit, 5)
            )
        except Exception:
            logger.exception("keyword knowledge search failed")
            kw_raw = []
        kw_hits = [
            _normalize_hit(h, method="keyword")
            for h in kw_raw
            if keyword_hit_passes(h, min_score=min_score)
        ]
        if kw_hits:
            logger.info(
                "kb_hit method=keyword count=%s top_score=%s query=%s",
                len(kw_hits),
                kw_hits[0].get("score"),
                q[:80],
            )
            return kw_hits[:limit]
    else:
        kw_hits = []

    if not allow_embed:
        logger.info("kb_miss method=keyword_only query=%s", q[:80])
        return []

    try:
        emb_raw = await asyncio.wait_for(
            _embed_search_knowledge(
                db,
                settings,
                tenant_id=tenant_id,
                query=q,
                top_k=max(limit, 5),
                source_ids=source_ids,
            ),
            timeout=max(0.15, emb_timeout_ms / 1000.0),
        )
    except asyncio.TimeoutError:
        logger.warning(
            "kb_embed_timeout ms=%s query=%s", emb_timeout_ms, q[:80]
        )
        emb_raw = []
    except Exception:
        logger.exception("embed knowledge search failed")
        emb_raw = []

    emb_hits = [
        _normalize_hit(h, method="embed")
        for h in emb_raw
        if embed_hit_passes(h, max_distance=max_dist)
    ]
    if emb_hits:
        logger.info(
            "kb_hit method=embed count=%s top_distance=%s query=%s",
            len(emb_hits),
            emb_hits[0].get("distance"),
            q[:80],
        )
        return emb_hits[:limit]

    logger.info("kb_miss query=%s", q[:80])
    return []


async def search_knowledge(
    db: AsyncSession,
    settings: Settings,
    *,
    tenant_id: str,
    query: str,
    top_k: int = 5,
    source_ids: list[UUID] | None = None,
) -> list[dict]:
    """Thresholded hybrid search for tools/API (same gates as voice)."""
    return await retrieve_for_voice(
        db,
        settings,
        tenant_id=tenant_id,
        query=query,
        top_k=top_k,
        allow_embed=True,
        source_ids=source_ids,
    )


async def list_chunks(
    db: AsyncSession,
    *,
    tenant_id: str,
    limit: int = 100,
    source_id: UUID | None = None,
) -> list[KnowledgeChunk]:
    stmt = (
        select(KnowledgeChunk)
        .where(KnowledgeChunk.tenant_id == tenant_id)
        .order_by(KnowledgeChunk.created_at.desc())
        .limit(limit)
    )
    if source_id is not None:
        stmt = stmt.where(KnowledgeChunk.source_id == source_id)
    return list((await db.scalars(stmt)).all())


async def get_chunk(
    db: AsyncSession, *, tenant_id: str, chunk_id: UUID
) -> KnowledgeChunk | None:
    row = await db.get(KnowledgeChunk, chunk_id)
    if row is None or row.tenant_id != tenant_id:
        return None
    return row
