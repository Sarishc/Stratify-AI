#!/bin/sh
# Runs once, when the database is first created. The application connects as this role,
# which owns nothing and cannot bypass row-level security. Migrations grant it table access.
set -eu
psql -v ON_ERROR_STOP=1 -v pw="$APP_DB_PASSWORD" -U "$POSTGRES_USER" -d "$POSTGRES_DB" <<'SQL'
CREATE ROLE stratify_app LOGIN PASSWORD :'pw' NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
SQL
