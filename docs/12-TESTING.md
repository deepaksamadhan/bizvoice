# 12 — Testing & verification

## Phase 0

```bash
curl -s http://localhost:8000/health
```

Expect JSON `status=ok`. Open `http://localhost:8000/docs`.

## Phase 1 — Live call

1. Start uvicorn  
2. Start ngrok → update OpenAI webhook URL  
3. Dial DID  
4. Expect greeting audio  

Also: OpenAI webhook “Send test event” should return **200** (accept may 404 — handle gracefully).

## Phase 2 — Knowledge

1. Ingest FAQs  
2. `POST /v1/knowledge/search` with a known question → hits  
3. Live call: ask that question → grounded answer  
4. Ask nonsense → refusal / transfer offer  

## Phase 3 — Persistence + CRM

1. Complete a call  
2. SQL: row in `voice_calls`  
3. Webhook.site or CRM received payload  

## Phase 4 — Transfer

1. Say “I want to talk to a person”  
2. Confirm tool fired in logs  
3. Human phone rings / SIP target receives  

## Phase 5 — Outbound

1. `POST /v1/outbound/calls` with your mobile  
2. Answer → hear AI  
3. Call row `direction=outbound`  

## Phase 6 — Isolation

1. Create tenant A and B with different FAQs  
2. Call A’s DID → only A knowledge  
3. Use B’s API key → cannot `GET` A’s calls  

## Automated tests (add as you go)

Start small:

- `test_health.py`  
- `test_search_knowledge.py` with fixture embeddings (or mock embed)  
- `test_tenant_resolve_by_did.py`  

Live telephony cannot be fully unit-tested — keep a **manual script checklist** per release.

## Logging checklist for every live call

- [ ] call_id  
- [ ] tenant_id / DID  
- [ ] accept OK / fail  
- [ ] each tool name + latency  
- [ ] hangup reason  
