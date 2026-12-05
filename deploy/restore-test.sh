#!/usr/bin/env bash
# Prove the newest backup can really be restored. Run it monthly (and after changing the backup):
#   DATABASE_URL=... /srv/project-party/deploy/restore-test.sh
# It restores into a SCRATCH database or file (never the live one), checks that the key tables have
# rows and that the migration version is there, unpacks the uploads into a temp folder, then cleans up.
set -euo pipefail
BACKUP_DIR="${BACKUP_DIR:-/srv/project-party/backups}"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

latest() { ls -1t "$BACKUP_DIR"/$1 2>/dev/null | head -1; }
db="$(latest 'db-*')" ; up="$(latest 'uploads-*')"
[[ -n "$db" && -n "$up" ]] || { echo "FAILED: no backup found in $BACKUP_DIR"; exit 1; }
echo "restoring $(basename "$db") and $(basename "$up")"

count() { echo "  $1: $2"; }
if [[ "$db" == *.dump ]]; then
  scratch="restore_test_$$"
  admin_url="${DATABASE_URL/+asyncpg/}"; admin_url="${admin_url%/*}/postgres"
  psql "$admin_url" -qc "CREATE DATABASE $scratch"
  trap 'psql "$admin_url" -qc "DROP DATABASE IF EXISTS $scratch" >/dev/null; rm -rf "$work"' EXIT
  pg_restore --no-owner --dbname "${admin_url%/*}/$scratch" "$db"
  q() { psql "${admin_url%/*}/$scratch" -Atc "$1"; }
else
  cp "$db" "$work/restore.sqlite"
  q() { sqlite3 "$work/restore.sqlite" "$1"; }
fi

for t in users profiles parties bookings payments; do
  n="$(q "SELECT count(*) FROM $t")"; count "$t" "$n"
done
version="$(q "SELECT version_num FROM alembic_version")"; count "migration version" "$version"
[[ -n "$version" ]] || { echo "FAILED: no migration version in the restored database"; exit 1; }
[[ "$(q 'SELECT count(*) FROM users')" -gt 0 ]] || { echo "FAILED: the restored database has no users"; exit 1; }

tar -xzf "$up" -C "$work"
echo "  uploads: $(find "$work" -type f \( -name '*.webp' -o -name '*.png' -o -name '*.jpg' \) | wc -l | tr -d ' ') pictures"
echo "OK: the backup restores."
