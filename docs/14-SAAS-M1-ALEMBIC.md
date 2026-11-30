# 14 — SaaS M1: Alembic schema ownership

## Ownership rule

**Alembic is the only schema owner.** Application startup must not call
`Base.metadata.create_all`, `drop_all`, or ad-hoc `ALTER TABLE` / `CREATE INDEX`
to mutate the database.

- Migrations live under `backend/alembic/versions/`
  (`0001_baseline`, `0002_m1_tenant_hygiene`, `0003_m2_auth`, …).
  Current head advances with each approved milestone; live cutover remains a
  separate ops step.
- Runtime uses `check_db_ready()` (non-mutating). If the DB is not at Alembic
  head, readiness **fails clearly** and startup **skips** `seed_defaults`.
- Disposable migration/test DBs must use allowlisted names only (never `bizvoice`).

## Tenant filtering vs auth

M1 `tenant_scope` helpers require callers to pass `tenant_id`. That is **not**
authentication or authorization. **M2** adds API keys / RBAC.

## Disposable databases

Allowlisted names include (see `app/db/disposable_guard.py`):

- `bizvoice_m1_fresh`, `bizvoice_m1_existing`, `bizvoice_m1_restore`
- `bizvoice_m1_0002_fresh`, `bizvoice_m1_0002_existing`
- `bizvoice_m1_0004_scope`
- `bizvoice_m1_0005_seed`
- `bizvoice_m2_0003_auth`

Set `ALEMBIC_DATABASE_URL` to the disposable URL. Bare `alembic upgrade` against
the default `.env` `DATABASE_URL` is refused unless `ALEMBIC_ALLOW_LIVE=1`.

## Seed

After readiness passes, `seed_defaults`:

1. Ensures exactly one `org_local` organization.
2. Creates/updates only the configured default tenant (`DEFAULT_TENANT_ID` /
   `t_local`) and links it to `org_local`.
3. Never selects an arbitrary other tenant for that link.
4. Preserves WhatsApp account seed from `.env` for that tenant.

## Live database cutover

**Completed 2026-11-24** on `bizvoice`: backup → `stamp 0001_baseline` →
`upgrade head` (`ALEMBIC_ALLOW_LIVE=1`). Head is `0003_m2_auth`.

Migration `0002` is idempotent when an empty `organizations` table already
existed from pre-Alembic `create_all`. WhatsApp message rows were preserved.

Routine disposable work still uses allowlisted DB names only — never drop or
downgrade live as part of normal tests.
