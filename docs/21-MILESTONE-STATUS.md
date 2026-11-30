# 21 — Milestone status (reality vs master roadmap)

**Governing architecture:** [20-MASTER-ARCHITECTURE.md](20-MASTER-ARCHITECTURE.md)

This file is the honest completion map. Do **not** claim M3–M16 done because thin `0006` scaffolds or console pages exist.

## Process rules (freeze sprawl)

1. Inspect → plan → **approve one milestone** → implement only that scope → regression tests.
2. Thin Alembic `0006_platform_expand` tables (`contacts`, `campaigns`, `agents`, `knowledge_chunks`, `calendar_events`, `business_profiles`, `refresh_tokens`) are **scaffolds**, not milestone completion.
3. Do **not** expand CRM / Campaigns / Workflows until milestones **M9 / M14 / M15**.
4. M3–M20 complete through Developer APIs / marketplace.
5. Next code change must be the **approved** milestone only.
6. Preserve OpenAI Realtime + Vobiz, Meta WhatsApp adapter, AuthContext tenancy, Alembic + disposable DBs.
7. No live DB cutover without explicit approval; no IID-specific business logic forks.

## Status table

| Milestone | Status | Notes / key paths |
|-----------|--------|-------------------|
| M1 Alembic + tenant hygiene | **Done** | `alembic/versions/0001_*`, `0002_*`; `app/db/` |
| M2.1 Auth schema | **Done** | `0003_m2_auth`; users, memberships, api_keys |
| M2.2 Password + JWT | **Done** | `app/auth/passwords.py`, `jwt_tokens.py`, `api/auth.py` |
| M2.3 AuthContext + tenant authz | **Done** | `app/auth/deps.py`, RBAC M3 migration `0004` |
| M2.4 API keys | **Done** (verified 2026-11-24) | See M2.4 verification checklist below |
| M2.5 Secure WhatsApp sending | **Done** (2026-11-24) | See M2.5 checklist below |
| M2.6 Security hardening | **Done** (2026-11-24) | See M2.6 checklist below |
| M3 First-class AI Agent | **Done** (2026-11-24) | See M3 checklist below; `0007_agent_studio` |
| M4 Conversation Engine | **Done** (2026-11-24) | See M4 checklist; `0008_conversation_engine` |
| M5 Integration Engine | **Done** (2026-11-24) | See M5 checklist; `0009_integration_engine` |
| M6 Tool Registry | **Done** (2026-11-24) | See M6 checklist; `0010_tool_registry` |
| M7 Knowledge/RAG | **Done** (2026-11-24) | See M7 checklist; `0011_knowledge_sources` |
| M8 Product Console core | **Done** (2026-11-24) | See M8 checklist; nav IA + Integrations/Tools/Conversations |
| M9 Native CRM foundation | **Done** (2026-11-24) | See M9 checklist; `0012_m9_crm_foundation` |
| M10 CRM Sales Engine | **Done** (2026-11-24) | See M10 checklist; `0013_m10_sales_engine` |
| M11 Unified Inbox | **Done** (2026-11-24) | See M11 checklist; `0014_m11_unified_inbox` |
| M12 Website Chat | **Done** (2026-11-24) | See M12 checklist; `0015_m12_website_chat` |
| M13 Human Handover / Support | **Done** (2026-11-24) | See M13 checklist; `0016_m13_support_handover` |
| M14 Campaign Engine | **Done** (2026-11-24) | See M14 checklist; `0017_m14_campaign_engine` |
| M15 Workflow Builder | **Done** (2026-11-24) | See M15 checklist; `0018_m15_workflow_builder` |
| M16 Analytics / Reporting | **Done** (2026-11-24) | See M16 checklist; `0019_m16_analytics` |
| M17 IID as tenant config | **Done** (2026-11-24) | See M17 checklist; `0020_m17_iid_tenant_config` |
| M18 Org / Team admin | **Done** (2026-11-24) | See M18 checklist; `0021_m18_org_admin` |
| M19 Usage / Billing | **Done** (2026-11-24) | See M19 checklist; `0022_m19_usage_billing` |
| M20 Developer APIs / marketplace | **Done** (2026-11-24) | See M20 checklist; `0023_m20_developer_webhooks` |
| Agent Foundation (post-M20) | **Done** (2026-11-25) | See [22-AGENT-FOUNDATION.md](22-AGENT-FOUNDATION.md); `0026_agent_execution_mode` |
| WhatsApp bot completion | **Done** (2026-11-25) | See [23-WHATSAPP-BOT-COMPLETION.md](23-WHATSAPP-BOT-COMPLETION.md); `0027_whatsapp_bot_completion` — tools/RAG, greeting, flow/hybrid, locale, auto-reply, per-number agent, webhook health |

## Channel / ops features (outside SaaS milestone numbers)

These are **preserved** product paths and must not be rewritten away:

- Inbound OpenAI Realtime + Vobiz DID
- WhatsApp Cloud API adapter (Meta)
- Voice call persist + optional CRM call-completed notify
- Outbound dial / transfer prototypes (not Campaign Engine)

## M2.4 verification checklist (closed)

Audited against:

- [`app/auth/api_keys.py`](../backend/app/auth/api_keys.py) — generate once, HMAC-SHA256 with pepper, constant-time verify  
- [`app/api/api_keys.py`](../backend/app/api/api_keys.py) — create/list/revoke; raw key only on create; JWT `require_user_permission`  
- [`app/auth/deps.py`](../backend/app/auth/deps.py) — tenant from key row; client `X-BizVoice-Tenant` / path tenant cannot override to another tenant  

| Check | Result |
|-------|--------|
| Create returns raw key once; hash stored; list never leaks raw/hash | Pass (`test_create_key_returns_raw_once_stores_hash`, `test_list_never_leaks_raw_or_hash`) |
| Member cannot create keys | Pass |
| API key auth scoped to key’s tenant | Pass |
| Client tenant header / other path tenant cannot escalate | Pass (`test_api_key_cannot_access_other_tenant`) |
| Wrong / revoked / expired → 401 | Pass |
| API key cannot manage API keys | Pass |
| `X-Api-Key` header works | Pass |
| Regression | `pytest tests/test_m2_api_keys.py` → **12 passed** (2026-11-24) |

No M2.4 code gaps required changes in this pass.

## M2.5 verification checklist (closed)

| Check | Result |
|-------|--------|
| Webhook signature required when secret set; 503 if secret missing (non-dev) | Pass |
| Bad `X-Hub-Signature-256` → 403 | Pass |
| Dev skip only via `WHATSAPP_SKIP_SIGNATURE_VALIDATION` + `APP_ENV` in development/test/local | Pass |
| Env token fallback only for `DEFAULT_TENANT_ID` | Pass |
| Unknown inbound `phone_number_id` dropped (no default-tenant attribution) | Pass |
| Auto-reply requires account `access_token` (no silent env bleed) | Pass |
| Send/templates enforce `tenant.whatsapp_enabled` | Pass |
| Meta errors/logs redacted; send API returns sanitized `result` | Pass |
| Regression | `pytest tests/test_m25_whatsapp_security.py tests/test_webhooks_whatsapp.py tests/test_whatsapp.py tests/test_m2_api_keys.py` → **27 passed** |

Key paths: `app/api/webhooks_whatsapp.py`, `app/api/whatsapp.py`, `app/integrations/whatsapp_credentials.py`, `whatsapp_redact.py`, `whatsapp_client.py`.

## M2.6 verification checklist (closed)

| Check | Result |
|-------|--------|
| Fernet seal/unseal with `CREDENTIALS_ENCRYPTION_KEY` (`bv1:` prefix) | Pass |
| Legacy plaintext tokens still readable | Pass |
| Production refuses to store secrets without encryption key | Pass |
| WhatsApp account create/update seals `access_token` / `verify_token` / `app_secret` | Pass (wired) |
| Credential resolve + webhook auto-reply unseal before Graph calls | Pass (wired) |
| Login / WhatsApp send rate limits (429) | Pass (limiter unit + wired endpoints) |
| Security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`) | Pass |
| `CORS_ALLOW_ORIGINS` configurable | Pass |
| Structured audit events (login, WhatsApp account mutations) | Pass (logger `bizvoice.audit`) |
| Regression | `pytest tests/test_m26_security_hardening.py` (+ WA suites) → **37 passed** with related files |

Key paths: `app/security/credentials.py`, `rate_limit.py`, `audit.py`, `middleware/security_headers.py`, `main.py`, `api/tenants.py`, `whatsapp_credentials.py`.

**Note:** No Alembic cutover in M2.6 (same Text columns). Re-save WhatsApp tokens in Settings (or restart seed with encryption key) to rewrite ciphertext. DB `audit_logs` table remains a later milestone.

## M3 verification checklist (First-class AI Agent)

| Check | Result |
|-------|--------|
| Alembic `0007_agent_studio` — `agent_versions`, `agent_channel_links`, `agent_tool_bindings`, `agents.published_version_id` | Pass |
| Create agent → v1 + channel link + tool bindings; optional auto-publish | Pass |
| Draft versions, edit tools, publish archives prior published + syncs denormalized agent fields | Pass |
| Voice resolve: voice channel link → published version → filtered Realtime tools | Pass |
| Console Agents UI: draft / publish / channels / tool bindings / version list | Pass |
| Regression | `pytest tests/test_m3_agent_studio.py` on disposable `bizvoice_m3_agents` |

Key paths: `alembic/versions/0007_agent_studio.py`, `app/agents/studio.py`, `app/api/agents.py`, `app/voice/accept.py`, `app/voice/session.py`, `web/src/app/app/agent/page.tsx`.

## M4 verification checklist (Conversation Engine)

| Check | Result |
|-------|--------|
| Alembic `0008_conversation_engine` — conversations, messages, participants, external_refs + RBAC | Pass |
| Dual-write WhatsApp webhook/send → platform rows | Pass (wired) |
| Dual-write voice create/transcript/complete → platform rows | Pass (wired) |
| `GET /v1/platform/conversations` (+ detail/messages); legacy `/v1/conversations` unchanged | Pass |
| Existing WhatsApp/Voice channel tables preserved | Pass |
| Regression | `pytest tests/test_m4_conversation_engine.py` on `bizvoice_m4_conversations` |

Key paths: `alembic/versions/0008_conversation_engine.py`, `app/conversations/`, `app/api/platform_conversations.py`, WA/voice dual-write hooks.

## M5 verification checklist (Integration Engine)

| Check | Result |
|-------|--------|
| Alembic `0009_integration_engine` — connections, actions, action_logs + RBAC | Pass |
| SSRF guard blocks localhost/private (unless app_env development/test) | Pass |
| Auth secrets sealed at rest; list never returns raw secret | Pass |
| CRM WhatsApp/voice notify routed through `dispatch_action` with legacy URL fallback | Pass (wired) |
| APIs: connections/actions CRUD, logs, catalog, test dispatch | Pass |
| Regression | `pytest tests/test_m5_integration_engine.py` on `bizvoice_m5_integrations` |

Key paths: `alembic/versions/0009_integration_engine.py`, `app/integrations/engine.py`, `ssrf.py`, `crm_client.py`, `app/api/integrations.py`.

## M6 verification checklist (Tool Registry)

| Check | Result |
|-------|--------|
| Alembic `0010_tool_registry` — `tools` + `tool_invocations` + RBAC; seed built-ins | Pass |
| Code catalog + handler map only (no arbitrary HTTP tools) | Pass |
| Voice session executes via `execute_registered_tool` with audit log | Pass (wired) |
| Agent tool bindings still gate enabled tools | Pass |
| APIs: list/get/patch tools, list invocations | Pass |
| Regression | `pytest tests/test_m6_tool_registry.py` on `bizvoice_m6_tools` |

Key paths: `alembic/versions/0010_tool_registry.py`, `app/tools/catalog.py`, `registry.py`, `app/api/tools.py`, `app/voice/session.py`.

## M7 verification checklist (Knowledge/RAG)

| Check | Result |
|-------|--------|
| Alembic `0011_knowledge_sources` — sources table, `source_id` FK, HNSW attempt | Pass |
| Source CRUD + `POST /sources/{id}/ingest` (replace chunks) | Pass |
| Search supports optional `source_ids`; tool accepts same | Pass |
| Console Knowledge page lists sources + scoped ingest/search | Pass |
| Legacy `/v1/knowledge/ingest` still works (auto source) | Pass |
| Regression | `pytest tests/test_m7_knowledge_rag.py` on `bizvoice_m7_knowledge` |

Key paths: `alembic/versions/0011_knowledge_sources.py`, `app/knowledge/*`, `app/api/knowledge.py`, `web/src/app/app/knowledge/page.tsx`.

## M8 verification checklist (Product Console core)

| Check | Result |
|-------|--------|
| Nav regrouped: Workspace / Channels / Platform / Admin / Preview | Pass |
| Preview demotes 0006 scaffolds (Contacts/Calendar/Business/Campaigns/Analytics) | Pass |
| `/app/integrations` — connections, action bind, dispatch, logs | Pass |
| `/app/tools` — registry toggle + invocation history | Pass |
| `/app/conversations` — read-only platform conversations + messages | Pass |
| Dashboard quick actions point at Agents / Knowledge / Integrations | Pass |
| No new Alembic revision (console-only) | Pass |

Key paths: `web/src/lib/nav.ts`, `web/src/lib/api/{integrations,tools,conversations}.ts`, `web/src/app/app/{integrations,tools,conversations}/page.tsx`.

## M9 verification checklist (Native CRM foundation)

| Check | Result |
|-------|--------|
| Alembic `0012_m9_crm_foundation` — companies, crm_activities, contact company_id/lifecycle/source, unique phone, calendar.contact_id | Pass |
| Permissions `companies.*` / `activities.*` seeded | Pass |
| Contact resolve-or-create by phone; WA/voice dual-write sets `conversation.contact_id` + activity | Pass |
| APIs: `/v1/companies`, contact detail/timeline/activities/conversations | Pass |
| Console CRM nav + Contacts detail + Companies | Pass |
| Regression | `pytest tests/test_m9_crm_foundation.py` on `bizvoice_m9_crm` |
| Live cutover | `ALEMBIC_ALLOW_LIVE=1 alembic upgrade head` → `0012` |

Key paths: `alembic/versions/0012_m9_crm_foundation.py`, `app/crm/service.py`, `app/api/companies.py`, `app/api/contacts.py`, `web/src/app/app/{contacts,companies}`.

## M10 verification checklist (CRM Sales Engine)

| Check | Result |
|-------|--------|
| Alembic `0013_m10_sales_engine` — pipelines, pipeline_stages, leads, deals | Pass |
| Default pipeline + stages seeded per tenant; lazy ensure on list | Pass |
| Permissions `pipelines.*` / `leads.*` / `deals.*` | Pass |
| Deal stage move updates status (won/lost) + optional contact activity | Pass |
| Console: Leads, Deals board, Pipelines | Pass |
| Regression | `pytest tests/test_m10_sales_engine.py` on `bizvoice_m10_sales` |
| Live cutover | `ALEMBIC_ALLOW_LIVE=1 alembic upgrade head` → `0013` |

Key paths: `alembic/versions/0013_m10_sales_engine.py`, `app/crm/sales.py`, `app/api/{pipelines,leads,deals}.py`, `web/src/app/app/{leads,deals,pipelines}`.

## M11 verification checklist (Unified Inbox)

| Check | Result |
|-------|--------|
| Alembic `0014_m11_unified_inbox` — `assigned_user_id` + list indexes | Pass |
| `PATCH /v1/platform/conversations/{id}` status + human assignee | Pass |
| List filters: channel / status / assigned / unassigned | Pass |
| `POST …/reply` routes WhatsApp via existing Meta send + dual-write | Pass |
| Voice reply rejected (read-only in inbox) | Pass |
| Console `/app/inbox` — assign, close/open, WA reply | Pass |
| Regression | `pytest tests/test_m11_unified_inbox.py` on `bizvoice_m11_inbox` |
| Live cutover | `ALEMBIC_ALLOW_LIVE=1 alembic upgrade head` → `0014` |

Key paths: `alembic/versions/0014_m11_unified_inbox.py`, `app/conversations/reply.py`, `app/api/platform_conversations.py`, `web/src/app/app/inbox/page.tsx`.

## M12 verification checklist (Website Chat)

| Check | Result |
|-------|--------|
| Alembic `0015_m12_website_chat` — widgets + sessions | Pass |
| Widget admin CRUD + rotate key (`bw_…`) | Pass |
| Public session create / post / poll (HTTP) | Pass |
| Origin allowlist enforced when configured | Pass |
| Dual-write `channel=website` into platform conversations | Pass |
| Inbox reply for website (append outbound message) | Pass |
| Regression | `pytest tests/test_m12_website_chat.py` on `bizvoice_m12_webchat` |
| Live cutover | `ALEMBIC_ALLOW_LIVE=1 alembic upgrade head` → `0015` |

Key paths: `alembic/versions/0015_m12_website_chat.py`, `app/webchat/*`, `app/api/webchat_*.py`, `web/src/app/app/webchat/page.tsx`.

## M13 verification checklist (Human Handover / Support)

| Check | Result |
|-------|--------|
| Alembic `0016_m13_support_handover` — tickets + events + RBAC | Pass |
| Ticket CRUD / notes / events (`/v1/support/tickets`) | Pass |
| Inbox handover creates ticket + assigns conversation | Pass |
| Conversation metadata stores `support_ticket_id` | Pass |
| Member denied `tickets.write` | Pass |
| Console Tickets list/detail + Inbox handover UI | Pass |
| Regression | `pytest tests/test_m13_support_handover.py` on `bizvoice_m13_support` |
| Live cutover | `ALEMBIC_ALLOW_LIVE=1 alembic upgrade head` → `0016` |

Key paths: `alembic/versions/0016_m13_support_handover.py`, `app/support/service.py`, `app/api/support_tickets.py`, `web/src/app/app/tickets/`, `web/src/app/app/inbox/page.tsx`.

## M14 verification checklist (Campaign Engine)

| Check | Result |
|-------|--------|
| Alembic `0017_m14_campaign_engine` — recipients + run fields | Pass |
| Add recipients (phones / contacts); unique per campaign phone | Pass |
| Dry-run + live `/run` via existing Meta WhatsApp client | Pass |
| Pause / cancel; stats refresh | Pass |
| Console campaigns recipients + dry/live run | Pass |
| Regression | `pytest tests/test_m14_campaign_engine.py` on `bizvoice_m14_campaigns` |
| Live cutover | `ALEMBIC_ALLOW_LIVE=1 alembic upgrade head` → `0017` |

Key paths: `alembic/versions/0017_m14_campaign_engine.py`, `app/campaigns/service.py`, `app/api/campaigns.py`, `web/src/app/app/campaigns/page.tsx`.

## M15 verification checklist (Workflow Builder)

| Check | Result |
|-------|--------|
| Alembic `0018_m15_workflow_builder` — workflows/versions/runs + RBAC | Pass |
| Create / publish / list runs | Pass |
| Triggers: `ticket.created`, `conversation.handover`, `manual` | Pass |
| Actions: `log`, `ticket.add_note`, `conversation.assign` | Pass |
| Console `/app/workflows` | Pass |
| Regression | `pytest tests/test_m15_workflow_builder.py` on `bizvoice_m15_workflows` |
| Live cutover | `ALEMBIC_ALLOW_LIVE=1 alembic upgrade head` → `0018` |

Key paths: `alembic/versions/0018_m15_workflow_builder.py`, `app/workflows/service.py`, `app/api/workflows.py`, `web/src/app/app/workflows/page.tsx`.

## M16 verification checklist (Analytics / Reporting)

| Check | Result |
|-------|--------|
| Alembic `0019_m16_analytics` — `analytics.read` permission (owner/admin all, member read-only) | Pass |
| `GET /v1/analytics/summary` gated by `analytics.read` (not `voice.read`) | Pass |
| Summary adds `modules`: contacts, companies, leads, deals (+open), open conversations, open tickets, campaigns, workflows (+active), WhatsApp messages, voice calls | Pass |
| `GET /v1/analytics/modules` same breakdown | Pass |
| Console `/app/analytics` expanded; moved to Growth nav (Preview group removed) | Pass |
| Regression | `pytest tests/test_m16_analytics.py tests/test_m1_disposable_guard.py` on `bizvoice_m16_analytics` |
| Live cutover | `ALEMBIC_ALLOW_LIVE=1 alembic upgrade head` → `0019` |

Key paths: `alembic/versions/0019_m16_analytics.py`, `app/api/analytics.py`, `app/auth/permissions_catalog.py`, `web/src/app/app/analytics/page.tsx`.

## M17 verification checklist (IID as tenant config)

| Check | Result |
|-------|--------|
| Alembic `0020_m17_iid_tenant_config` — unique `provider=biz_crm` connection per tenant | Pass |
| `KNOWN_ACTION_KEYS` + `voice.customer_lookup`, `crm.lead_sync` (existing keys kept) | Pass |
| `app/integrations/presets.py` BIZ_CRM / IID preset (paths from docs/09) | Pass |
| `GET /v1/integrations/presets`, `POST /v1/integrations/presets/biz-crm` (idempotent update) | Pass |
| Member can read presets, cannot write | Pass |
| Console `/app/integrations` — Apply Biz CRM preset form | Pass |
| No IID if-tenant forks; Integration Engine only | Pass |
| Regression | `pytest tests/test_m17_iid_tenant_config.py` on `bizvoice_m17_iid` |
| Live cutover | `ALEMBIC_ALLOW_LIVE=1 alembic upgrade head` → `0020` |

Key paths: `alembic/versions/0020_m17_iid_tenant_config.py`, `app/integrations/presets.py`, `app/integrations/engine.py`, `app/api/integrations.py`, `web/src/app/app/integrations/page.tsx`.

## M18 verification checklist (Org / Team admin)

| Check | Result |
|-------|--------|
| Alembic `0021_m18_org_admin` — `organizations.read` (all roles) / `organizations.write` (owner/admin) | Pass |
| `GET/PATCH /v1/organizations/{org_id}` — only the caller tenant's org (else 404) | Pass |
| `GET /v1/organizations/{org_id}/tenants` — tenants in org the caller belongs to (API key: own tenant) | Pass |
| `POST /v1/tenants/{tenant_id}/members` `{email, role, password?}` — create user if missing + membership + system role; temp password returned once; 409 duplicate; only owner grants owner | Pass |
| Invitations table skipped (direct add-by-email) | Pass |
| `GET /v1/tenants/{id}` includes `organization_id` | Pass |
| Console `/app/settings/organization` + Settings link + Admin nav | Pass |
| Regression | `pytest tests/test_m18_org_admin.py` on `bizvoice_m18_orgadmin` |
| Live cutover | `ALEMBIC_ALLOW_LIVE=1 alembic upgrade head` → `0021` |

Key paths: `alembic/versions/0021_m18_org_admin.py`, `app/organizations/service.py`, `app/api/organizations.py`, `app/api/rbac.py`, `web/src/app/app/settings/organization/page.tsx`.

## M19 verification checklist (Usage / Billing)

| Check | Result |
|-------|--------|
| Alembic `0022_m19_usage_billing` — `usage_events` + `subscriptions` + RBAC | Pass |
| `POST /v1/usage/events`, `GET /v1/usage/summary` | Pass |
| `GET/PUT /v1/billing/subscription` plan stub | Pass |
| Campaign run emits `campaign.message_sent` usage | Pass |
| Console `/app/settings/billing` | Pass |
| Regression | `pytest tests/test_m19_usage_billing.py` on `bizvoice_m19_billing` |
| Live cutover | `ALEMBIC_ALLOW_LIVE=1 alembic upgrade head` → `0022`+ |

Key paths: `alembic/versions/0022_m19_usage_billing.py`, `app/usage/service.py`, `app/api/usage.py`, `web/src/app/app/settings/billing/page.tsx`.

## M20 verification checklist (Developer webhooks / marketplace)

| Check | Result |
|-------|--------|
| Alembic `0023_m20_developer_webhooks` — endpoints + deliveries + RBAC | Pass |
| Webhook CRUD, dry-run ping, signed dispatch | Pass |
| `GET /v1/developer/marketplace` static catalog | Pass |
| Console `/app/developers` | Pass |
| Regression | `pytest tests/test_m20_developer_webhooks.py` on `bizvoice_m20_webhooks` |
| Live cutover | `ALEMBIC_ALLOW_LIVE=1 alembic upgrade head` → `0023` |

Key paths: `alembic/versions/0023_m20_developer_webhooks.py`, `app/developer/webhooks.py`, `app/api/developer.py`, `web/src/app/app/developers/page.tsx`.

## Next gated milestone

**Batch M14–M20 complete.** No further gated SaaS milestones in the M1–M20 roadmap. Stop unless a new milestone is approved.
