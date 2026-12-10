"""Assert the RUNNING app connection is least-privilege. Batch J2 evidence.

Uses PYRB_DATABASE__URL exactly as the application does, so this proves the real
runtime path rather than a synthetic probe role.
"""

from __future__ import annotations

import os
import sys

from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError


def _sqlstate(exc: DBAPIError) -> str | None:
    return getattr(exc.orig, "sqlstate", None)


def main() -> int:
    url = os.environ.get("PYRB_DATABASE__URL")
    if not url:
        sys.stderr.write("PYRB_DATABASE__URL required.\n")
        return 1
    engine = create_engine(url, isolation_level="AUTOCOMMIT")
    failures: list[str] = []
    try:
        with engine.connect() as conn:
            who = conn.execute(text("SELECT current_user")).scalar_one()
            is_super = conn.execute(
                text("SELECT rolsuper FROM pg_roles WHERE rolname = current_user")
            ).scalar_one()
            owns_audit = conn.execute(
                text(
                    "SELECT pg_get_userbyid(relowner) = current_user "
                    "FROM pg_class WHERE oid = 'audit.event'::regclass"
                )
            ).scalar_one()
            sys.stdout.write(
                f"runtime role={who} superuser={is_super} owns_audit={owns_audit}\n"
            )
            if is_super:
                failures.append("runtime role is SUPERUSER")
            if owns_audit:
                failures.append("runtime role OWNS audit.event (can bypass triggers)")

            for label, stmt in (
                ("UPDATE", "UPDATE audit.event SET action = 'x' WHERE false"),
                ("DELETE", "DELETE FROM audit.event WHERE false"),
                ("TRUNCATE", "TRUNCATE audit.event"),
            ):
                try:
                    conn.execute(text(stmt))
                except DBAPIError as exc:
                    state = _sqlstate(exc)
                    if state != "42501":
                        failures.append(f"{label} denied with {state}, expected 42501")
                else:
                    failures.append(f"{label} on audit.event was ALLOWED")
    finally:
        engine.dispose()
    if failures:
        sys.stderr.write("LEAST-PRIVILEGE PROOF FAILED:\n" + "\n".join(failures) + "\n")
        return 1
    sys.stdout.write("least-privilege proof PASSED\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
