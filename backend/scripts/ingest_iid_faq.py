#!/usr/bin/env python3
"""Ingest IID Website FAQ into the default tenant knowledge base."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqlalchemy import select

from app.config import get_settings
from app.db.session import AsyncSessionLocal
from app.knowledge.data.iid_website_faq import (
    SOURCE_DESCRIPTION,
    SOURCE_NAME,
    SOURCE_TYPE,
    iid_faq_documents,
)
from app.knowledge.ingest import get_or_create_source, ingest_documents


async def main() -> None:
    settings = get_settings()
    tenant_id = (settings.default_tenant_id or "t_local").strip()
    docs = iid_faq_documents()
    async with AsyncSessionLocal() as db:
        source = await get_or_create_source(
            db,
            tenant_id=tenant_id,
            name=SOURCE_NAME,
            source_type=SOURCE_TYPE,
            description=SOURCE_DESCRIPTION,
        )
        if source.description != SOURCE_DESCRIPTION:
            source.description = SOURCE_DESCRIPTION
            source.source_type = SOURCE_TYPE
        await db.flush()
        rows = await ingest_documents(
            db,
            settings,
            tenant_id=tenant_id,
            documents=docs,
            source_id=source.id,
            replace_source=True,
        )
        print(
            f"Ingested {len(rows)} chunks into source={source.id!s} "
            f"tenant={tenant_id!r} name={SOURCE_NAME!r}"
        )
        # Spot-check count
        from app.db.models.knowledge_chunk import KnowledgeChunk

        n = await db.scalar(
            select(KnowledgeChunk.id)
            .where(
                KnowledgeChunk.tenant_id == tenant_id,
                KnowledgeChunk.source_id == source.id,
            )
            .limit(1)
        )
        print("ok sample_chunk", bool(n))


if __name__ == "__main__":
    asyncio.run(main())
