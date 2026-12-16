"""READ-ONLY census required before authorising migration 0030 (P2R-F9).

The remediation deferred ImportRow state-transition enforcement because a new
guard must be reconciled against EXISTING rows first. This tool produces that
evidence. It performs no writes of any kind.

Usage:
    PYRB_DATABASE__URL=... python scripts/import_row_state_census.py
"""

from __future__ import annotations

import os
import sys

from sqlalchemy import create_engine, text

_QUERIES: tuple[tuple[str, str], ...] = (
    (
        "import_job status distribution",
        "SELECT status, count(*) AS n FROM mdm.import_job GROUP BY status ORDER BY status",
    ),
    (
        "import_row status distribution",
        "SELECT status, count(*) AS n FROM mdm.import_row GROUP BY status ORDER BY status",
    ),
    (
        "row status vs payload presence",
        ("SELECT status, (payload IS NULL) AS payload_cleared, count(*) AS n "
        "FROM mdm.import_row GROUP BY status, payload_cleared "
        "ORDER BY status, payload_cleared"),
    ),
    (
        "job status vs row status (inconsistency candidates)",
        ("SELECT j.status AS job_status, r.status AS row_status, count(*) AS n "
        "FROM mdm.import_row r JOIN mdm.import_job j ON j.id = r.job_id "
        "GROUP BY j.status, r.status ORDER BY j.status, r.status"),
    ),
    (
        "created rows missing entity_id (must be zero)",
        "SELECT count(*) AS n FROM mdm.import_row WHERE status = 'created' AND entity_id IS NULL",
    ),
    (
        "blocked/failed rows missing error_code (must be zero)",
        ("SELECT count(*) AS n FROM mdm.import_row "
        "WHERE status IN ('blocked','failed') AND error_code IS NULL"),
    ),
    (
        "retryable rows with no payload (purged or expired)",
        ("SELECT count(*) AS n FROM mdm.import_row "
        "WHERE status IN ('pending','failed') AND payload IS NULL"),
    ),
    (
        "oldest retained payload age in days",
        ("SELECT coalesce(max(extract(epoch FROM (now() - updated_at)) / 86400), 0) "
        "AS max_age_days FROM mdm.import_row WHERE payload IS NOT NULL"),
    ),
)


def main() -> int:
    url = os.environ.get("PYRB_DATABASE__URL")
    if not url:
        sys.stderr.write("ABORT: PYRB_DATABASE__URL is not set.\n")
        return 1
    engine = create_engine(url)
    try:
        with engine.connect() as conn:
            for title, sql in _QUERIES:
                sys.stdout.write(f"\n== {title} ==\n")
                rows = conn.execute(text(sql)).all()
                if not rows:
                    sys.stdout.write("(no rows)\n")
                for row in rows:
                    sys.stdout.write(f"  {tuple(row)}\n")
            conn.rollback()
    finally:
        engine.dispose()
    sys.stdout.write(
        "\nREAD-ONLY census complete. No writes performed.\n"
        "Attach this output when authorising migration 0030 (P2R-F9).\n"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
