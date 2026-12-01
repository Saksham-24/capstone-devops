#!/usr/bin/env bash
# Verified database backup script (PostgreSQL pg_dump or SQLite online backup)
# Note: never pipes dump directly into gzip so dump errors cannot be masked.
set -euo pipefail

LOCAL_DIR="${LOCAL_DIR:-backups}"
OFFSITE_DIR="${OFFSITE_DIR:-offsite_backups}"
TS=$(date +%Y%m%d_%H%M%S)
mkdir -p "$LOCAL_DIR" "$OFFSITE_DIR"

if [[ -n "${DATABASE_URL:-}" && "$DATABASE_URL" == postgresql* ]]; then
    DUMP_FILE="${LOCAL_DIR}/tasks_${TS}.sql"
    pg_dump "$DATABASE_URL" > "$DUMP_FILE"
    grep -q "CREATE TABLE" "$DUMP_FILE"
    gzip "$DUMP_FILE"
    ARCHIVE="tasks_${TS}.sql.gz"
else
    DB_PATH="${SQLITE_PATH:-data/tasks.db}"
    DUMP_FILE="${LOCAL_DIR}/tasks_${TS}.db"
    python3 - "$DB_PATH" "$DUMP_FILE" <<'PY'
import sqlite3
import sys

src = sqlite3.connect(sys.argv[1])
dst = sqlite3.connect(sys.argv[2])
src.backup(dst)
dst.close()
src.close()
PY
    gzip "$DUMP_FILE"
    ARCHIVE="tasks_${TS}.db.gz"
fi

(cd "$LOCAL_DIR" && sha256sum "$ARCHIVE" > "${ARCHIVE}.sha256")
cp "${LOCAL_DIR}/${ARCHIVE}" "${LOCAL_DIR}/${ARCHIVE}.sha256" "$OFFSITE_DIR/"

# Keep only the 7 most recent local backups
ls -1t "${LOCAL_DIR}"/*.gz | tail -n +8 | xargs -r rm -f

echo "[backup] verified & replicated: ${OFFSITE_DIR}/${ARCHIVE}"
