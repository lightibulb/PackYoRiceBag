"""Append-only operational assurance heartbeat recording.

Shared by the operator CLI and the authenticated retention-workflow HTTP route.
A heartbeat is evidence of a real run; callers must never fabricate success.
"""

from __future__ import annotations

import uuid
from typing import Final

from sqlalchemy import text
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam.domain.errors import (
    HeartbeatOrganizationNotFoundError,
    HeartbeatValidationError,
)
from pyrb.platform.audit import catalogue
from pyrb.platform.audit.context import AuditResource
from pyrb.platform.audit.service import AuditRecorder, service_action_spec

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
        raise HeartbeatValidationError("unsupported heartbeat kind/outcome") from exc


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
        raise HeartbeatOrganizationNotFoundError("organization not found")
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
            outcome=catalogue.OUTCOME_SUCCESS if outcome == "success" else catalogue.OUTCOME_FAILED,
            resource=AuditResource(type=f"ops_{kind}", id=str(org_id)),
            metadata=metadata,
        )
    )
    session.commit()
    return event.id
