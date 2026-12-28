#!/bin/sh
# Restores a backup into an installation whose database is EMPTY:  scripts/restore.sh backups/stratify-….tar.enc
# It refuses to touch a database that already has users. ENCRYPTION_KEY in .env must be the one used when
# the backup was made, or the documents cannot be opened.
set -eu
cd "$(dirname "$0")/.."
: "${BACKUP_PASSPHRASE:?set BACKUP_PASSPHRASE}"
export BACKUP_PASSPHRASE
umask 077
work="$(mktemp -d)"; trap 'rm -r "$work"' EXIT
openssl enc -d -aes-256-cbc -pbkdf2 -iter 600000 -pass env:BACKUP_PASSPHRASE -in "$1" -out "$work/all.tar"
tar -C "$work" -xf "$work/all.tar"
docker compose up -d --wait db redis
sql() { docker compose exec -T db psql -v ON_ERROR_STOP=1 -U stratify -d stratify -Atc "$1"; }
if [ "$(sql "select to_regclass('public.users') is not null")" = t ] && [ "$(sql 'select count(*) from users')" != 0 ]; then
  echo "This database already has users. Restore into a new installation." >&2; exit 1
fi
docker compose exec -T db pg_restore -U stratify -d stratify --clean --if-exists --exit-on-error --single-transaction < "$work/database.dump"
docker compose run --rm --no-deps -T --entrypoint tar worker -C /data -xf - < "$work/documents.tar"
docker compose run --rm -T migrate
docker compose run --rm --no-deps -T worker python -m app.verify_storage
echo "Restored. Start everything with: docker compose up -d"
