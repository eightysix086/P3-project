#!/bin/sh
# Stop if a command fails or tries to read an undefined shell variable.
set -eu

# Run the SQL below with the setup account. Pass the application account name and password as SQL inputs and stop on the first SQL error.
psql \
  --username "$POSTGRES_USER" \
  --dbname "$POSTGRES_DB" \
  --set=ON_ERROR_STOP=1 \
  --set=app_username="$P3_APP_USER" \
  --set=app_password="$P3_APP_PASSWORD" <<'SQL'
-- Build the command that creates the login used by the application. The flags below limit what that login can do.
SELECT format(
    -- Allow the app account to sign in and leave administrative capabilities disabled.
    'CREATE ROLE %I LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD %L',
    -- Fill in the app account name passed to the setup script.
    :'app_username',
    -- Fill in the password passed to the setup script.
    :'app_password'
) \gexec

-- Create the development database and make the app account its owner.
SELECT format('CREATE DATABASE p3_dev OWNER %I', :'app_username') \gexec
SQL
