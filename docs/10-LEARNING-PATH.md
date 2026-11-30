# 10 — Python learning path (while building BizVoice)

Goal: become strong in **production Python**, not only tutorials.

## Skills map by phase

| Phase | Skills you practice |
|-------|---------------------|
| 0 | venv, packaging, FastAPI routes, pydantic-settings, Docker Compose |
| 1 | webhooks, signatures, background tasks, WebSockets, async |
| 2 | SQLAlchemy, Alembic, pgvector, embeddings, similarity search |
| 3 | httpx clients, retries, JSON contracts, multi-tenant queries |
| 4 | tool/function calling design, call control APIs |
| 5 | outbound telephony APIs, idempotency, job queues |
| 6 | API keys, hashing, rate limits, audit logs |

## Study order (external)

1. FastAPI official tutorial (first half)  
2. Pydantic v2 models  
3. SQLAlchemy 2.0 style queries  
4. asyncio basics (`async def`, `await`, create_task)  
5. OpenAI Python SDK + Realtime events  
6. pgvector quickstart  

## How to use AI while learning

**Good prompts**

- “Explain why OpenAI webhook signature failed with this header set”  
- “Review this FastAPI route for tenant isolation bugs”  
- “Show a minimal SQLAlchemy pgvector cosine query for 1536-d embeddings”  
- “What’s wrong with my Realtime tool response sequence?”  

**Bad prompts**

- “Build the entire BizVoice app”  
- “Generate all files for Phase 1–6”  
- “Replace my code with a full working clone”  

## Personal discipline

After each phase, write `LEARNINGS.md` entries:

```md
## YYYY-MM-DD Phase N
- What I built:
- What broke:
- Root cause:
- What I understand now:
```

## Milestone: you are “dangerous” at Python when you can

- Explain inbound SIP → Realtime → tools without notes  
- Add a new tool in &lt; 1 hour  
- Debug a silent call using Vobiz CDR + your logs  
- Onboard a second tenant without copying the DB by hand  
