#!/bin/sh
# Refuses customer documents, answers to real invoices, backups and settings files in what Git tracks.
#   scripts/check-private.sh            every tracked file (GitHub's checks)
#   scripts/check-private.sh --staged   what is about to be committed (.githooks/pre-commit)
set -eu
cd "$(git rev-parse --show-toplevel)"
if [ "${1:-}" = --staged ]; then files="$(git diff --cached --name-only --diff-filter=AMR)"; else files="$(git ls-files)"; fi
bad="$(printf '%s\n' "$files" | grep -E '^(data|backups|backend/data|backend/evals/answers)/|(^|/)\.env($|\.)|\.(dump|enc|parquet)$|(^|/)(answers|timing|export)\.csv$' | grep -v '\.env\.example$' || true)"
[ -z "$bad" ] || { echo "These belong on this computer only, not in Git:" >&2; printf '%s\n' "$bad" >&2; exit 1; }
