#!/usr/bin/env bash
# Verified database restore: verify SHA-256 checksum, decompress, restore, and measure RTO.
set -euo pipefail

OFFSITE_DIR="${OFFSITE_DIR:-offsite_backups}"
START=$(python3 -c "import time; print(time.time())")
LATEST=$(ls -1t "${OFFSITE_DIR}"/*.gz | head -n 1)

echo "[restore] verifying checksum for ${LATEST}..."
(cd "$OFFSITE_DIR" && sha256sum -c "$(basename "$LATEST").sha256")

if [[ "$LATEST" == *.sql.gz ]]; then
    : "${DATABASE_URL:?Set DATABASE_URL for PostgreSQL restore}"
    gunzip -c "$LATEST" | psql "$DATABASE_URL"
    ROWS=$(psql "$DATABASE_URL" -tAc "SELECT COUNT(*) FROM tasks;")
    echo "[restore] PostgreSQL tasks restored: ${ROWS}"
else
    DB_PATH="${SQLITE_PATH:-data/tasks.db}"
    mkdir -p "$(dirname "$DB_PATH")"
    gunzip -c "$LATEST" > "$DB_PATH"
    python3 - "$DB_PATH" <<'PY'
import sqlite3
import sys

conn = sqlite3.connect(sys.argv[1])
print("[restore] integrity_check:", conn.execute("PRAGMA integrity_check").fetchone()[0])
print("[restore] rows restored:", conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0])
conn.close()
PY
fi

RTO=$(python3 -c "import time; print(round(time.time() - $START, 3))")
echo "[restore] RTO (restore duration): ${RTO} s"
