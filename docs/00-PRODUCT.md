# 00 — Product definition

> **Canonical architecture & SaaS roadmap:** [20-MASTER-ARCHITECTURE.md](20-MASTER-ARCHITECTURE.md)  
> **Milestone completion reality:** [21-MILESTONE-STATUS.md](21-MILESTONE-STATUS.md)

## One-sentence pitch

BizVoice is a multi-tenant **unified AI customer engagement + native CRM** SaaS: voice, WhatsApp, agents, knowledge, and business workflows under one tenant context.

## Who buys it

1. **Internal:** Biz CRM (IID / NEED / Gramodyam companies) as the first Integration Engine customer  
2. **External:** Other companies who want branded AI communication + CRM without owning telephony/messaging stacks  

## Strategic shape (from master architecture)

- Native CRM is first-class; external CRMs integrate via the Integration Engine  
- WhatsApp remains a Meta channel adapter; Voice preserves OpenAI Realtime + Vobiz  
- AI providers are interchangeable through a provider abstraction  
- IID is tenant configuration, not a code branch  

## Historical v1 voice MVP criteria (still valuable)

| # | Criterion |
|---|-----------|
| 1 | Dial DID → AI greets in &lt; 5s |
| 2 | Ask FAQ → answer from knowledge (not hallucination-only) |
| 3 | Say “talk to human” → transfer works |
| 4 | Call end → row in `voice_calls` + optional CRM webhook |
| 5 | Second tenant cannot see first tenant’s data |

## Development rules (summary)

- Approve **one milestone at a time**; implement only that scope  
- Alembic + disposable test DBs; no live cutover without approval  
- Incremental evolution; no full rewrite  
- See [20-MASTER-ARCHITECTURE.md](20-MASTER-ARCHITECTURE.md) §10 for the full rule set  
