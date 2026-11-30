# 04 — Roadmap (historical voice learning path)

> **Superseded for SaaS sequencing.**  
> Use **[20-MASTER-ARCHITECTURE.md](20-MASTER-ARCHITECTURE.md)** for product modules and M2.4–M20.  
> Use **[21-MILESTONE-STATUS.md](21-MILESTONE-STATUS.md)** for what is actually done vs scaffold.  
> Approve **one** master milestone at a time; do not treat this file’s Phase checklist as the SaaS backlog.

The phases below remain useful as **ops / learning guidance** for OpenAI Realtime + Vobiz voice (inbound → tools → transfer → outbound). They are not a license to expand CRM, campaigns, or Agent Studio outside approved milestones.

---

## Phase 0 — Skeleton (1–2 days)

**Goal:** App boots; Postgres runs; health OK.

- [ ] Create `pyproject.toml` or `requirements.txt` with stack from `02-STACK.md`
- [ ] Create `app/main.py` with FastAPI + `/health`
- [ ] Create `app/config.py` with pydantic-settings
- [ ] Add `docker-compose.yml` (Postgres + pgvector image)
- [ ] Add `.env.example` (see `11-ENV-AND-SECRETS.md`)
- [ ] Add `.gitignore` (never commit `.env`)
- [ ] Run: `uvicorn app.main:app --reload` → open `/docs`

**Done when:** Browser shows OpenAPI docs and `/health` returns `{"status":"ok"}`.

---

## Phase 1 — Inbound hello agent (3–5 days)

**Goal:** Dial Vobiz number → AI greets. No CRM, no vectors yet.

Study first (read, don’t only skim):

- https://www.vobiz.ai/docs/integrations/openai-realtime  
- Sample: https://github.com/vobiz-ai/Vobiz-Openai-Realtime  

Checklist:

- [ ] Vobiz account; note Auth ID / Token  
- [ ] OpenAI Project ID (`proj_…`)  
- [ ] Origination URI: `sip:proj_…@sip.api.openai.com:5061` (TLS)  
- [ ] Inbound trunk: TLS + **secure/SRTP on**  
- [ ] Assign DID to trunk  
- [ ] OpenAI webhook: `realtime.call.incoming` → ngrok HTTPS URL  
- [ ] Implement webhook route: verify signature  
- [ ] On real call: accept with model + instructions + voice  
- [ ] Open control WebSocket; send greeting via `response.create`  
- [ ] Log call_id to console  

**Done when:** You hear the greeting on a live call.

**Common bugs:** missing `:5061`, SRTP off (silent call), Project ID mismatch, ngrok URL not updated.

---

## Phase 2 — Knowledge tool + pgvector (4–6 days)

**Goal:** Caller asks FAQ → agent uses `search_knowledge` → grounded answer.

- [ ] Alembic + table `knowledge_chunks` (embedding column via pgvector)  
- [ ] `embed.py` using `text-embedding-3-small`  
- [ ] Script `scripts/ingest_faq.py` (10–20 FAQ chunks for one tenant)  
- [ ] `search.py` → top-k cosine / vector distance  
- [ ] Register tool `search_knowledge` in Realtime `session.update`  
- [ ] On `function_call`: run search → `function_call_output` → `response.create`  
- [ ] Prompt: “Only answer from tool results; else say you don’t know”  

**Done when:** A question answerable only from your FAQ is answered correctly; unknown questions refuse or offer transfer.

---

## Phase 3 — Call log + CRM hook (3–5 days)

**Goal:** Persist calls; notify Biz CRM.

- [ ] Tables: `tenants`, `voice_numbers`, `voice_calls`, `voice_messages`  
- [ ] Resolve tenant by DID on inbound  
- [ ] Save start/end, duration, transcripts if enabled  
- [ ] Config `CRM_BASE_URL` + service token  
- [ ] On call end: `POST` webhook to CRM (payload in `06-API-CONTRACT.md`)  
- [ ] Optional tool `lookup_customer` calling CRM by caller phone  

**Done when:** After a call, DB has a row; CRM receives webhook (or mockbin/webhook.site for testing).

---

## Phase 4 — Transfer to human (2–3 days)

**Goal:** “Talk to agent” → REFER to human number.

- [ ] Tool `transfer_to_human`  
- [ ] Config per tenant: `transfer_target` E.164  
- [ ] Call OpenAI refer endpoint with `tel:+91…`  
- [ ] Log transfer reason on `voice_calls`  

**Done when:** Live transfer connects (or clears only if target can’t receive — then fix target).

---

## Phase 5 — Outbound AI call (4–7 days)

**Goal:** API to dial a customer with same agent brain.

- [ ] Read Vobiz Make Call API docs  
- [ ] `POST /v1/outbound/calls` (tenant API key)  
- [ ] Wire answer flow to same session/tools  
- [ ] CRM button later: “AI Call” → this API  

**Done when:** API triggers call; customer hears AI; log stored.

---

## Phase 6 — Multi-tenant product hardening (1–2 weeks)

**Goal:** Sellable boundaries.

- [ ] API keys per tenant  
- [ ] Per-tenant DID, prompt, transfer number, knowledge filter  
- [ ] Rate limits / kill switch `voice_enabled`  
- [ ] Minimal admin routes (or simple HTML later)  
- [ ] Audit log for tool calls  

**Done when:** Two tenants, two numbers, isolated knowledge; second tenant API key cannot read first tenant calls.

---

## After BizVoice MVP

Only then:

1. Extract shared knowledge service for BizChat / BizAgent  
2. Add Biz CRM Lead Detail “AI Call” button  
3. Product Console UI (separate frontend)  

---

## Weekly rhythm (suggested)

| Day | Focus |
|-----|--------|
| Mon–Tue | Read docs + implement one vertical slice |
| Wed | Test live call / tool |
| Thu | Hardening + logging |
| Fri | Write 5 lines in a personal `LEARNINGS.md` (what broke, what you fixed) |

Expertise comes from **debugging live calls**, not from generating a full repo once.
