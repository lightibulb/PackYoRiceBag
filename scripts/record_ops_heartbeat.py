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
from typing import Final

from pyrb.config import DatabaseSettings
from pyrb.platform.audit import catalogue
from pyrb.platform.audit.context import AuditResource
from pyrb.platform.audit.service import AuditRecorder, service_action_spec
from pyrb.platform.db import create_database_engine, create_session_factory
from sqlalchemy import text
from sqlalchemy.orm import Session as SASession

KINDS: Final = ("retention", "backup", "restore_drill", "ingress")
OUTCOMES: Final = ("success", "failed")
MAX_DETAIL_LENGTH: Final = 500
_ACTIONS: Final[dict[tuple[str, str], str]] = {
    ("retention", "success"): catalogue.OPS_RETENTION_COMPLETED,
    ("retention", "failed"): catalogue.OPS_RETENTION_FAILED,
    ("backup", "success"): catalogue.OPS_BACKUP_COMPLETED,
    ("backup", "failed"): catalogue.OPS_BACKUP_FAILED,
    ("restore_drill", "success"): catalogue.OPS_RESTORE_DRILL_COMPLETED,
    ("restore_drill", "failed"): catalogue.OPS_RESTORE_DRILL_FAILED,
    ("ingress", "success"): catalogue.OPS_INGRESS_VERIFIED,
    ("ingress", "failed"): catalogue.OPS_INGRESS_FAILED,
}


def action_for(kind: str, outcome: str) -> str:
    try:
        return _ACTIONS[(kind, outcome)]
    except KeyError as exc:
        raise ValueError("unsupported heartbeat kind/outcome") from exc


def record_heartbeat(
    session: SASession,
    *,
    org_id: uuid.UUID,
    kind: str,
    outcome: str,
    detail: str | None,
) -> uuid.UUID:
    """Append and commit one service heartbeat; return its event id."""
    action = action_for(kind, outcome)
    exists = session.execute(
        text("SELECT 1 FROM org.organization WHERE id = :org_id"),
        {"org_id": org_id},
    ).scalar_one_or_none()
    if exists is None:
        raise ValueError("organization not found")
    cleaned = detail.strip() if detail else None
    if cleaned and len(cleaned) > MAX_DETAIL_LENGTH:
        cleaned = cleaned[:MAX_DETAIL_LENGTH]
    metadata: dict[str, str] = {"kind": kind}
    if cleaned:
        metadata["detail"] = cleaned
    event = AuditRecorder(session).record(
        service_action_spec(
            action=action,
            category=catalogue.CATEGORY_SYSTEM_CONFIG,
            service_name="ops-heartbeat",
            org_id=org_id,
            outcome=catalogue.OUTCOME_SUCCESS
            if outcome == "success"
            else catalogue.OUTCOME_FAILED,
            resource=AuditResource(type=f"ops_{kind}", id=str(org_id)),
            metadata=metadata,
        )
    )
    session.commit()
    return event.id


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
