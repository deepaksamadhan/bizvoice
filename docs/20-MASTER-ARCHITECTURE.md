# BIZVOICE — MASTER PRODUCT ARCHITECTURE & ROADMAP

**Document Type:** Product & Technical Architecture  
**Product Direction:** Unified AI Customer Engagement + Native CRM SaaS  
**Architecture:** Multi-tenant, API-first, modular platform  
**Backend:** Python / FastAPI  
**Frontend:** Next.js / TypeScript  
**Database:** PostgreSQL + pgvector  
**Status:** Strategic architecture approved; implementation remains milestone-based

**Canonical status of each milestone:** see [21-MILESTONE-STATUS.md](21-MILESTONE-STATUS.md).

---

## 1. Product Vision

BizVoice is a unified AI-powered customer engagement and business management SaaS platform.

It combines:

- AI-powered customer communication
- Omnichannel messaging and voice
- Native CRM
- Sales and lead management
- Marketing campaigns
- Customer support
- Workflow automation
- External business integrations
- Analytics and billing

The platform should allow businesses to manage their complete customer lifecycle from one system.

**Core principle:** One platform, one customer context, one CRM, multiple communication channels and configurable AI agents.

## 2. Strategic Product Decisions

1. BizVoice will be a unified platform inspired by Gupshup and HubSpot capabilities.
2. BizVoice will have its own native CRM.
3. External CRM integrations will also be supported.
4. AI providers will be interchangeable through a provider abstraction.
5. OpenAI Realtime and existing Vobiz functionality must be preserved.
6. WhatsApp remains an independent channel adapter using Meta Business APIs.
7. IID will be the first external business integration, not a platform-specific code branch.
8. All business data must be tenant-scoped.
9. Existing code must evolve incrementally; no full rewrite.
10. Database changes must use Alembic and disposable test databases during development.

## 3. Core Product Modules

### A. AI Workspace
- AI agent management
- Agent Studio
- Provider/model configuration
- Prompt and instruction management
- Agent versioning
- Tool permissions
- Knowledge assignment
- Voice and language configuration
- Agent testing and publishing

### B. Omnichannel Communication
- WhatsApp Business
- AI Voice
- Website Chat
- SMS
- RCS
- Email
- Instagram messaging
- Unified inbox
- Human handover
- Templates and delivery reports

### C. Native CRM
- Contacts
- Companies
- Leads
- Deals
- Pipelines
- Activities
- Tasks
- Meetings
- Tickets
- Customer timeline
- Segmentation
- Custom fields

### D. Marketing & Campaigns
- WhatsApp campaigns
- SMS campaigns
- Email campaigns
- Customer segments
- Scheduling
- Template management
- Campaign analytics
- Conversion tracking

### E. Workflow Automation
- Triggers
- Conditions
- If/Else
- Delays
- AI agent actions
- CRM actions
- Messaging actions
- API actions
- Human assignment
- Workflow execution history

### F. Customer Support
- Tickets
- Support teams
- Agent assignment
- SLA
- Internal notes
- AI response suggestions
- Escalation
- Conversation handover

### G. Integrations
- REST API connections
- Bearer/API-key authentication
- OAuth2 later
- Request and response schemas
- Response mapping
- Test connection
- Action execution
- Audit logs
- SSRF protection
- Credential encryption

### H. Administration
- Organizations
- Tenants/workspaces
- Users and memberships
- RBAC
- API keys
- Usage
- Billing
- Security
- Audit logs

## 4. Target Architecture

```
Product Console (Next.js)
    |
Platform API (FastAPI)
    |
    +-- Authentication & Tenant Context
    +-- CRM Engine
    +-- Conversation Engine
    +-- AI Agent Runtime
    +-- Campaign Engine
    +-- Workflow Engine
    +-- Knowledge Engine
    +-- Integration Engine
    +-- Customer Support Engine
    |
Channel & Provider Adapters
    |
    +-- WhatsApp / Meta
    +-- Voice / Vobiz / OpenAI Realtime
    +-- Website Chat
    +-- SMS / RCS / Email
    +-- OpenAI / Llama / Other AI Providers
    |
Shared Data & Infrastructure
    |
    +-- PostgreSQL
    +-- pgvector
    +-- Redis
    +-- Object Storage
    +-- Background Workers
```

## 5. Core Architecture Rules

### Multi-tenancy
- Organization and tenant/workspace are separate concepts.
- Every customer business record belongs to a tenant.
- Every tenant-scoped operation requires trusted AuthContext.
- Never trust a client-supplied tenant_id as authorization.
- Cross-tenant access must fail.

### AI Runtime
- All channels share the same agent configuration and business context.
- Model providers are selected through a provider abstraction.
- The model never executes arbitrary HTTP requests.
- Tools must be registered, authorized and schema-validated.
- Tool calls must be logged and auditable.

### CRM
- Native BizVoice CRM is the default customer data system.
- Contacts should be shared across channels.
- Conversations and activities should appear in a customer timeline.
- External CRM synchronization must use the Integration Engine.

### Channels
- Channel adapters handle provider-specific transport.
- Business logic belongs in shared services.
- Existing WhatsApp and Voice behavior must be preserved.
- Channel-independent conversations should be introduced incrementally.

### Security
- Encrypt credentials at rest.
- Redact secrets from logs.
- Protect APIs using JWT or appropriately scoped API keys.
- Enforce RBAC.
- Apply rate limits.
- Validate external integration hosts and prevent SSRF.
- Preserve provider-specific webhook signature verification.

## 6. Target Database Domains

Platform:
- organizations
- tenants
- users
- memberships
- api_keys

CRM:
- contacts
- companies
- leads
- deals
- pipelines
- activities
- tasks
- tickets

Agents:
- agents
- agent_versions
- agent_channel_links
- agent_tool_bindings

Communication:
- channels
- conversations
- messages
- participants
- channel_accounts

Knowledge:
- knowledge_sources
- knowledge_chunks

Integrations:
- integration_connections
- integration_actions
- integration_action_logs

Automation:
- campaigns
- campaign_recipients
- workflows
- workflow_versions
- workflow_runs

Operations:
- usage_events
- audit_logs
- subscriptions

All future entities must be designed with tenant isolation and reviewed Alembic migrations.

## 7. Completed Implementation

Backend:
- M1: Alembic and tenant hygiene.
- M2.1: Authentication schema.
- M2.2: Argon2id password hashing and JWT authentication.
- M2.3: AuthContext and tenant authorization.
- M2.4: API key generation and authentication (verified — see [21-MILESTONE-STATUS.md](21-MILESTONE-STATUS.md)).
- M2.5: Secure WhatsApp sending (webhook signatures, credential scoping, kill switch, redaction).
- M2.6: Security hardening (credential encryption at rest, rate limits, CORS, security headers, audit logs).
- M3: First-class AI agents (`0007_agent_studio`) — versions, channel links, tool bindings, publish; voice resolves published tools.
- M4: Channel-independent Conversation Engine (`0008_conversation_engine`) — platform conversations/messages + dual-write from WhatsApp/Voice.
- M5: Integration Engine (`0009_integration_engine`) — connections/actions/logs, SSRF-safe dispatch; CRM notify via engine + legacy fallback.
- M6: Tool Registry (`0010_tool_registry`) — registered tools + invocation audit; voice execution through registry.
- M7: Knowledge/RAG (`0011_knowledge_sources`) — sources, source-scoped ingest/search, pgvector HNSW.
- M9: Native CRM foundation (`0012_m9_crm_foundation`) — companies, contact identity, activities/timeline; channel dual-write links contacts.
- M10: CRM Sales Engine (`0013_m10_sales_engine`) — pipelines/stages, leads, deals + stage moves.
- M11: Unified Inbox (`0014_m11_unified_inbox`) — human assignee; platform PATCH/reply; WA reply routing without rewriting channel stacks.
- M12: Website Chat (`0015_m12_website_chat`) — widgets/sessions; public HTTP poll API; dual-write `channel=website`; inbox reply.
- M17: IID as tenant config (`0020_m17_iid_tenant_config`) — Biz CRM preset via Integration Engine; new action keys `voice.customer_lookup`, `crm.lead_sync`.
- M18: Org / Team admin (`0021_m18_org_admin`) — organization read/update, org tenants, add member by email; `organizations.read/write`.
- M18: Org / Team admin (`0021_m18_org_admin`) — organization read/update, org tenants, add member by email; `organizations.read/write`.

Frontend:
- M1: Central API client, environment configuration and live health dashboard.
- M3: Agents console — draft / publish / channels / tool bindings.
- M7: Knowledge console — sources list + scoped ingest/search.
- M8: Product Console core — nav IA; Integrations / Tools / platform Conversations pages; scaffolds demoted to Preview.
- M9: CRM console — Contacts detail/timeline, Companies; CRM nav group.
- M10: Sales console — Leads, Deals board, Pipelines.
- M11: Unified Inbox console — `/app/inbox` assign/status/WA reply.
- M12: Website Chat widgets console + embed snippet.

These are reported completed milestones. Do not recreate or rewrite them.

Live completion detail (including scaffolds vs done) lives in [21-MILESTONE-STATUS.md](21-MILESTONE-STATUS.md).

## 8. Remaining Development Roadmap

M3 — First-class AI Agent entity *(done — see [21-MILESTONE-STATUS.md](21-MILESTONE-STATUS.md))*  
M4 — Channel-independent Conversation Engine *(done — see [21-MILESTONE-STATUS.md](21-MILESTONE-STATUS.md))*  
M5 — Integration Engine *(done — see [21-MILESTONE-STATUS.md](21-MILESTONE-STATUS.md))*  
M6 — Tool Registry and execution *(done — see [21-MILESTONE-STATUS.md](21-MILESTONE-STATUS.md))*  
M7 — Knowledge/RAG *(done — see [21-MILESTONE-STATUS.md](21-MILESTONE-STATUS.md))*  
M8 — Product Console core *(done — see [21-MILESTONE-STATUS.md](21-MILESTONE-STATUS.md))*  
M9 — Native CRM foundation *(done — see [21-MILESTONE-STATUS.md](21-MILESTONE-STATUS.md))*  
M10 — CRM Sales Engine *(done — see [21-MILESTONE-STATUS.md](21-MILESTONE-STATUS.md))*  
M11 — Unified Inbox *(done — see [21-MILESTONE-STATUS.md](21-MILESTONE-STATUS.md))*  
M12 — Website Chat *(done — see [21-MILESTONE-STATUS.md](21-MILESTONE-STATUS.md))*  
M13 — Human Handover and Support *(done — see [21-MILESTONE-STATUS.md](21-MILESTONE-STATUS.md))*  
M14 — Campaign Engine *(done — see [21-MILESTONE-STATUS.md](21-MILESTONE-STATUS.md))*  
M15 — Workflow Builder *(done — see [21-MILESTONE-STATUS.md](21-MILESTONE-STATUS.md))*  
M16 — Analytics and Reporting *(done — see [21-MILESTONE-STATUS.md](21-MILESTONE-STATUS.md))*  
M17 — IID integration as tenant configuration *(done — see [21-MILESTONE-STATUS.md](21-MILESTONE-STATUS.md))*  
M18 — Organization and Team Administration *(done — see [21-MILESTONE-STATUS.md](21-MILESTONE-STATUS.md))*  
M19 — Usage Metering and Billing *(done — see [21-MILESTONE-STATUS.md](21-MILESTONE-STATUS.md))*  
M20 — Developer APIs, webhooks and marketplace *(done — see [21-MILESTONE-STATUS.md](21-MILESTONE-STATUS.md))*

## 9. Release Strategy

Release 1: AI Platform  
Release 2: Communication  
Release 3: Native CRM  
Release 4: Campaigns and Automation  
Release 5: Full Business Platform

Do not wait for the entire roadmap before testing the platform with real customers.

## 10. Development Rules

- Inspect before coding.
- Report exact files and implementation plan.
- Approve one milestone at a time.
- Implement only the approved scope.
- Use disposable databases for tests.
- Run regression tests after every milestone.
- Preserve existing WhatsApp and Voice behavior.
- Do not rewrite the entire project.
- Do not hardcode IID-specific business logic.
- Do not perform live database migration cutover without explicit approval.

**Final Product Goal:** BizVoice should become the single platform through which businesses manage customer acquisition, communication, sales, support, automation and customer relationships using native CRM and configurable AI agents.
