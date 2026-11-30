# 18 — Voice + WhatsApp + platform expand

> **Governance:** [20-MASTER-ARCHITECTURE.md](20-MASTER-ARCHITECTURE.md) · [21-MILESTONE-STATUS.md](21-MILESTONE-STATUS.md)  
> Features below are **live channel/ops paths** or **scaffolds**. Scaffold ≠ milestone complete (M9/M14/M16). Console core (M8) demotes scaffold nav under Preview.

## Channel / ops (preserve)

| Area | Status | Milestone note |
|------|--------|----------------|
| WhatsApp inbox, send, templates, status webhooks | Live | M2.5 Secure WhatsApp **Done** |
| Inbound Realtime voice + transcript persist | Live | Preserve OpenAI + Vobiz |
| Voice numbers CRUD | Live | |
| Outbound dial `POST /v1/outbound/calls` | Live prototype | Not Campaign Engine (M14) |
| Call transfer REFER + tool | Live prototype | Not Support product (M13) |
| CRM call-completed webhook on hangup | Live stub | Not Integration Engine (M5) |
| Refresh tokens | Live | Auth ops; SSO still docs-only |

## Scaffolds from `0006` (not milestone-complete)

| Area | Status | Completes under |
|------|--------|-----------------|
| Knowledge sources + pgvector search | Done (M7) | M7 |
| Agents versions / publish / channel links / tools | Done (M3) | M3 |
| Contacts / calendar / business | Scaffold | M9 |
| Campaigns row CRUD | Scaffold | M14 |
| Analytics summary | Scaffold | M16 |

## Console

- Sidebar “Soon” badges removed; pages talk to live APIs where scaffolds exist
- Do not expand these UIs into full CRM/Campaign/Agent Studio products without milestone approval

## Migration

```bash
cd backend
ALEMBIC_ALLOW_LIVE=1 alembic upgrade head   # head includes 0011_knowledge_sources
```

Live cutover of further migrations still requires explicit approval.
