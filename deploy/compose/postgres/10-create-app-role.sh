#!/bin/sh
set -eu

: "${EOS_APP_PASSWORD:?EOS_APP_PASSWORD must be set}"
if [ "${#EOS_APP_PASSWORD}" -lt 32 ]; then
    echo "EOS_APP_PASSWORD must contain at least 32 characters" >&2
    exit 1
fi
case "$EOS_APP_PASSWORD" in
    *[!0-9a-fA-F]*)
        echo "EOS_APP_PASSWORD must be hexadecimal" >&2
        exit 1
        ;;
esac

psql \
    --username "$POSTGRES_USER" \
    --dbname "$POSTGRES_DB" \
    --set ON_ERROR_STOP=1 \
    --set=app_password="$EOS_APP_PASSWORD" <<'SQL'
SELECT format('CREATE ROLE eos_app LOGIN')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'eos_app') \gexec
SELECT format(
    'ALTER ROLE eos_app LOGIN PASSWORD %L NOSUPERUSER NOCREATEDB '
    'NOCREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT',
    :'app_password'
) \gexec
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'eos_audit_owner') THEN
        CREATE ROLE eos_audit_owner NOLOGIN;
    END IF;
END
$$;
ALTER ROLE eos_audit_owner NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE
    NOREPLICATION NOBYPASSRLS NOINHERIT;
GRANT CONNECT ON DATABASE eos TO eos_app;
GRANT USAGE ON SCHEMA public TO eos_app;
SQL
