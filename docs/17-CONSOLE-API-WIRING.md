# 17 — Console ↔ FastAPI wiring

## Status

| Task | Status |
|------|--------|
| C1 Plan (this doc) | Done |
| C2 Login + token/tenant context | Done |
| C3 Tenants / settings live APIs | Done |
| C4 Members / roles / API keys UI | Done |
| C5 WhatsApp conversations / send | Done |

**Console API wiring C1–C5 complete.** M8 added module clients for Integrations / Tools / platform Conversations.

---

## 1. Current state (inspection)

| Piece | Today |
|-------|--------|
| `web/` | Next.js App Router; AuthGate + live module pages |
| `src/lib/api/client.ts` | Bearer + `X-BizVoice-Tenant` + refresh |
| `src/lib/env.ts` | `NEXT_PUBLIC_API_BASE_URL` (default `http://localhost:8000`) |
| Health | `BackendStatusCard` hits `/health` |
| Settings / WhatsApp / Agents / Knowledge | Live |
| Integrations / Tools / Conversations | Live (M8) |
| Backend | M2–M7 + RBAC; CORS allows `:3000` |

---

## 2. Design

### Auth session (C2)

- Page: `/login` (email + password → `POST /v1/auth/login`)
- Store `access_token` in `sessionStorage` (or httpOnly cookie later — start with sessionStorage)
- After login: `GET /v1/auth/me` + `GET /v1/auth/tenants`
- Tenant picker → persist selected `tenant_id`; send `X-BizVoice-Tenant` on tenant-scoped calls
- Extend `apiRequest` to attach `Authorization: Bearer …` (+ tenant header when set)
- On 401 → clear session → redirect `/login`
- Protect `/app/*` with a client auth gate (middleware optional later)

### Settings (C3)

Wire `/app/settings` to real data for **selected tenant**:

- Tenant profile: `GET/PATCH /v1/tenants/{id}`
- Kill switches: `whatsapp_enabled` / `voice_enabled` via patch
- List API keys: `GET /v1/tenants/{id}/api-keys` (masked prefix only)
- Create/revoke keys (show raw **once** on create)

### Members & roles (C4)

New console section under Settings (or `/app/settings/access`):

- `GET …/members`, `GET …/roles`, `GET …/permissions`
- Create custom role; `PUT` role permissions; `PUT` member roles
- Hide write actions when permission denied (403 → toast)

Platform admin (`is_platform_admin`): optional later — list all tenants via `/v1/admin/tenants` (not C2–C5 required).

### WhatsApp (C5)

`/app/whatsapp`:

- `GET /v1/conversations` (+ messages for selected thread)
- Send: `POST /v1/whatsapp/messages` (text) with auth + tenant
- Keep voice/knowledge pages static until their APIs exist

---

## 3. Out of scope (this series)

- Full CRM / contacts / campaigns
- Voice call APIs (`GET /v1/calls` not ready)
- Refresh tokens / cookie auth
- Production deploy / SSO
- Changing backend RBAC catalog

---

## 4. Env

```bash
# web/.env.local
NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000
```

Backend must be running with migrated DB + bootstrap user.

---

## 5. Task order

1. **C1** Plan — done  
2. **C2** Login + auth client + tenant context — done (`/login`, AuthProvider, Bearer + `X-BizVoice-Tenant`)  
3. **C3** Settings ↔ tenant + API keys — done (`/app/settings`: profile, kill switches, list/create/revoke keys)  
4. **C4** Members / roles UI — done (`/app/settings/access`: list members/roles/permissions, create custom role, edit perms, assign member roles)  
5. **C5** WhatsApp list + send — done (`/app/whatsapp`: conversations list, thread messages, text send via `POST /v1/whatsapp/messages`)  

**Series complete.** No further C-tasks pending in this track.

---

## 6. M8 module clients (Product Console core)

| Console route | Client | Backend |
|---------------|--------|---------|
| `/app/integrations` | `lib/api/integrations.ts` | `/v1/integrations/*` |
| `/app/tools` | `lib/api/tools.ts` | `/v1/tools`, `/v1/tools/invocations` |
| `/app/conversations` | `lib/api/conversations.ts` | `/v1/platform/conversations` |

Nav IA: `lib/nav.ts` — Workspace / Channels / Platform / Admin / Preview (scaffolds demoted).
