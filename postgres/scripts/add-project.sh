#!/usr/bin/env bash
# Create (or re-apply) a project database + owner account on the shared pgvector instance.
# Usage: scripts/add-project.sh <db_name> <user_name>
set -euo pipefail

cd "$(dirname "$0")/.."

die() { echo "error: $*" >&2; exit 1; }

[ $# -eq 2 ] || die "usage: scripts/add-project.sh <db_name> <user_name>"
DB_NAME=$1
USER_NAME=$2

NAME_RE='^[a-z][a-z0-9_]{0,62}$'
[[ $DB_NAME =~ $NAME_RE ]] || die "db_name must match $NAME_RE"
[[ $USER_NAME =~ $NAME_RE ]] || die "user_name must match $NAME_RE"
case $DB_NAME in postgres|template0|template1) die "db_name '$DB_NAME' is reserved" ;; esac
case $USER_NAME in postgres|pg_*) die "user_name '$USER_NAME' is reserved" ;; esac
[[ $USER_NAME == "$DB_NAME" || $USER_NAME == "${DB_NAME}_"* ]] \
  || die "user_name must be '$DB_NAME' or start with '${DB_NAME}_'"

[ -f .env ] || die ".env not found in $(pwd); copy .env.example first"

PW_VAR="$(printf '%s' "$USER_NAME" | tr '[:lower:]' '[:upper:]')_PASSWORD"

PASSWORD=$(grep -E "^${PW_VAR}=" .env | tail -n 1 | cut -d= -f2- || true)
if [ -z "$PASSWORD" ]; then
  PASSWORD=$(openssl rand -base64 64 | tr -dc 'A-Za-z0-9')
  PASSWORD=${PASSWORD:0:40}
  [ ${#PASSWORD} -ge 32 ] || die "password generation failed"
  [ -z "$(tail -c 1 .env)" ] || echo >> .env
  printf '%s=%s\n' "$PW_VAR" "$PASSWORD" >> .env
  echo "generated new password -> .env:${PW_VAR}"
else
  echo "reusing existing password from .env:${PW_VAR}"
fi
chmod 600 .env

psql_admin() { docker compose exec -T pgvector psql -U postgres -v ON_ERROR_STOP=1 -q "$@"; }

docker compose exec -T pgvector pg_isready -U postgres -d postgres -q \
  || die "container 'pgvector' is not ready; run 'docker compose up -d' first"

EXISTING_OWNER=$(psql_admin -d postgres -tA \
  -c "SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname = '$DB_NAME'")
if [ -n "$EXISTING_OWNER" ] && [ "$EXISTING_OWNER" != "$USER_NAME" ]; then
  die "database '$DB_NAME' already exists and is owned by '$EXISTING_OWNER', not '$USER_NAME'"
fi

psql_admin -d postgres <<SQL
\set db_name '$DB_NAME'
\set role_name '$USER_NAME'
\set role_pw '$PASSWORD'

SELECT format('CREATE ROLE %I LOGIN', :'role_name')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'role_name') \gexec

ALTER ROLE :"role_name" WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE
  NOREPLICATION NOBYPASSRLS PASSWORD :'role_pw';

SELECT format('CREATE DATABASE %I OWNER %I ENCODING ''UTF8''', :'db_name', :'role_name')
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = :'db_name') \gexec

REVOKE ALL ON DATABASE :"db_name" FROM PUBLIC;
REVOKE CONNECT, TEMPORARY ON DATABASE postgres FROM PUBLIC;

\c :"db_name"
CREATE EXTENSION IF NOT EXISTS vector;
SQL

PORT=$(grep -E '^PG_PORT=' .env | tail -n 1 | cut -d= -f2- || true)
echo "ok: database '$DB_NAME', owner '$USER_NAME', extension vector enabled"
echo "connection: postgresql://${USER_NAME}:<\$${PW_VAR}>@127.0.0.1:${PORT:-5432}/${DB_NAME}"
echo "password: see ${PW_VAR} in $(pwd)/.env"
