#!/usr/bin/env sh
set -eu
mkdir -p backups
TS=$(date +%Y%m%d_%H%M%S)
if [ -n "${POSTGRES_DB:-}" ]; then
  pg_dump -U "${POSTGRES_USER:-prophecy}" -h "${POSTGRES_HOST:-localhost}" "${POSTGRES_DB}" > "backups/prophecy_${TS}.sql"
  echo "PostgreSQL backup saved to backups/prophecy_${TS}.sql"
elif [ -f "./prophecy_dev.db" ]; then
  cp ./prophecy_dev.db "backups/prophecy_dev_${TS}.db"
  echo "SQLite backup saved to backups/prophecy_dev_${TS}.db"
fi
