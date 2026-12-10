#!/usr/bin/env sh
set -eu

BACKUP_DIR="${BACKUP_DIR:-backups}"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-14}"
mkdir -p "$BACKUP_DIR"
TS=$(date +%Y%m%d_%H%M%S)

if [ -n "${POSTGRES_DB:-}" ]; then
  OUT_FILE="${BACKUP_DIR}/prophecy_${TS}.dump"
  pg_dump -U "${POSTGRES_USER:-prophecy}" -h "${POSTGRES_HOST:-localhost}" -Fc "${POSTGRES_DB}" > "$OUT_FILE"
  echo "PostgreSQL compressed dump saved to ${OUT_FILE}"
elif [ -f "./prophecy_dev.db" ]; then
  OUT_FILE="${BACKUP_DIR}/prophecy_dev_${TS}.db"
  python -c "import sqlite3, sys; src=sqlite3.connect('./prophecy_dev.db'); dst=sqlite3.connect(sys.argv[1]); src.backup(dst); dst.close(); src.close()" "$OUT_FILE"
  echo "Atomic SQLite backup saved to ${OUT_FILE}"
else
  echo "No database target detected; set POSTGRES_DB or ensure ./prophecy_dev.db exists." >&2
  exit 1
fi

if [ "$RETENTION_DAYS" -gt 0 ] 2>/dev/null; then
  find "$BACKUP_DIR" -type f \( -name "*.dump" -o -name "*.sql" -o -name "*.db" \) -mtime "+${RETENTION_DAYS}" -delete || true
fi
