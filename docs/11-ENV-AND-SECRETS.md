# 11 — Environment & secrets

Copy `.env.example` → `.env`. **Never commit `.env`.**

## Core

```env
APP_NAME=BizVoice
APP_ENV=development
APP_VERSION=0.1.0
API_HOST=0.0.0.0
API_PORT=8000
```

## Database

```env
DATABASE_URL=postgresql+asyncpg://bizvoice:bizvoice@localhost:5432/bizvoice
```

## OpenAI

```env
OPENAI_API_KEY=sk-...
OPENAI_PROJECT_ID=proj_...
OPENAI_WEBHOOK_SECRET=whsec_...
OPENAI_REALTIME_MODEL=gpt-realtime
OPENAI_EMBEDDING_MODEL=text-embedding-3-small
OPENAI_VOICE=alloy
SKIP_SIGNATURE_VALIDATION=false
```

`SKIP_SIGNATURE_VALIDATION=true` **only** on local experiments — never production.

## Meta WhatsApp (M2.5)

```env
WHATSAPP_ACCESS_TOKEN=
WHATSAPP_PHONE_NUMBER_ID=
WHATSAPP_BUSINESS_ACCOUNT_ID=
WHATSAPP_GRAPH_VERSION=v25.0
WHATSAPP_VERIFY_TOKEN=
WHATSAPP_APP_SECRET=
WHATSAPP_SKIP_SIGNATURE_VALIDATION=false
WHATSAPP_AUTO_REPLY=false
```

- Production **requires** `WHATSAPP_APP_SECRET`; unsigned webhooks are rejected.
- `WHATSAPP_SKIP_SIGNATURE_VALIDATION=true` is honored only when `APP_ENV` is `development` / `dev` / `test` / `local`.
- Prefer per-tenant account `access_token`. Env `WHATSAPP_ACCESS_TOKEN` may fill a null account token **only** for `DEFAULT_TENANT_ID`.

## Vobiz

```env
VOBIZ_AUTH_ID=
VOBIZ_AUTH_TOKEN=
VOBIZ_PHONE_NUMBER=+91xxxxxxxxxx
# Required for console “Place call” (OpenAI Live SIP outbound)
VOBIZ_SIP_PROVIDER_URL=sips:<trunk-id>.sip.vobiz.ai:5061
VOBIZ_SIP_USERNAME=
VOBIZ_SIP_PASSWORD=
```

`AUTH_ID` / `AUTH_TOKEN` are REST API credentials. Outbound dial needs a separate **Outbound Trunk** SIP digest (`VOBIZ_SIP_*`). Inbound Realtime still talks to OpenAI via Project SIP URI.

## Agent defaults (single-tenant until Phase 6)

```env
DEFAULT_TENANT_ID=t_local
AI_INSTRUCTIONS=You are a helpful phone assistant for our company.
AI_GREETING=Thank you for calling. How can I help you today?
TRANSFER_TARGET=tel:+91xxxxxxxxxx
```

## CRM

```env
CRM_BASE_URL=
CRM_SERVICE_TOKEN=
CRM_LOOKUP_ENABLED=false
```

## M2.6 hardening

```env
CREDENTIALS_ENCRYPTION_KEY=   # min 32 chars; Fernet for WhatsApp account secrets
CORS_ALLOW_ORIGINS=http://localhost:3000,http://127.0.0.1:3000
RATE_LIMIT_AUTH_PER_MINUTE=30
RATE_LIMIT_WHATSAPP_PER_MINUTE=60
```

- Production must set `CREDENTIALS_ENCRYPTION_KEY` before storing/updating WhatsApp tokens.
- Existing plaintext account tokens still work until re-saved (then stored as `bv1:…`).

## Security habits

1. Rotate keys if pasted into chat logs  
2. Store only **hashes** of tenant API keys  
3. Encrypt WhatsApp / integration secrets at rest (`CREDENTIALS_ENCRYPTION_KEY`)  
4. Restrict CRM service token to internal network  
5. Log phone numbers carefully (mask in non-prod logs if required)  

## ngrok

Not an env var of the app, but you need the public HTTPS base for OpenAI webhook registration.
