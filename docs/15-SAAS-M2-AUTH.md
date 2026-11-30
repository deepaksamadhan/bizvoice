# 15 — SaaS M2: Authentication

## Status

| Milestone | Status |
|-----------|--------|
| M2.1 Schema (`users`, `memberships`, `api_keys`) | Done (`0003_m2_auth`) |
| M2.2 Password hashing + JWT login | Done |
| M2.3 Protect `/v1/tenants` & `/v1/conversations` | Done (`AuthContext`) |
| M2.4 API-key authentication | Done |
| M2.5 Secure WhatsApp sending | Done (see [21-MILESTONE-STATUS.md](21-MILESTONE-STATUS.md)) |
| First-user bootstrap CLI | Done (`scripts/bootstrap_user.py`) — not the same as master M2.6 |

See **`16-SAAS-M3-RBAC.md`** for platform super-admin + tenant role/permission masters (RBAC done).  
Master **M2.6** is **Security hardening** (encryption at rest, rate limits) — gated separately.

## M2.5 Secure WhatsApp sending

`POST /v1/whatsapp/messages` requires AuthContext + `whatsapp.send`, then:

- Rejects when `tenant.whatsapp_enabled` is false
- Resolves credentials from the tenant’s **active** `whatsapp_accounts` row
- `phone_number_id` from the account (tenant-bound)
- `access_token` from the account; global `WHATSAPP_ACCESS_TOKEN` only if tenant is `DEFAULT_TENANT_ID` and account token is null
- No active account / no token → `503`
- API response uses sanitized Meta `result` (message ids only); errors redacted

Webhooks (`POST /webhooks/whatsapp`):

- Require `WHATSAPP_APP_SECRET` + valid `X-Hub-Signature-256` (fail closed)
- Dev-only: `WHATSAPP_SKIP_SIGNATURE_VALIDATION=true` when `APP_ENV` is development/test/local
- Unknown `phone_number_id` is dropped (no default-tenant attribution)

## M2.6 First-user bootstrap

```bash
python scripts/bootstrap_user.py \
  --db-name bizvoice_m2_dev \
  --email owner@example.com \
  --password 'ChooseALongPassword!' \
  --tenant-id t_local \
  --role owner
```

- Allowlisted disposable DBs by default.
- Live `bizvoice` requires `ALEMBIC_ALLOW_LIVE=1` **and** `BOOTSTRAP_ALLOW_LIVE=1`.
- Never prints the password. Existing users keep their password; memberships are not silently upgraded.

## M2.4 API keys

**Format:** `bv_<env>_<8hex>_<secret>` (e.g. `bv_live_a1b2c3d4_…`).  
**Storage:** indexed `key_prefix` + HMAC-SHA256(`API_KEY_PEPPER`, raw) hex. Raw secret returned **once** on create.

| Method | Path | Auth |
|--------|------|------|
| `POST` | `/v1/tenants/{id}/api-keys` | JWT + `owner`/`admin` |
| `GET` | `/v1/tenants/{id}/api-keys` | JWT + `owner`/`admin` |
| `POST` | `/v1/tenants/{id}/api-keys/{key_id}/revoke` | JWT + `owner`/`admin` |

- API keys authenticate as `principal="api_key"` with `can_manage=True` for that tenant.
- Key management itself is **JWT-only** (keys cannot create/list/revoke keys).
- Pass via `Authorization: Bearer <raw>` or `X-Api-Key`.
- Tenant for a key comes **only** from the key row. Optional `X-BizVoice-Tenant` must match or → 403.
- Missing/short pepper → create/verify fail closed (`503` / `401`).

## M2.3 AuthContext

Trusted context after JWT + membership **or** verified API key:

- `user_id` (optional for API keys), `tenant_id`, `role` (membership when JWT; `null` for keys)
- `principal`: `user` | `api_key`
- `can_manage`: JWT `owner`/`admin`, or any valid API key

| Code | Meaning |
|------|---------|
| 401 | Missing/invalid JWT or API key (revoked/expired/wrong) |
| 403 | No membership, inactive tenant, missing `X-BizVoice-Tenant`, role insufficient, or key/header tenant mismatch |
| 404 | Cross-tenant resource (e.g. conversation UUID) |

- Conversations: select tenant via header `X-BizVoice-Tenant` (verified in DB for JWT).
- Tenant path routes: path `tenant_id` is selection only; membership or key tenant verified.
- `GET /v1/tenants`: only active tenants the user belongs to (JWT).
- `POST /v1/tenants`: creates tenant + creator `owner` membership atomically (role not client-supplied).
- `owner`/`admin`: manage tenant + create WhatsApp accounts; `member`: read-only.

## M2.2 endpoints

| Method | Path | Auth |
|--------|------|------|
| `POST` | `/v1/auth/login` | Public (email + password) |
| `GET` | `/v1/auth/me` | Bearer JWT |
| `GET` | `/v1/auth/tenants` | Bearer JWT — memberships only |

## Environment

| Variable | Purpose | Default |
|----------|---------|---------|
| `JWT_SECRET` | HS256 signing secret (required to issue/verify tokens) | empty → login returns 503 |
| `JWT_ALGORITHM` | Signing algorithm | `HS256` |
| `JWT_ACCESS_TOKEN_MINUTES` | Access token lifetime | `15` |
| `API_KEY_PEPPER` | HMAC pepper for API key hashes (min 16 chars) | empty → key create/verify fail closed |

Never commit production `JWT_SECRET` / `API_KEY_PEPPER` values. Generate long random secrets per environment.

## Password / JWT details

- Passwords hashed with **Argon2id** (`argon2-cffi`). Plaintext is never stored or logged.
- JWT `sub` = user UUID. **No `tenant_id` claim** is used as authorization.
- Tenant access comes from `memberships` rows (see `/v1/auth/tenants`) or from the API key row.

## Live database cutover

**Done (2026-11-24):** backup → `stamp 0001_baseline` → `upgrade head` with `ALEMBIC_ALLOW_LIVE=1`.  
Live `bizvoice` is at `0003_m2_auth`. Migration `0002` is idempotent for a pre-existing empty `organizations` table. Disposable DBs (e.g. `bizvoice_m2_dev`) remain for isolated tests.
