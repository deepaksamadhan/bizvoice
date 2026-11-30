# 19 — Production deploy, refresh tokens, SSO

## Refresh tokens

- `POST /v1/auth/login` returns `access_token` + `refresh_token`.
- Access JWT lifetime: `JWT_ACCESS_TOKEN_MINUTES` (default 15).
- Refresh opaque token lifetime: `JWT_REFRESH_TOKEN_DAYS` (default 14), stored hashed in `refresh_tokens`.
- `POST /v1/auth/refresh` rotates the refresh token.
- `POST /v1/auth/logout` revokes the refresh token.
- Console stores refresh in `sessionStorage` and silently refreshes on 401 once.

## SSO / OIDC (production)

Not enabled in local MVP (`GET /v1/auth/sso/status` → `enabled: false`).

When ready:

1. Set IdP (Google Workspace / Azure AD / Okta).
2. Add env: `OIDC_ISSUER`, `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET`, `OIDC_REDIRECT_URI`.
3. Map IdP email → existing `users` row (or invite-only provisioning).
4. Issue the same access + refresh pair after OIDC callback.
5. Keep password login optional for break-glass admin only.

## Production checklist

1. **Secrets:** strong `JWT_SECRET`, `API_KEY_PEPPER`, Meta/OpenAI/Vobiz tokens; never commit `.env`.
2. **Database:** managed Postgres with `pgvector`; run `alembic upgrade head`; nightly `scripts/db_backup.sh`.
3. **API:** uvicorn/gunicorn behind HTTPS reverse proxy; `APP_ENV=production`; `SKIP_SIGNATURE_VALIDATION=false`.
4. **Webhooks:** public HTTPS for OpenAI Realtime + Meta WhatsApp; verify signatures.
5. **CORS:** lock console origin(s).
6. **CRM:** set `CRM_BASE_URL` + `CRM_SERVICE_TOKEN`; tenant `crm_webhook_url` for call-completed.
7. **Observability:** request logs, error alerts, uptime on `/health`.
8. **Frontend:** build `web` with production `NEXT_PUBLIC_API_BASE_URL`.

## Suggested process model

```bash
# API
cd backend && uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 2

# Console
cd web && npm run build && npm run start
```

Use systemd, Docker Compose, or your cloud app platform. Prefer one region close to India DID / Meta.
