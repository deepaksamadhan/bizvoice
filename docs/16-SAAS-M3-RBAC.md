# 16 — SaaS M3: Admin RBAC

## Status

| Task | Status |
|------|--------|
| M3.1 Plan | Done |
| M3.2 Schema (`0004_m3_rbac`) | Done |
| M3.3 Platform super-admin (`/v1/admin`) | Done |
| M3.4 Tenant RBAC APIs + `require_permission` | Done |
| M3.5 Tests + docs freeze | Done |

Alembic head: **`0004_m3_rbac`**. Frontend console wiring is **out of scope** for M3.

---

## Layers

### Platform (BizVoice ops)

- Column: `users.is_platform_admin`
- Gate: JWT + `get_platform_admin` (API keys never qualify)
- Routes:
  - `GET /v1/admin/tenants`
  - `PATCH /v1/admin/tenants/{id}`
  - `POST /v1/admin/users/{id}/platform-admin`
- `/v1/auth/me` includes `is_platform_admin`
- `bootstrap_user.py --platform-admin`
- Cannot revoke the last active platform admin

### Tenant RBAC

**Tables:** `permissions`, `roles`, `role_permissions`, `user_roles`  
**Legacy:** `memberships.role` kept; used as permission fallback when no `user_roles` rows.

**Catalog** (`app/auth/permissions_catalog.py`):  
`tenants.read|write`, `members.read|write`, `roles.read|write`, `api_keys.read|write`, `whatsapp.read|send|write`

**System roles** (per tenant, seeded): `owner` / `admin` (all codes), `member` (`tenants.read`, `whatsapp.read`)

**APIs** (JWT + tenant path; `require_user_permission`):

| Method | Path |
|--------|------|
| `GET` | `/v1/tenants/{id}/permissions` |
| `GET` | `/v1/tenants/{id}/roles` |
| `POST` | `/v1/tenants/{id}/roles` |
| `PUT` | `/v1/tenants/{id}/roles/{role_id}/permissions` |
| `GET` | `/v1/tenants/{id}/members` |
| `PUT` | `/v1/tenants/{id}/members/{user_id}/roles` |

System role permission sets are **read-only**. Custom roles are editable.

---

## Enforcement

- `require_permission(ctx, db, code)` — users via `user_roles` (+ membership fallback); API keys via fixed set
- API key permissions: `tenants.read`, `whatsapp.read`, `whatsapp.send` only
- Wired on: tenant get/patch, WhatsApp accounts, conversations, WhatsApp send, API key CRUD
- Create-tenant / bootstrap seed system roles + assign creator `owner` `user_role`

---

## Tests (disposable)

| File | Focus |
|------|--------|
| `tests/test_m3_0004_rbac_schema.py` | Migration / seed / ORM |
| `tests/test_m3_platform_admin.py` | `/v1/admin` |
| `tests/test_m3_tenant_rbac.py` | Role/permission APIs + denies |

Disposable DB: `bizvoice_m3_0004_rbac`. Live upgrades use backup + `ALEMBIC_ALLOW_LIVE=1`.

---

## Out of scope (post-M3)

- Frontend console RBAC UI
- Org-level roles
- Impersonation
- Free-form permission codes from clients
