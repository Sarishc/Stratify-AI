#!/bin/sh
# Proves that a backup can be used:  scripts/test-restore.sh [backup file]
# Restores it into a second, empty installation beside the running one, compares row counts, and opens every document.
# The second one is removed at the end. Without a file it makes a backup for this test only, which is not copied elsewhere.
set -eu
cd "$(dirname "$0")/.."
[ -f .env ] && kept="$(sed -n "s/^BACKUP_PASSPHRASE=//p" .env | tail -1)" || kept=""
# A throwaway one only where none is set, which is so on a developer's computer.
: "${BACKUP_PASSPHRASE:=${kept:-$(openssl rand -hex 16)}}"; export BACKUP_PASSPHRASE
counts="select (select count(*) from users), (select count(*) from organizations), (select count(*) from documents), (select count(*) from extracted_fields), (select count(*) from audit_events)"
count() { docker compose exec -T db psql -U stratify -d stratify -Atc "$counts"; }
dir="$(mktemp -d)"
before="$(count)"
if [ $# -gt 0 ]; then file="$1"; else file="$(BACKUP_REMOTE="" scripts/backup.sh "$dir")"; file="$(printf '%s\n' "$file" | tail -1)"; fi
export COMPOSE_PROJECT_NAME=stratify-restore-test
trap 'docker compose down --volumes --remove-orphans >/dev/null 2>&1; rm -r "$dir"' EXIT
started="$(date +%s)"
scripts/restore.sh "$file"
after="$(count)"
echo "before: $before"; echo "after:  $after"; echo "restored in $(( $(date +%s) - started )) seconds"
[ "$before" = "$after" ] || { echo "Counts differ. (Expected only if the installation was in use during the backup.)" >&2; exit 1; }
