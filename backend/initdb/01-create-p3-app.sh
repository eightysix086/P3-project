#!/bin/sh
set -eu

# The image's postgres role is used only for one-time local initialization.
# P3 connects with a separate non-superuser role and owns only p3_dev.
psql \
  --username "$POSTGRES_USER" \
  --dbname "$POSTGRES_DB" \
  --set=ON_ERROR_STOP=1 \
  --set=app_username="$P3_APP_USER" \
  --set=app_password="$P3_APP_PASSWORD" <<'SQL'
SELECT format(
    'CREATE ROLE %I LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD %L',
    :'app_username',
    :'app_password'
) \gexec

SELECT format('CREATE DATABASE p3_dev OWNER %I', :'app_username') \gexec
SQL
