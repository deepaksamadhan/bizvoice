# 01 — Architecture

## High-level

```
                    ┌──────────────────────────────┐
  Caller phone ────►│  Vobiz DID + SIP trunk       │
                    │  TLS :5061 + SRTP            │
                    └──────────────┬───────────────┘
                                   │ SIP to OpenAI
                                   ▼
                    ┌──────────────────────────────┐
                    │  OpenAI Realtime (media)     │
                    │  Audio: OpenAI ↔ Caller      │
                    └──────────────┬───────────────┘
                                   │ webhook + WS control
                                   ▼
                    ┌──────────────────────────────┐
                    │  BizVoice (Python FastAPI)   │
                    │  - accept / reject / hangup  │
                    │  - session instructions      │
                    │  - tool execution            │
                    │  - tenants / audit           │
                    └───────┬──────────┬───────────┘
                            │          │
              ┌─────────────▼──┐   ┌───▼────────────┐
              │ Postgres       │   │ Biz CRM (Node) │
              │ + pgvector     │   │ lookup / log   │
              └────────────────┘   └────────────────┘
```

## Important idea

Vobiz does **not** stream audio through your server for the OpenAI SIP path.  
Your server is **control plane** only:

1. Receive `realtime.call.incoming`  
2. `POST /v1/realtime/calls/{id}/accept`  
3. Open WebSocket for events + tools  
4. Run tools (search, CRM, transfer)  
5. Persist call log  

## Components you will build

| Component | Responsibility |
|-----------|----------------|
| `api` | FastAPI HTTP: health, webhooks, tenant admin, outbound trigger |
| `voice.realtime` | OpenAI accept + WS session loop |
| `voice.tools` | Tool registry + handlers |
| `knowledge` | Embed + pgvector search |
| `tenancy` | Tenant, API keys, DID mapping |
| `integrations.crm` | Optional HTTP client to Biz CRM |
| `db` | SQLAlchemy models + Alembic |

## Multi-tenant routing

Inbound call arrives with **called number** (your DID).

```
DID (+91…) → tenants.voice_numbers → tenant_id → agent config + knowledge filter
```

Never trust caller phone alone to pick tenant.

## CRM boundary

BizVoice **must not** import Nest code or query CRM MySQL tables directly in v1 (except if you deliberately add a read replica later).

Allowed:

- BizVoice → `GET/POST` CRM internal APIs with a service token  
- CRM → BizVoice public API with tenant API key  
- Webhooks both ways  

## Failure modes to design for

| Failure | Behavior |
|---------|----------|
| Knowledge empty | Say you don’t know; offer transfer |
| CRM timeout | Answer without CRM; log warning |
| Tool error | Short apology; continue or transfer |
| Webhook signature fail | 400; do not accept call |
| OpenAI down | Reject/busy; alert ops |
