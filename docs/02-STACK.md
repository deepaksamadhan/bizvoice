# 02 — Stack

## Required

| Piece | Choice | Why |
|-------|--------|-----|
| Language | Python 3.11+ | Your learning goal + AI ecosystem |
| API | FastAPI | Async, OpenAPI, clean for products |
| Server | Uvicorn | Standard for FastAPI |
| Validation | Pydantic v2 | Request/response models |
| DB | PostgreSQL | Tenants + call logs + pgvector |
| ORM | SQLAlchemy 2.x | Modern Python standard |
| Migrations | Alembic | Schema versioning |
| LLM / Voice | OpenAI Python SDK | Realtime + embeddings |
| Telephony | Vobiz | DID + SIP trunk |
| Vectors | pgvector | Same approach as Biz CRM RAG |
| Config | pydantic-settings + `.env` | Typed env |
| HTTP client | httpx | Call CRM / OpenAI REST |
| WS client | websockets or openai SDK helpers | Realtime control channel |

## Recommended later

| Piece | Choice |
|-------|--------|
| Queue | Redis + ARQ or Celery | Outbound dials, ingest jobs |
| Observability | structlog + OpenTelemetry | Production |
| Tests | pytest + pytest-asyncio | |
| Lint | ruff + mypy | |

## Explicitly avoid (for v1)

- Django (heavier than needed for this API)  
- Mongo / Atlas Vector (extra store; use pgvector)  
- LangChain as a required dependency on day 1 (learn raw tool loop first)  
- Rewriting Biz CRM into Python  

## Local tools you need installed

1. Python 3.11+  
2. Docker Desktop (Postgres + pgvector image)  
3. ngrok (public HTTPS for OpenAI webhooks)  
4. Git  
5. Vobiz account + OpenAI account  

## Python packages (starting set)

```
fastapi
uvicorn[standard]
pydantic
pydantic-settings
sqlalchemy
alembic
asyncpg          # or psycopg[binary]
pgvector
openai
httpx
python-dotenv
websockets
```

Add Redis/Celery only when you hit Phase 5 outbound at scale.
