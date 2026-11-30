# BizVoice

**Sellable voice AI product** (Python) that:

1. Answers **inbound** calls via Vobiz + OpenAI Realtime  
2. Places **outbound** AI calls (later)  
3. Uses **shared knowledge** (pgvector) via tools  
4. Plugs into **Biz CRM** and can be sold to **other companies**

This folder is a **product repo**. Biz CRM (`biz_new_portal`) stays Node and **calls BizVoice over HTTP** — it does not own voice logic.

### Product Console (Next.js)

Static SaaS UI lives in [`web/`](web/):

```bash
cd web && npm install && npm run dev
```

→ http://localhost:3000 — landing + `/app` modules (Voice, WhatsApp, Agent, Knowledge, Settings).  
Details: [docs/13-CONSOLE.md](docs/13-CONSOLE.md)

### Backend (Python FastAPI)

API lives in [`backend/`](backend/):

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

→ http://localhost:8000/health · http://localhost:8000/docs  
Start coding from [docs/04-ROADMAP.md](docs/04-ROADMAP.md) Phase 0 → Phase 1.

---

## How to use these docs (important)

You code this yourself. Use AI only to:

- Explain a concept you don’t understand  
- Help write / debug a specific function  
- Review your code  

Do **not** ask AI to “build the whole product.” Follow the roadmap and check off tasks.

| Doc | Purpose |
|-----|---------|
| [docs/00-PRODUCT.md](docs/00-PRODUCT.md) | What you are building & what is out of scope |
| [docs/01-ARCHITECTURE.md](docs/01-ARCHITECTURE.md) | System design, tenants, CRM boundary |
| [docs/02-STACK.md](docs/02-STACK.md) | Python stack choices |
| [docs/03-FOLDER-STRUCTURE.md](docs/03-FOLDER-STRUCTURE.md) | Target repo layout (create as you go) |
| [docs/04-ROADMAP.md](docs/04-ROADMAP.md) | Step-by-step build order + checklists |
| [docs/05-VOBIZ-OPENAI.md](docs/05-VOBIZ-OPENAI.md) | Telephony + Realtime setup |
| [docs/06-API-CONTRACT.md](docs/06-API-CONTRACT.md) | APIs CRM and other companies will call |
| [docs/07-DATABASE.md](docs/07-DATABASE.md) | Tables / schemas |
| [docs/08-AGENT-TOOLS.md](docs/08-AGENT-TOOLS.md) | Voice agent tools (knowledge, CRM, transfer) |
| [docs/09-CRM-INTEGRATION.md](docs/09-CRM-INTEGRATION.md) | How Biz CRM plugs in |
| [docs/10-LEARNING-PATH.md](docs/10-LEARNING-PATH.md) | Python skills to practice while building |
| [docs/11-ENV-AND-SECRETS.md](docs/11-ENV-AND-SECRETS.md) | Environment variables |
| [docs/12-TESTING.md](docs/12-TESTING.md) | How to verify each phase |
| [docs/13-CONSOLE.md](docs/13-CONSOLE.md) | Next.js SaaS Product Console (`web/`) |

---

## Product family (context)

| Product | Role |
|---------|------|
| **BizChat** | WhatsApp (separate product — later) |
| **BizAgent** | Chat/tool agents (can share tools with Voice) |
| **BizFlow** | CRM automation / copilot |
| **BizVoice** | Phone AI (this repo) |
| **Biz Platform** | Tenants, billing, audit (shared later) |

For now, BizVoice can include a minimal `tenants` table so it is sellable without waiting for the full platform.

---

## Golden rules

1. **Python FastAPI** for this product.  
2. **CRM stays NestJS** — integrate via API/webhooks only.  
3. **pgvector** for knowledge (not Mongo, unless you decide later).  
4. **Suggest / log before full auto** for CRM write actions.  
5. **One tenant = one paying company**; isolate numbers and data.  
6. Ship in phases from [docs/04-ROADMAP.md](docs/04-ROADMAP.md).

---

## Official references

- Vobiz pricing: https://www.vobiz.ai/pricing/  
- Vobiz + OpenAI Realtime: https://www.vobiz.ai/docs/integrations/openai-realtime  
- Sample repo: https://github.com/vobiz-ai/Vobiz-Openai-Realtime  
- OpenAI Realtime / SIP: https://developers.openai.com/api/docs/guides/voice-sip  

---

## Status

- [ ] Phase 0 — repo skeleton  
- [ ] Phase 1 — inbound hello agent  
- [ ] Phase 2 — knowledge tool (pgvector)  
- [ ] Phase 3 — CRM lookup + call log webhook  
- [ ] Phase 4 — transfer to human  
- [ ] Phase 5 — outbound AI call  
- [ ] Phase 6 — multi-tenant SaaS console (minimal)  
# bizvoice
