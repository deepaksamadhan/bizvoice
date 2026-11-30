# 07 — Database

Use **PostgreSQL + pgvector**. One database `bizvoice` is enough for v1.

## Enable extension

```sql
CREATE EXTENSION IF NOT EXISTS vector;
```

## Tables (logical model)

### `tenants`

| Column | Type | Notes |
|--------|------|-------|
| id | uuid / text PK | |
| name | text | Display name |
| status | text | `active` / `suspended` |
| voice_enabled | bool | Kill switch |
| system_prompt | text | Default agent instructions |
| greeting | text | First spoken line |
| transfer_target | text | E.164 `+91...` |
| crm_webhook_url | text null | Override optional |
| created_at | timestamptz | |

### `tenant_api_keys`

| Column | Type | Notes |
|--------|------|-------|
| id | PK | |
| tenant_id | FK | |
| key_hash | text | Store hash, not raw key |
| name | text | `crm-prod` |
| created_at | timestamptz | |
| revoked_at | timestamptz null | |

### `voice_numbers`

| Column | Type | Notes |
|--------|------|-------|
| id | PK | |
| tenant_id | FK | |
| e164 | text unique | DID `+91...` |
| provider | text | `vobiz` |
| direction | text | `inbound` / `both` |
| is_active | bool | |

### `voice_calls`

| Column | Type | Notes |
|--------|------|-------|
| id | PK | |
| tenant_id | FK | |
| provider_call_id | text | OpenAI / Vobiz id |
| direction | text | inbound/outbound |
| from_e164 | text | |
| to_e164 | text | |
| status | text | ringing/active/completed/failed |
| started_at | timestamptz | |
| ended_at | timestamptz null | |
| duration_sec | int null | |
| summary | text null | |
| transfer_requested | bool | |
| metadata | jsonb | crm_lead_id etc. |

### `voice_messages`

| Column | Type | Notes |
|--------|------|-------|
| id | PK | |
| call_id | FK | |
| role | text | user/assistant/tool |
| text | text | |
| created_at | timestamptz | |

### `knowledge_chunks`

| Column | Type | Notes |
|--------|------|-------|
| id | PK | |
| tenant_id | FK | **always filter** |
| source | text | faq/sop |
| title | text | |
| content | text | |
| embedding | vector(1536) | text-embedding-3-small |
| created_at | timestamptz | |

### `audit_events` (Phase 6)

| Column | Type | Notes |
|--------|------|-------|
| id | PK | |
| tenant_id | FK | |
| call_id | FK null | |
| kind | text | tool_call / webhook / error |
| payload | jsonb | |

## Indexes

- `voice_numbers(e164)` unique  
- `voice_calls(tenant_id, started_at desc)`  
- Vector index on `knowledge_chunks.embedding` (HNSW or IVFFlat — start HNSW if supported)  
- Always `WHERE tenant_id = :tid` on searches  

## Migration practice

1. Write model in SQLAlchemy  
2. `alembic revision --autogenerate -m "..."`  
3. Review migration file before apply  
4. `alembic upgrade head`  

Never edit production DB only by hand.
