#!/usr/bin/env bash
# Run M1 Step 3 disposable-DB tests for 0002_m1_tenant_hygiene.
# Never targets the normal `bizvoice` database.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

export PGHOST="${PGHOST:-127.0.0.1}"
export PGPORT="${PGPORT:-5433}"
export PGUSER="${PGUSER:-bizvoice}"
export PGPASSWORD="${PGPASSWORD:-bizvoice}"

echo "=== M1 Step 3: disposable guard unit tests ==="
.venv/bin/pytest -q tests/test_m1_disposable_guard.py

echo "=== M1 Step 3: 0002 hygiene on allowlisted disposable DBs only ==="
.venv/bin/pytest -q tests/test_m1_0002_hygiene.py -s

echo "=== Confirm live bizvoice untouched ==="
psql -h "$PGHOST" -p "$PGPORT" -U "$PGUSER" -d bizvoice -c \
  "SELECT current_database(), to_regclass('public.alembic_version') AS alembic,
          (SELECT COUNT(*) FROM whatsapp_messages) AS messages;"

echo "OK: Step 3 disposable tests complete"
