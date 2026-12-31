"""Record an operational assurance heartbeat in the append-only audit trail.

Scheduled jobs and operators use this service-actor command to record evidence
for retention, backup, restore drill, and D11 ingress verification. It appends
one audit.event row in the target organization using the least-privilege app
database URL (PYRB_DATABASE__URL); it never invents success and never prints
credentials. Run inside the app container after the external job completes.
"""

from __future__ import annotations

import argparse
import os
import sys
import uuid
from collections.abc import Sequence

from pyrb.config import DatabaseSettings
from pyrb.modules.iam.application.operations_heartbeat import (
    KINDS,
    MAX_DETAIL_LENGTH,
    OUTCOMES,
    action_for,
    record_heartbeat,
)
from pyrb.platform.db import create_database_engine, create_session_factory

__all__ = [
    "KINDS",
    "MAX_DETAIL_LENGTH",
    "OUTCOMES",
    "action_for",
    "main",
    "record_heartbeat",
]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--org-id", required=True)
    parser.add_argument("--kind", choices=KINDS, required=True)
    parser.add_argument("--outcome", choices=OUTCOMES, default="success")
    parser.add_argument("--detail", default=None)
    args = parser.parse_args(argv)
    try:
        org_id = uuid.UUID(args.org_id)
    except ValueError:
        sys.stderr.write("ABORT: --org-id must be a UUID.\n")
        return 1
    url = os.environ.get("PYRB_DATABASE__URL", "")
    if not url.startswith("postgresql+psycopg://"):
        sys.stderr.write("ABORT: PYRB_DATABASE__URL must be a PostgreSQL URL.\n")
        return 1
    engine = create_database_engine(DatabaseSettings(url=url))
    session = create_session_factory(engine)()
    try:
        try:
            event_id = record_heartbeat(
                session,
                org_id=org_id,
                kind=args.kind,
                outcome=args.outcome,
                detail=args.detail,
            )
        except ValueError as exc:
            sys.stderr.write(f"heartbeat_failed reason={exc}\n")
            return 1
    finally:
        session.close()
        engine.dispose()
    sys.stdout.write(
        f"heartbeat_recorded kind={args.kind} outcome={args.outcome} "
        f"org_id={org_id} event_id={event_id}\n"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
