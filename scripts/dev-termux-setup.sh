#!/usr/bin/env bash
set -euo pipefail

echo "Installing PostgreSQL via pkg, Termux."
pkg update -y
pkg install -y postgresql

PGDATA="${PREFIX:-/data/data/com.termux/files/usr}/var/lib/postgresql"
if [ ! -d "$PGDATA" ]; then
  initdb "$PGDATA"
fi

pg_ctl -D "$PGDATA" start || true
sleep 1

postgres --version
MAJOR=$(postgres --version | sed -E 's/.* ([0-9]+)\..*/\1/')
if [ "$MAJOR" != "17" ]; then
  echo "WARNING: PostgreSQL major version is $MAJOR, but P0.3 DB-001 mandates 17."
  echo "DB tests asserting major 17 will fail until resolved via a superseding ADR."
fi

createdb pyrb || true
createdb pyrb_test || true

psql -d postgres <<'SQL'
DO $do$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'pyrb') THEN
    CREATE ROLE pyrb LOGIN PASSWORD 'pyrb';
  END IF;
END
$do$;
GRANT ALL PRIVILEGES ON DATABASE pyrb TO pyrb;
GRANT ALL PRIVILEGES ON DATABASE pyrb_test TO pyrb;
SQL

echo "PostgreSQL ready. Set PYRB_DATABASE__URL and PYRB_TEST_DATABASE__URL in backend/.env."
