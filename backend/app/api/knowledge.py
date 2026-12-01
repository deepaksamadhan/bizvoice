"""Knowledge sources, ingest, search, and chunk APIs (M7)."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import AuthContext, get_auth_context
from app.auth.rbac import require_permission
from app.config import Settings, get_settings
from app.db.models.knowledge_chunk import KnowledgeChunk
from app.db.models.knowledge_source import KnowledgeSource
from app.deps import get_db
from app.knowledge.fetch_url import fetch_url_document
from app.knowledge.ingest import ingest_documents
from app.knowledge.search import get_chunk, list_chunks, search_knowledge

router = APIRouter(prefix="/v1/knowledge", tags=["knowledge"])

_SOURCE_TYPES = frozenset({"faq", "sop", "policy", "document", "website"})


class KnowledgeDoc(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    text: str = Field(..., min_length=1)
    source: str = Field(default="faq", max_length=64)


class IngestRequest(BaseModel):
    documents: list[KnowledgeDoc] = Field(..., min_length=1)
    source_id: UUID | None = None
    replace_source: bool = False


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=20)
    source_ids: list[UUID] | None = None


class SourceCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    source_type: str = Field(default="document", max_length=64)
    description: str | None = None
    status: str = Field(default="active", max_length=32)
    metadata: dict | None = None


class SourceUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=128)
    source_type: str | None = Field(default=None, max_length=64)
    description: str | None = None
    status: str | None = Field(default=None, max_length=32)
    metadata: dict | None = None


class SourceIngestRequest(BaseModel):
    documents: list[KnowledgeDoc] = Field(..., min_length=1)
    replace: bool = False


class UrlIngestRequest(BaseModel):
    url: str = Field(..., min_length=8, max_length=2048)
    title: str | None = Field(default=None, max_length=255)
    replace: bool = False


def _source_item(s: KnowledgeSource, *, chunk_count: int | None = None) -> dict:
    return {
        "id": str(s.id),
        "name": s.name,
        "source_type": s.source_type,
        "status": s.status,
        "description": s.description,
        "metadata": s.metadata_json,
        "chunk_count": chunk_count,
        "created_at": s.created_at.isoformat() if s.created_at else None,
        "updated_at": s.updated_at.isoformat() if s.updated_at else None,
    }


def _chunk_item(r: KnowledgeChunk) -> dict:
    return {
        "id": str(r.id),
        "title": r.title,
        "source": r.source,
        "source_id": str(r.source_id) if r.source_id else None,
        "content": r.content,
        "has_embedding": r.embedding is not None,
        "created_at": r.created_at.isoformat() if r.created_at else None,
    }


async def _get_source(
    db: AsyncSession, source_id: UUID, tenant_id: str
) -> KnowledgeSource:
    row = await db.get(KnowledgeSource, source_id)
    if row is None or row.tenant_id != tenant_id:
        raise HTTPException(status_code=404, detail="Knowledge source not found")
    return row


@router.get("/sources")
async def list_sources(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "knowledge.read")
    rows = (
        await db.scalars(
            select(KnowledgeSource)
            .where(KnowledgeSource.tenant_id == ctx.tenant_id)
            .order_by(KnowledgeSource.created_at.desc())
        )
    ).all()
    counts = dict(
        (
            await db.execute(
                select(KnowledgeChunk.source_id, func.count())
                .where(
                    KnowledgeChunk.tenant_id == ctx.tenant_id,
                    KnowledgeChunk.source_id.is_not(None),
                )
                .group_by(KnowledgeChunk.source_id)
            )
        ).all()
    )
    return {
        "items": [
            _source_item(s, chunk_count=int(counts.get(s.id, 0))) for s in rows
        ]
    }


@router.post("/sources")
async def create_source(
    payload: SourceCreate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "knowledge.write")
    name = payload.name.strip()
    existing = await db.scalar(
        select(KnowledgeSource).where(
            KnowledgeSource.tenant_id == ctx.tenant_id,
            KnowledgeSource.name == name,
        )
    )
    if existing:
        raise HTTPException(status_code=409, detail="Source name already exists")
    stype = (payload.source_type or "document").strip()
    if stype not in _SOURCE_TYPES:
        stype = "document"
    row = KnowledgeSource(
        tenant_id=ctx.tenant_id,
        name=name,
        source_type=stype,
        status=(payload.status or "active").strip(),
        description=payload.description,
        metadata_json=payload.metadata or {},
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return _source_item(row, chunk_count=0)


@router.patch("/sources/{source_id}")
async def update_source(
    source_id: UUID,
    payload: SourceUpdate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "knowledge.write")
    row = await _get_source(db, source_id, ctx.tenant_id)
    data = payload.model_dump(exclude_unset=True)
    if "name" in data and data["name"]:
        data["name"] = str(data["name"]).strip()
    if "source_type" in data and data["source_type"]:
        stype = str(data["source_type"]).strip()
        if stype not in _SOURCE_TYPES:
            raise HTTPException(status_code=400, detail="Invalid source_type")
        data["source_type"] = stype
    if "metadata" in data:
        data["metadata_json"] = data.pop("metadata") or {}
    for key, value in data.items():
        setattr(row, key, value)
    row.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(row)
    return _source_item(row)


@router.delete("/sources/{source_id}")
async def delete_source(
    source_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "knowledge.write")
    row = await _get_source(db, source_id, ctx.tenant_id)
    await db.delete(row)
    await db.commit()
    return {"ok": True}


@router.post("/sources/{source_id}/ingest")
async def ingest_into_source(
    source_id: UUID,
    payload: SourceIngestRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    await require_permission(ctx, db, "knowledge.write")
    await _get_source(db, source_id, ctx.tenant_id)
    try:
        rows = await ingest_documents(
            db,
            settings,
            tenant_id=ctx.tenant_id,
            documents=[d.model_dump() for d in payload.documents],
            source_id=source_id,
            replace_source=payload.replace,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Ingest failed: {exc}") from exc
    return {
        "ok": True,
        "count": len(rows),
        "source_id": str(source_id),
        "replaced": payload.replace,
        "items": [_chunk_item(r) for r in rows],
    }


@router.post("/sources/{source_id}/ingest-url")
async def ingest_url_into_source(
    source_id: UUID,
    payload: UrlIngestRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """Fetch a public webpage, extract text, chunk + embed into the source."""
    await require_permission(ctx, db, "knowledge.write")
    source = await _get_source(db, source_id, ctx.tenant_id)
    try:
        page = await fetch_url_document(payload.url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=502, detail=f"Failed to fetch URL: {exc}"
        ) from exc

    title = (payload.title or page["title"] or "Web page").strip()[:255]
    docs = [{"title": title, "text": page["text"], "source": "website"}]
    try:
        rows = await ingest_documents(
            db,
            settings,
            tenant_id=ctx.tenant_id,
            documents=docs,
            source_id=source_id,
            replace_source=payload.replace,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Ingest failed: {exc}") from exc

    meta = dict(source.metadata_json or {})
    meta["last_url"] = page["url"]
    meta["last_url_title"] = title
    meta["last_fetched_at"] = datetime.now(timezone.utc).isoformat()
    source.metadata_json = meta
    if source.source_type == "document":
        source.source_type = "website"
    source.updated_at = datetime.now(timezone.utc)
    await db.commit()

    return {
        "ok": True,
        "count": len(rows),
        "source_id": str(source_id),
        "replaced": payload.replace,
        "url": page["url"],
        "title": title,
        "items": [_chunk_item(r) for r in rows],
    }


@router.get("")
async def list_knowledge(
    ctx: AuthContext = Depends(get_auth_context),
    limit: int = Query(default=100, ge=1, le=500),
    source_id: UUID | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "knowledge.read")
    rows = await list_chunks(
        db, tenant_id=ctx.tenant_id, limit=limit, source_id=source_id
    )
    return {"items": [_chunk_item(r) for r in rows]}


@router.post("/ingest")
async def ingest(
    payload: IngestRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """Legacy-compatible ingest; optionally targets a source_id."""
    await require_permission(ctx, db, "knowledge.write")
    try:
        rows = await ingest_documents(
            db,
            settings,
            tenant_id=ctx.tenant_id,
            documents=[d.model_dump() for d in payload.documents],
            source_id=payload.source_id,
            replace_source=payload.replace_source,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Ingest failed: {exc}") from exc
    return {
        "ok": True,
        "count": len(rows),
        "items": [_chunk_item(r) for r in rows],
    }


@router.post("/search")
async def search(
    payload: SearchRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    await require_permission(ctx, db, "knowledge.read")
    try:
        hits = await search_knowledge(
            db,
            settings,
            tenant_id=ctx.tenant_id,
            query=payload.query,
            top_k=payload.top_k,
            source_ids=payload.source_ids,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Search failed: {exc}") from exc
    return {"hits": hits}


@router.delete("/{chunk_id}")
async def delete_chunk(
    chunk_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    await require_permission(ctx, db, "knowledge.write")
    row = await get_chunk(db, tenant_id=ctx.tenant_id, chunk_id=chunk_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Chunk not found")
    await db.delete(row)
    await db.commit()
    return {"ok": True}
