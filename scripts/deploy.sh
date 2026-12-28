#!/bin/sh
# Installs one version on this server and goes back by itself if it does not work:  scripts/deploy.sh <tag or commit>
# Backs up first, builds beside the running version, waits until the product answers, and only then remembers the version.
set -eu
main() {
  cd "$(dirname "$0")/.."
  wanted="${1:?say which tag or commit}"
  [ -f .env ] || { echo "Run scripts/setup.sh first." >&2; exit 1; }
  [ -z "$(git status --porcelain --untracked-files=no)" ] || { echo "Files here were changed by hand. Undo that first." >&2; exit 1; }
  exec 9> .deploy.lock
  if command -v flock >/dev/null; then flock -n 9 || { echo "Another deployment is running." >&2; exit 1; }; fi
  old_code="$(git rev-parse HEAD)"
  old_version="$(sed -n 's/^VERSION=//p' .env | tail -1)"
  [ "${DEPLOY_FETCH:-yes}" = no ] || git fetch --quiet --tags origin
  # A branch means the branch on the server, not an old copy of it here.
  new_code="$(git rev-parse --verify --quiet "origin/$wanted^{commit}" || git rev-parse --verify --quiet "$wanted^{commit}")" || { echo "There is no version $wanted." >&2; exit 1; }
  new_version="$(git rev-parse --short=12 "$new_code")"
  running="$(docker compose ps --status running --quiet db)"
  [ -z "$running" ] || scripts/backup.sh
  git checkout --quiet --detach "$new_code"
  echo "Building $new_version. ${old_version:-Nothing} keeps running."
  if VERSION="$new_version" docker compose build --quiet && VERSION="$new_version" docker compose up -d --no-build --wait && works; then
    { grep -v '^VERSION=' .env; echo "VERSION=$new_version"; } > .env.new && chmod 600 .env.new && mv .env.new .env
    echo "Running $new_version."
    return 0
  fi
  echo "$new_version does not work. Its last lines:" >&2
  VERSION="$new_version" docker compose logs --tail 40 api worker migrate >&2 || true
  git checkout --quiet --detach "$old_code"
  if [ -n "$running" ] && [ -n "$old_version" ]; then
    # Changes to the database only ever add, so the old version runs on the new layout (DEPLOYMENT_PLAN.md, "Roll back").
    # --no-deps: the old version does not know the newer change to the database, and must not try to apply its own.
    VERSION="$old_version" docker compose up -d --no-build --no-deps --wait api worker scheduler web proxy
    if VERSION="$old_version" works; then echo "Back on $old_version." >&2; else echo "The old version does not work either. See 'If the machine is lost'." >&2; fi
  fi
  exit 1
}
# The database, the queue and the reading worker, asked from inside so that neither DNS nor certificates matter.
works() {
  for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22 23 24; do
    docker compose exec -T api python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/api/v1/status', timeout=5)" 2>/dev/null && return 0
    sleep 5
  done
  return 1
}
# Read whole before it starts, because the checkout replaces this file.
main "$@"; exit
