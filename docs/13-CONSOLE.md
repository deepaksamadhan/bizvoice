# 13 — Next.js Product Console (`web/`)

## What this is

A **SaaS Product Console** UI for BizVoice / BizChat / BizAgent.

- AuthGate + tenant switcher against FastAPI AuthContext
- Module pages for shipped M3–M20 backends (Agents, Knowledge, CRM + Sales, Inbox, Tickets, Campaigns, Workflows, Analytics, Website Chat, Integrations + Biz CRM preset, Tools, Conversations, Organization, Billing, Developers)
- Channel ops: Unified Inbox + handover, Website Chat widgets, Voice, Numbers, WhatsApp

## Run locally

```bash
cd BizVoice/web
npm install
npm run dev
```

Open http://localhost:3000

| Route | Purpose |
|-------|---------|
| `/` | Brand landing → enter console |
| `/login` | Email/password auth |
| `/app` | Dashboard + backend health |
| `/app/agent` | Agent Studio (versions / publish / bindings) |
| `/app/knowledge` | Knowledge sources + RAG search |
| `/app/conversations` | Platform conversations (read-only, M4) |
| `/app/integrations` | Integration connections / actions / logs (M5) |
| `/app/tools` | Tool registry + invocations (M6) |
| `/app/inbox` | Unified inbox (assign / status / reply / support handover) |
| `/app/tickets` | Support tickets list |
| `/app/tickets/[id]` | Ticket detail, notes, events |
| `/app/webchat` | Website chat widgets + embed key |
| `/app/voice` | Voice calls |
| `/app/numbers` | Phone numbers |
| `/app/whatsapp` | WhatsApp channel inbox + send |
| `/app/settings` | Tenant profile, kill switches, API keys |
| `/app/settings/access` | Members / roles / permissions |
| `/app/contacts` | CRM contacts list |
| `/app/contacts/[id]` | Contact detail, timeline, linked conversations |
| `/app/companies` | Companies |
| `/app/leads` | Sales leads |
| `/app/deals` | Deal board by pipeline stage |
| `/app/pipelines` | Pipelines and stages |
| `/app/calendar` | Calendar events |
| `/app/business` | Business profile |
| `/app/campaigns` | WhatsApp campaigns, recipients, dry/live run |
| `/app/workflows` | Workflow builder, publish, runs |
| `/app/analytics` | Cross-module summary (`analytics.read`) |
| `/app/settings/organization` | Org profile + add members |
| `/app/settings/billing` | Usage summary + plan stub |
| `/app/developers` | Outbound webhooks + marketplace catalog |

## Design

- HubSpot CRM Trellis–inspired console: charcoal `#333` sidebar + top chrome, gray `#F0F0F0` canvas, white object panels (`16px` radius)
- Primary CTA: deep teal `#00494B` pills; brand orange `#FF4800` for logo spark only
- Font: Lexend Deca (14px UI / 20px page titles)
- Tokens live in `web/src/app/globals.css`; shared primitives in `web/src/components/ui/`
- Agent skill: `.cursor/skills/bizvoice-trellis-theme/`

## API wiring

See **`17-CONSOLE-API-WIRING.md`** (C1–C5 + M8 module clients).

M1–M20 milestone surfaces are shipped; further product expansion needs a new approved milestone.

## Folder

```
BizVoice/web/          ← this Next.js app
BizVoice/docs/         ← product docs / roadmap
BizVoice/backend/      ← FastAPI (Python)
```
