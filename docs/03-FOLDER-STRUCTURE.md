# 03 — Target folder structure

Create folders **as you reach each phase**. Do not scaffold everything empty on day 1 if it confuses you — but this is the end state to aim for.

```
BizVoice/
├── README.md
├── docs/                          # you are reading these
├── web/                           # Next.js Product Console
├── backend/                       # Python FastAPI (start here for server code)
│   ├── requirements.txt
│   ├── docker-compose.yml         # postgres+pgvector
│   ├── .env.example
│   ├── app/
│   ├── __init__.py
│   ├── main.py                    # FastAPI app factory
│   ├── config.py                  # settings from env
│   ├── deps.py                    # DI: db session, tenant auth
│   ├── db/
│   │   ├── base.py
│   │   ├── session.py
│   │   └── models/
│   │       ├── tenant.py
│   │       ├── voice_number.py
│   │       ├── voice_call.py
│   │       ├── knowledge_chunk.py
│   │       └── audit.py
│   ├── api/
│   │   ├── router.py
│   │   ├── health.py
│   │   ├── webhooks_openai.py     # realtime.call.incoming
│   │   ├── calls.py               # list calls, get transcript
│   │   ├── knowledge.py           # ingest + search admin
│   │   ├── tenants.py             # minimal admin
│   │   └── outbound.py            # Phase 5
│   ├── voice/
│   │   ├── accept.py              # accept Realtime call
│   │   ├── session.py             # WS loop
│   │   ├── instructions.py        # system prompt builder
│   │   └── transfer.py            # REFER to human
│   ├── tools/
│   │   ├── registry.py            # tool schemas for session.update
│   │   ├── search_knowledge.py
│   │   ├── lookup_crm.py
│   │   └── transfer_to_human.py
│   ├── knowledge/
│   │   ├── embed.py
│   │   ├── ingest.py
│   │   └── search.py
│   ├── integrations/
│   │   ├── openai_client.py
│   │   ├── vobiz_client.py        # optional provisioning helpers
│   │   └── crm_client.py
│   └── tenancy/
│       ├── resolve.py             # DID → tenant
│       └── api_keys.py
├── scripts/
│   ├── ingest_faq.py
│   └── smoke_search.py
└── tests/
    ├── test_health.py
    ├── test_tenancy.py
    └── test_search_knowledge.py
```

## Mapping to phases

| Phase | Create first |
|-------|----------------|
| 0 | `app/main.py`, `config.py`, `api/health.py`, docker-compose |
| 1 | `webhooks_openai.py`, `voice/accept.py`, `voice/session.py` |
| 2 | `knowledge/*`, `tools/search_knowledge.py`, models |
| 3 | `integrations/crm_client.py`, `tools/lookup_crm.py`, call models |
| 4 | `voice/transfer.py`, `tools/transfer_to_human.py` |
| 5 | `api/outbound.py`, queue optional |
| 6 | `api/tenants.py`, API keys, basic console later |

## Rule

One module = one job. Keep `leads`-style mega-files out of BizVoice.
