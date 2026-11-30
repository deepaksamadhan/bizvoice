# 23 — WhatsApp bot completion

Closes the Agent Foundation gaps for WhatsApp bot configuration.

## Shipped

| Area | Detail |
|------|--------|
| Tools + RAG | BizChat OpenAI tool loop; `search_knowledge` / `lookup_caller` / `create_lead`; `transfer_to_human` stubbed for WA |
| Greeting | Published/agent/tenant greeting on first touch / empty inbound |
| Business profile | Injected into system prompt from `business_profiles` |
| Locale | `agent_versions.locale` (+ denormalized on agents); reply instruction |
| Flow / hybrid | Keyword `config_json.steps` runner; hybrid falls through to AI |
| Channels on publish | Agents UI persists channel links on **Publish** and Save draft |
| Prompt UX | Settings labels: fallback only; Agents is source of truth |
| Auto-reply | Tenant `whatsapp_auto_reply` override (null = env) |
| Secrets in console | Per-account verify token + app secret; platform status on tenant GET |
| Per-number agent | `whatsapp_accounts.agent_id` |
| Webhook health | `/health` → `whatsapp` block; WhatsApp page status pills |

## Migration

`0027_whatsapp_bot_completion` — requires `ALEMBIC_ALLOW_LIVE=1` for live `bizvoice`.

## Key paths

- `backend/app/bizchat/reply.py`, `flow.py`
- `backend/app/api/webhooks_whatsapp.py`
- `backend/app/api/tenants.py`, `health.py`
- `web/src/app/app/agent/page.tsx`, `settings/page.tsx`, `whatsapp/page.tsx`
