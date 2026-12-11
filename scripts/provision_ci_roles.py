"""Provision least-privilege CI roles. Run as the OWNER/superuser after migrating.

Batch J2. The application under test must not be a superuser and must not own
audit.event, otherwise the append-only guarantee is untested for the real runtime
path. This script is idempotent and operates on current_database().
"""

from __future__ import annotations

import os
import sys

from sqlalchemy import create_engine, text

STATEMENTS: tuple[str, ...] = (
    """
    DO $$
    BEGIN
        IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'pyrb_app') THEN
            CREATE ROLE pyrb_app LOGIN PASSWORD 'pyrb_app'
                NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT;
        END IF;
        IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'pyrb_report') THEN
            CREATE ROLE pyrb_report LOGIN PASSWORD 'pyrb_report'
                NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT;
        END IF;
    END
    $$;
    """,
    """
    DO $$
    BEGIN
        EXECUTE format(
            'GRANT CONNECT ON DATABASE %I TO pyrb_app, pyrb_report',
            current_database()
        );
    END
    $$;
    """,
    "GRANT USAGE ON SCHEMA public, iam, org, fiscal, config, audit, mdm TO pyrb_app, pyrb_report",
    "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA iam, org, fiscal, config, mdm TO pyrb_app",
    "GRANT SELECT, INSERT ON audit.event TO pyrb_app",
    "REVOKE UPDATE, DELETE, TRUNCATE ON audit.event FROM pyrb_app",
    "GRANT SELECT ON public.alembic_version TO pyrb_app, pyrb_report",
    "GRANT SELECT ON ALL TABLES IN SCHEMA iam, org, fiscal, config, audit, mdm TO pyrb_report",
    "REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON ALL TABLES IN SCHEMA iam, org, fiscal, config, audit, mdm FROM pyrb_report",
    "REVOKE CREATE ON SCHEMA iam, org, fiscal, config, audit, mdm FROM pyrb_app, pyrb_report",
)


def main() -> int:
    url = os.environ.get("PYRB_DATABASE__URL")
    if not url:
        sys.stderr.write("PYRB_DATABASE__URL must be the OWNER connection.\n")
        return 1
    engine = create_engine(url, isolation_level="AUTOCOMMIT")
    try:
        with engine.connect() as conn:
            for stmt in STATEMENTS:
                conn.execute(text(stmt))
            rows = conn.execute(
                text(
                    "SELECT rolname, rolsuper FROM pg_roles "
                    "WHERE rolname IN ('pyrb_app', 'pyrb_report') ORDER BY rolname"
                )
            ).all()
    finally:
        engine.dispose()
    sys.stdout.write(f"provisioned roles: {rows}\n")
    if any(superuser for _, superuser in rows):
        sys.stderr.write("ABORT: a CI runtime role is superuser.\n")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
