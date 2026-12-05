#!/usr/bin/env bash
# Nightly backup: the database plus the uploaded photos, with 14 days kept. Run from cron:
#   17 3 * * *  /srv/project-party/deploy/backup.sh >> /var/log/project-party-backup.log 2>&1
# Face photos waiting for an admin to look at them live in uploads/private and are included: protect the backup folder
# like the live server (encrypted disk, same access). Copy the folder off the machine as well.
set -euo pipefail
BACKUP_DIR="${BACKUP_DIR:-/srv/project-party/backups}"
UPLOADS_DIR="${UPLOADS_DIR:-/srv/project-party/uploads}"
KEEP_DAYS="${KEEP_DAYS:-14}"
stamp="$(date +%Y%m%d-%H%M%S)"
mkdir -p "$BACKUP_DIR"
umask 077

if [[ "${DATABASE_URL:-}" == postgresql* ]]; then
  # pg_dump wants a plain postgres URL, not the SQLAlchemy one
  pg_dump "${DATABASE_URL/+asyncpg/}" --format=custom --file "$BACKUP_DIR/db-$stamp.dump"
else
  db_file="${DATABASE_URL#sqlite+aiosqlite:///}"
  sqlite3 "$db_file" ".backup '$BACKUP_DIR/db-$stamp.sqlite'"   # safe while the app is running
fi
tar -czf "$BACKUP_DIR/uploads-$stamp.tar.gz" -C "$UPLOADS_DIR" .

find "$BACKUP_DIR" -type f \( -name 'db-*' -o -name 'uploads-*' \) -mtime +"$KEEP_DAYS" -delete
echo "backup $stamp done"
