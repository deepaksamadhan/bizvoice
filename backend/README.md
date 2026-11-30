# BizVoice Backend (Python)

FastAPI service for Voice AI (Vobiz + OpenAI Realtime), knowledge tools, and CRM webhooks.

Follow product docs in `../docs/` — especially:

- [04-ROADMAP.md](../docs/04-ROADMAP.md) — code phase by phase  
- [02-STACK.md](../docs/02-STACK.md) — packages  
- [11-ENV-AND-SECRETS.md](../docs/11-ENV-AND-SECRETS.md) — env vars  

## Quick start (Phase 0)

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env

# optional: Postgres + pgvector
docker compose up -d

uvicorn app.main:app --reload --port 8000
```

Open:

- http://localhost:8000/health  
- http://localhost:8000/docs  

## Layout

```
app/
  main.py          # FastAPI app
  config.py        # settings from .env
  api/             # HTTP routes
  voice/           # Realtime accept + session (Phase 1+)
  tools/           # Agent tools (Phase 2+)
  knowledge/       # embeddings + pgvector (Phase 2+)
  integrations/    # OpenAI / Vobiz / CRM clients
  tenancy/         # DID → tenant
  db/              # SQLAlchemy + models
scripts/           # one-off ingest / smoke tests
tests/
```

## Your coding path

1. Confirm `/health` works  
2. Phase 1 — OpenAI webhook + accept call (`docs/05-VOBIZ-OPENAI.md`)  
3. Phase 2 — `search_knowledge` + pgvector  
4. Wire console at `../web` to this API later  

AI should only help you write/debug small pieces — not generate the whole product.
