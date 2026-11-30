"""Ingest FAQ / SOP documents into knowledge_chunks with embeddings."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.db.models.knowledge_chunk import KnowledgeChunk
from app.db.models.knowledge_source import KnowledgeSource
from app.knowledge.embeddings import embed_texts


def _chunk_text(text: str, *, max_chars: int = 1200) -> list[str]:
    body = (text or "").strip()
    if not body:
        return []
    if len(body) <= max_chars:
        return [body]
    parts: list[str] = []
    paragraphs = [p.strip() for p in body.split("\n\n") if p.strip()]
    buf = ""
    for para in paragraphs or [body]:
        if not buf:
            buf = para
        elif len(buf) + 2 + len(para) <= max_chars:
            buf = f"{buf}\n\n{para}"
        else:
            parts.append(buf)
            buf = para
        while len(buf) > max_chars:
            parts.append(buf[:max_chars])
            buf = buf[max_chars:].lstrip()
    if buf:
        parts.append(buf)
    return parts


async def get_or_create_source(
    db: AsyncSession,
    *,
    tenant_id: str,
    name: str,
    source_type: str | None = None,
    description: str | None = None,
) -> KnowledgeSource:
    label = (name or "faq").strip() or "faq"
    row = await db.scalar(
        select(KnowledgeSource).where(
            KnowledgeSource.tenant_id == tenant_id,
            KnowledgeSource.name == label,
        )
    )
    if row is not None:
        return row
    stype = (source_type or label).strip() or "document"
    if stype not in {"faq", "sop", "policy", "document", "website"}:
        stype = "document"
    row = KnowledgeSource(
        tenant_id=tenant_id,
        name=label,
        source_type=stype,
        status="active",
        description=description,
    )
    db.add(row)
    await db.flush()
    return row


async def ingest_documents(
    db: AsyncSession,
    settings: Settings,
    *,
    tenant_id: str,
    documents: list[dict[str, Any]],
    source_id: UUID | None = None,
    replace_source: bool = False,
) -> list[KnowledgeChunk]:
    source_row: KnowledgeSource | None = None
    if source_id is not None:
        source_row = await db.get(KnowledgeSource, source_id)
        if source_row is None or source_row.tenant_id != tenant_id:
            raise ValueError("Knowledge source not found")
        if replace_source:
            await db.execute(
                delete(KnowledgeChunk).where(
                    KnowledgeChunk.tenant_id == tenant_id,
                    KnowledgeChunk.source_id == source_row.id,
                )
            )

    prepared: list[tuple[KnowledgeSource, str, str]] = []
    for doc in documents:
        title = str(doc.get("title") or "Untitled").strip() or "Untitled"
        text = str(doc.get("text") or doc.get("content") or "").strip()
        if source_row is not None:
            src = source_row
        else:
            label = str(doc.get("source") or "faq").strip() or "faq"
            src = await get_or_create_source(
                db, tenant_id=tenant_id, name=label, source_type=label
            )
        for i, piece in enumerate(_chunk_text(text)):
            chunk_title = title if i == 0 else f"{title} ({i + 1})"
            prepared.append((src, chunk_title, piece))

    if not prepared:
        return []

    vectors = await embed_texts(settings, [c[2] for c in prepared])
    rows: list[KnowledgeChunk] = []
    for (src, title, content), embedding in zip(prepared, vectors, strict=False):
        row = KnowledgeChunk(
            tenant_id=tenant_id,
            source_id=src.id,
            source=src.source_type or src.name,
            title=title,
            content=content,
            embedding=embedding or None,
        )
        db.add(row)
        rows.append(row)
    await db.commit()
    for row in rows:
        await db.refresh(row)
    return rows
