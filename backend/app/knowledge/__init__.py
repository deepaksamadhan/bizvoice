"""Embeddings + pgvector search. See docs/07-DATABASE.md and docs/08-AGENT-TOOLS.md."""

from app.knowledge.ingest import ingest_documents
from app.knowledge.search import search_knowledge

__all__ = ["ingest_documents", "search_knowledge"]
