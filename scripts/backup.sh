#!/bin/sh
# Writes one encrypted backup of the database and the stored documents:  scripts/backup.sh [directory]
# BACKUP_PASSPHRASE, from .env, is required: the database holds amounts and names in readable form.
# Schedule it every night. BACKUP_REMOTE copies it elsewhere with rclone (set but empty: no copy); BACKUP_KEEP_DAYS clears out old local ones.
set -eu
cd "$(dirname "$0")/.."
setting() { [ -f .env ] && sed -n "s/^$1=//p" .env | tail -1 || true; }
: "${BACKUP_PASSPHRASE:=$(setting BACKUP_PASSPHRASE)}" "${BACKUP_REMOTE=$(setting BACKUP_REMOTE)}" "${BACKUP_KEEP_DAYS:=$(setting BACKUP_KEEP_DAYS)}"
: "${BACKUP_PASSPHRASE:?set BACKUP_PASSPHRASE, and keep it apart from the backups}"
export BACKUP_PASSPHRASE
out="${1:-backups}"; umask 077; mkdir -p "$out"
work="$(mktemp -d)"; trap 'rm -r "$work"' EXIT
# The database first: a file without a record is harmless, a record without its file is not.
docker compose exec -T db pg_dump -U stratify -Fc stratify > "$work/database.dump"
docker compose run --rm --no-deps -T --entrypoint tar worker -C /data -cf - documents > "$work/documents.tar"
name="$out/stratify-$(date -u +%Y%m%dT%H%M%SZ).tar.enc"
tar -C "$work" -cf "$work/all.tar" database.dump documents.tar
openssl enc -aes-256-cbc -pbkdf2 -iter 600000 -salt -pass env:BACKUP_PASSPHRASE -in "$work/all.tar" -out "$name.part"
# Read it back before calling it a backup.
openssl enc -d -aes-256-cbc -pbkdf2 -iter 600000 -pass env:BACKUP_PASSPHRASE -in "$name.part" | cmp - "$work/all.tar"
mv "$name.part" "$name"
[ -z "$BACKUP_REMOTE" ] || rclone copy "$name" "$BACKUP_REMOTE"
# Only now, so that a failed copy is noticed too (backend/app/services/watch.py).
docker compose exec -T redis redis-cli set stratify:backup:last "$(date +%s)" >/dev/null
[ -z "$BACKUP_KEEP_DAYS" ] || find "$out" -maxdepth 1 -name 'stratify-*.tar.enc' -mtime "+$BACKUP_KEEP_DAYS" -delete
echo "$name"
