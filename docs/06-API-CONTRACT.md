# 06 — API contract

Public surface for **Biz CRM** and **external companies**.  
Implement gradually; keep OpenAPI accurate (`/docs`).

Base URL (dev): `http://localhost:8000`  
Auth (from Phase 6): header `X-Api-Key: <tenant_key>`  
Internal OpenAI webhook: no tenant key; signature verify instead.

---

## Health

### `GET /health`

Response:

```json
{ "status": "ok", "version": "0.1.0" }
```

---

## OpenAI webhook (Phase 1)

### `POST /webhooks/openai/realtime`

- Body: OpenAI event JSON  
- Headers: webhook signature headers from OpenAI  
- Behavior:  
  - verify signature  
  - if `realtime.call.incoming` and real `call_id` → accept + start session task  
  - test events → `200` without accept failure noise  

Response: `200` quickly (do heavy work in background task).

---

## Calls (Phase 3+)

### `GET /v1/calls`

Query: `limit`, `cursor`  
Auth: API key  
Returns tenant’s call list.

### `GET /v1/calls/{call_id}`

Returns call + transcript messages.

---

## Knowledge (Phase 2+)

### `POST /v1/knowledge/ingest`

```json
{
  "documents": [
    { "title": "Pending docs", "text": "When customer must upload...", "source": "faq" }
  ]
}
```

Server chunks + embeds + stores with `tenant_id`.

### `POST /v1/knowledge/search` (debug)

```json
{ "query": "what documents do I need?", "top_k": 5 }
```

---

## Outbound (Phase 5)

### `POST /v1/outbound/calls`

```json
{
  "to": "+9198xxxxxxxx",
  "purpose": "follow_up",
  "metadata": {
    "crm_lead_id": "12345",
    "crm_customer_key": "..."
  }
}
```

Response:

```json
{
  "id": "vc_...",
  "status": "queued",
  "provider_ref": "..."
}
```

---

## Webhook BizVoice → CRM (Phase 3)

CRM implements:

### `POST {CRM_BASE_URL}/internal/voice/call-completed`

```json
{
  "tenant_id": "t_biz_iid",
  "voice_call_id": "vc_...",
  "direction": "inbound",
  "from": "+91...",
  "to": "+91...",
  "started_at": "2026-11-23T10:00:00Z",
  "ended_at": "2026-11-23T10:04:12Z",
  "duration_sec": 252,
  "summary": "Customer asked about pending documents...",
  "transcript": [ { "role": "user|assistant", "text": "..." } ],
  "metadata": { "crm_lead_id": null }
}
```

Auth: shared service token header agreed with CRM team.

Until CRM is ready, POST to https://webhook.site for practice.

---

## Versioning

- Prefix product APIs with `/v1/`  
- Do not break `/v1` without a new version  
- Webhooks can live outside `/v1`  
