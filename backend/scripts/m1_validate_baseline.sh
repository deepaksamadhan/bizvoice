#!/usr/bin/env bash
# Validate 0001_baseline on a disposable DB on Docker Postgres :5433 only.
# Never targets the normal `bizvoice` database.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

export PGHOST="${PGHOST:-127.0.0.1}"
export PGPORT="${PGPORT:-5433}"
export PGUSER="${PGUSER:-bizvoice}"
export PGPASSWORD="${PGPASSWORD:-bizvoice}"

DISPOSABLE_DB="bizvoice_m1_fresh"
if [[ "$DISPOSABLE_DB" == "bizvoice" ]]; then
  echo "REFUSING to target normal development database bizvoice" >&2
  exit 1
fi
export ALEMBIC_DATABASE_URL="postgresql+asyncpg://${PGUSER}:${PGPASSWORD}@${PGHOST}:${PGPORT}/${DISPOSABLE_DB}"

echo "Using disposable DB name: ${DISPOSABLE_DB}"
echo "Using ALEMBIC_DATABASE_URL: ${ALEMBIC_DATABASE_URL}"

dropdb -h "$PGHOST" -p "$PGPORT" -U "$PGUSER" --if-exists "$DISPOSABLE_DB"
createdb -h "$PGHOST" -p "$PGPORT" -U "$PGUSER" "$DISPOSABLE_DB"

.venv/bin/alembic upgrade 0001_baseline
.venv/bin/python scripts/schema_snapshot.py > backups/fresh_0001_schema.json
.venv/bin/python scripts/compare_schemas.py backups/live_schema_step2.json backups/fresh_0001_schema.json

echo "OK: baseline validation complete on ${DISPOSABLE_DB}"
echo "Confirm live bizvoice still unstamped:"
psql -h "$PGHOST" -p "$PGPORT" -U "$PGUSER" -d bizvoice -c \
  "SELECT to_regclass('public.alembic_version') AS live_alembic; SELECT COUNT(*) AS messages FROM whatsapp_messages;"
