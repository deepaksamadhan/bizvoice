# 09 — Biz CRM integration

Biz CRM (`biz_new_portal`) is **customer #1** of BizVoice, not the owner of voice code.

## IID / Biz CRM = tenant configuration (M17)

IID (and any Biz CRM customer) is configured through the **Integration Engine**, never via tenant-specific code forks.

- `GET /v1/integrations/presets` — list presets
- `POST /v1/integrations/presets/biz-crm` `{base_url, auth_secret?, name?}` — creates (or updates) one `provider=biz_crm` connection per tenant and ensures actions:
  - `voice.call_completed` → `POST /api/internal/voice/call-completed`
  - `voice.customer_lookup` → `GET /api/internal/voice/customer-by-phone`
  - `whatsapp.message` → `POST /api/internal/whatsapp/message`
  - `crm.lead_sync` → `POST /api/internal/leads/sync`
- Console: `/app/integrations` → **Apply Biz CRM preset**
- Code: `app/integrations/presets.py`, `app/integrations/engine.py`

## Principles

1. CRM = NestJS; Voice = Python  
2. Talk over HTTPS + shared secrets  
3. Map `portal_companies` / org → BizVoice `tenant_id`  
4. Do not couple to VICIdial for AI voice (separate channel)  

## Integration points (order)

### A. Call completed → CRM timeline (do first)

BizVoice POSTs call summary to CRM.  
CRM stores activity on lead matched by phone / `customerKey`.

**CRM work (Node, small):**

- New internal route e.g. `POST /api/internal/voice/call-completed`  
- Auth via service token  
- Find lead by mobile  
- Append timeline note / activity  

### B. Lookup during call

BizVoice tool → CRM:

`GET /api/internal/voice/customer-by-phone?phone=+91...`

Return only what the agent needs.

### C. Outbound from Lead Detail (after Phase 5)

CRM button **AI Call**:

`POST {BIZVOICE_URL}/v1/outbound/calls`  
Headers: `X-Api-Key: <tenant key for that company>`  
Body includes `metadata.crm_lead_id`

### D. Config in CRM admin (later)

- Store BizVoice base URL + company API key in CRM settings  
- Or map company → tenant in BizVoice only  

## Suggested env on CRM side

```
BIZVOICE_BASE_URL=http://localhost:8000
BIZVOICE_API_KEY=...
BIZVOICE_SERVICE_TOKEN=...   # for inbound webhooks from voice
```

## Suggested env on BizVoice side

```
CRM_BASE_URL=http://localhost:3000
CRM_SERVICE_TOKEN=...
```

## Matching callers to leads

1. Normalize phone to E.164  
2. Try exact mobile match  
3. Fallback: last-10-digit match (India)  
4. If multiple leads → pick open service / most recent; mention ambiguity in summary  

## What CRM should NOT do

- Embed OpenAI Realtime accept logic in Nest  
- Store Vobiz SIP secrets only in frontend  
- Bypass BizVoice and dial OpenAI from random services  

## Test plan without full CRM

1. Use webhook.site as CRM webhook  
2. Mock `lookup_customer` with a hardcoded JSON fixture  
3. Plug real CRM when Phase 3 works  
