#!/bin/bash
# =============================================================================
#  Create Keycloak's database inside the shared PostgreSQL server.
#
#  Keycloak needs its own database but does not create it. Running one
#  PostgreSQL server with two databases keeps the prototype footprint small;
#  production would separate them.
#
#  Idempotent: safe to run on every `docker compose up`.
# =============================================================================
set -euo pipefail

KEYCLOAK_DB="${KEYCLOAK_DB:-keycloak}"

echo "SL-DLRBVP: ensuring database '${KEYCLOAK_DB}' exists..."

# Connect to the default maintenance database to issue CREATE DATABASE.
exists="$(psql -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname = '${KEYCLOAK_DB}'" || true)"

if [ "${exists}" = "1" ]; then
  echo "SL-DLRBVP: database '${KEYCLOAK_DB}' already present. Nothing to do."
else
  # CREATE DATABASE cannot run inside a transaction block.
  psql -d postgres -v ON_ERROR_STOP=1 -c "CREATE DATABASE \"${KEYCLOAK_DB}\" ENCODING 'UTF8'"
  echo "SL-DLRBVP: database '${KEYCLOAK_DB}' created."
fi
