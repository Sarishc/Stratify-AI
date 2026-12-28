#!/bin/sh
# Backend tests with nothing installed but Docker:  scripts/test-in-docker.sh tests/test_billing.py
# The containers are removed afterwards. It cannot touch a running installation.
set -eu
cd "$(dirname "$0")/.."
export STRIPE_SANDBOX_KEY="${STRIPE_SANDBOX_KEY:-}"
run() { docker compose -f deploy/compose.tests.yaml "$@"; }
trap 'run down --volumes >/dev/null 2>&1' EXIT
run up -d --wait db redis >/dev/null 2>&1
run exec -T db psql -qU postgres -v ON_ERROR_STOP=1 \
  -c "CREATE ROLE stratify LOGIN CREATEDB PASSWORD 'stratify'" -c "CREATE ROLE stratify_app LOGIN NOBYPASSRLS PASSWORD 'app'"
run build -q tests >/dev/null
# The image has everything but the test tools; those few are plain Python.
run run --rm -T tests 'grep -E "^(pytest|pytest-timeout|iniconfig|pluggy|pygments|reportlab)==" requirements-dev.txt | cut -d" " -f1 > /tmp/r.txt
pip install -q --no-cache-dir --no-deps --disable-pip-version-check --root-user-action=ignore --target /tmp/dev -r /tmp/r.txt; exec python -m pytest -p no:cacheprovider "$@"' -- "$@"
