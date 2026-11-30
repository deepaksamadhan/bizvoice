#!/usr/bin/env bash
# Fail-closed backup of the BizVoice Postgres database.
# Prefers docker exec pg_dump (matches container PG 16) over host pg_dump.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKUP_DIR="${BACKUP_DIR:-$ROOT_DIR/backups}"
TIMESTAMP="$(date +%Y%m%d_%H%M%S)"
OUT_FILE="${BACKUP_DIR}/bizvoice_${TIMESTAMP}.sql"

CONTAINER="${BIZVOICE_DB_CONTAINER:-bizvoice-db}"
PGDATABASE="${PGDATABASE:-bizvoice}"
PGUSER="${PGUSER:-bizvoice}"

mkdir -p "$BACKUP_DIR"

echo "Backing up database=${PGDATABASE} → ${OUT_FILE}"

if docker ps --format '{{.Names}}' | grep -qx "$CONTAINER"; then
  if ! docker exec -e PGPASSWORD="${PGPASSWORD:-bizvoice}" "$CONTAINER" \
    pg_dump -U "$PGUSER" -d "$PGDATABASE" --no-owner --no-acl --format=plain \
    >"$OUT_FILE"
  then
    echo "ERROR: docker exec pg_dump failed" >&2
    rm -f "$OUT_FILE"
    exit 1
  fi
else
  # Fallback: host tools (must match server major version)
  PGHOST="${PGHOST:-127.0.0.1}"
  PGPORT="${PGPORT:-5433}"
  export PGPASSWORD="${PGPASSWORD:-bizvoice}"
  if ! command -v pg_dump >/dev/null 2>&1; then
    echo "ERROR: pg_dump not found and container $CONTAINER is not running" >&2
    exit 1
  fi
  if ! pg_dump --host="$PGHOST" --port="$PGPORT" --username="$PGUSER" \
    --dbname="$PGDATABASE" --no-owner --no-acl --format=plain --file="$OUT_FILE"
  then
    echo "ERROR: pg_dump failed" >&2
    rm -f "$OUT_FILE"
    exit 1
  fi
fi

if [[ ! -f "$OUT_FILE" ]]; then
  echo "ERROR: backup file was not created: $OUT_FILE" >&2
  exit 1
fi

SIZE="$(wc -c <"$OUT_FILE" | tr -d ' ')"
if [[ "$SIZE" -le 0 ]]; then
  echo "ERROR: backup file is empty: $OUT_FILE" >&2
  rm -f "$OUT_FILE"
  exit 1
fi

# Reject dumps that require newer server features than PG16 container
if grep -q 'transaction_timeout' "$OUT_FILE" || grep -q 'pg_attver' "$OUT_FILE"; then
  echo "ERROR: dump looks incompatible with Postgres 16 (host pg_dump too new?). Use docker exec path." >&2
  rm -f "$OUT_FILE"
  exit 1
fi

echo "OK: backup created (${SIZE} bytes)"
echo "$OUT_FILE"
