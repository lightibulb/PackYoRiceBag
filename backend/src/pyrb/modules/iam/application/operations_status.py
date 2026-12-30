"""Operational assurance status: retention, backup, restore, ingress, and health.

The status is derived from append-only audit heartbeat events written by the
scheduled backup/retention jobs and operator verification commands. It never
fabricates a successful run: no event means the check is in the ``never`` state.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session as SASession

from pyrb.modules.mdm import ABANDONMENT_WINDOW_DAYS
from pyrb.modules.org import list_branches
from pyrb.platform.audit import catalogue
from pyrb.platform.audit.models import AuditEvent

D1_RETENTION_DAYS = 30
RETENTION_FRESH_HOURS = 26
BACKUP_FRESH_HOURS = 26
RESTORE_DRILL_FRESH_HOURS = 24 * 90
INGRESS_FRESH_HOURS = 24 * 30


@dataclass(frozen=True)
class OperationsCheckView:
    key: str
    label: str
    state: str
    fresh_for_hours: int
    policy: dict[str, Any]
    last_action: str | None
    last_outcome: str | None
    last_occurred_at: datetime | None
    age_hours: float | None
    last_actor: str | None
    detail: str | None
    metadata: dict[str, Any] | None


@dataclass(frozen=True)
class BranchPostureView:
    active_branch_count: int
    mode: str
    warning: bool
    note: str


@dataclass(frozen=True)
class OperationsStatusView:
    generated_at: datetime
    environment: str
    app_version: str
    database: str
    pg_stat_statements: bool
    shared_preload_libraries: str
    retention: OperationsCheckView
    backup: OperationsCheckView
    restore_drill: OperationsCheckView
    ingress: OperationsCheckView
    branch_authorization: BranchPostureView


def classify_operations_state(
    last_event: AuditEvent | None,
    *,
    now: datetime,
    fresh_for_hours: int,
) -> tuple[str, float | None]:
    """Classify the latest heartbeat event without inventing missing evidence."""
    if last_event is None:
        return "never", None
    age_hours = max(0.0, (now - last_event.occurred_at).total_seconds() / 3600.0)
    if last_event.outcome != catalogue.OUTCOME_SUCCESS:
        return "failed", age_hours
    if age_hours > fresh_for_hours:
        return "stale", age_hours
    return "fresh", age_hours


def _latest_event(
    session: SASession,
    *,
    org_id: uuid.UUID,
    actions: tuple[str, ...],
) -> AuditEvent | None:
    stmt = (
        select(AuditEvent)
        .where(AuditEvent.org_id == org_id, AuditEvent.action.in_(actions))
        .order_by(AuditEvent.occurred_at.desc(), AuditEvent.id.desc())
        .limit(1)
    )
    return session.execute(stmt).scalar_one_or_none()


def _check(
    session: SASession,
    *,
    org_id: uuid.UUID,
    key: str,
    label: str,
    actions: tuple[str, ...],
    now: datetime,
    fresh_for_hours: int,
    policy: dict[str, Any],
) -> OperationsCheckView:
    event = _latest_event(session, org_id=org_id, actions=actions)
    state, age_hours = classify_operations_state(event, now=now, fresh_for_hours=fresh_for_hours)
    metadata = dict(event.metadata_) if event and isinstance(event.metadata_, dict) else None
    detail = None
    if metadata is not None and isinstance(metadata.get("detail"), str):
        detail = str(metadata["detail"])
    return OperationsCheckView(
        key=key,
        label=label,
        state=state,
        fresh_for_hours=fresh_for_hours,
        policy=policy,
        last_action=event.action if event else None,
        last_outcome=event.outcome if event else None,
        last_occurred_at=event.occurred_at if event else None,
        age_hours=round(age_hours, 2) if age_hours is not None else None,
        last_actor=(event.actor_display or event.actor_type) if event else None,
        detail=detail,
        metadata=metadata,
    )


def get_operations_status(
    session: SASession,
    *,
    org_id: uuid.UUID,
    environment: str,
    app_version: str,
    now: datetime | None = None,
) -> OperationsStatusView:
    """Return org-scoped operational assurance status from audit evidence."""
    current = datetime.now(UTC) if now is None else now
    active_branches = [
        branch for branch in list_branches(session, org_id) if branch.status == "active"
    ]
    active_count = len(active_branches)
    if active_count > 1:
        branch_note = (
            "Branch-scoped grants are deferred under the owner-approved single-branch "
            "posture; multiple active branches require trusted org-wide operators or "
            "ADR-029 branch-grant adoption before expansion."
        )
    elif active_count == 1:
        branch_note = (
            "Single-branch posture: procurement/inventory permissions remain "
            "organization-scoped while ADR-029 branch-scoped grant adoption is deferred."
        )
    else:
        branch_note = "No active branch is configured; create a branch before operational use."

    pg_stat_statements = bool(
        session.execute(
            text("SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'pg_stat_statements')")
        ).scalar_one()
    )
    preload = session.execute(
        text("SELECT current_setting('shared_preload_libraries', true)")
    ).scalar_one_or_none()
    shared_preload = str(preload) if preload is not None else ""

    retention = _check(
        session,
        org_id=org_id,
        key="retention",
        label="D1/D10 payload retention",
        actions=(
            catalogue.OPS_RETENTION_COMPLETED,
            catalogue.OPS_RETENTION_FAILED,
            catalogue.MDM_IMPORT_PAYLOADS_PURGED,
            catalogue.MDM_IMPORT_EXPIRED,
        ),
        now=current,
        fresh_for_hours=RETENTION_FRESH_HOURS,
        policy={
            "d1_retention_days": D1_RETENTION_DAYS,
            "d10_abandonment_window_days": ABANDONMENT_WINDOW_DAYS,
            "expected_schedule": "daily off-peak (default 03:15 local)",
            "runbook": "docs/guides/deployment.md#scheduled-d10d1-retention",
        },
    )
    backup = _check(
        session,
        org_id=org_id,
        key="backup",
        label="Encrypted database backup",
        actions=(catalogue.OPS_BACKUP_COMPLETED, catalogue.OPS_BACKUP_FAILED),
        now=current,
        fresh_for_hours=BACKUP_FRESH_HOURS,
        policy={
            "rpo_hours": 24,
            "rto_hours": 4,
            "expected_schedule": "nightly off-peak (default 02:15 local)",
            "runbook": "docs/guides/backup-recovery.md",
        },
    )
    restore_drill = _check(
        session,
        org_id=org_id,
        key="restore_drill",
        label="Restore drill rehearsal",
        actions=(
            catalogue.OPS_RESTORE_DRILL_COMPLETED,
            catalogue.OPS_RESTORE_DRILL_FAILED,
        ),
        now=current,
        fresh_for_hours=RESTORE_DRILL_FRESH_HOURS,
        policy={
            "required_interval_days": 90,
            "runbook": (
                "docs/guides/backup-recovery.md#restore-to-scratch-mandatory-quarterly-drill"
            ),
        },
    )
    ingress = _check(
        session,
        org_id=org_id,
        key="ingress",
        label="D11 live HTTPS ingress verification",
        actions=(catalogue.OPS_INGRESS_VERIFIED, catalogue.OPS_INGRESS_FAILED),
        now=current,
        fresh_for_hours=INGRESS_FRESH_HOURS,
        policy={
            "probe": "python scripts/verify_ingress_limit.py --base-url https://<domain>",
            "requires": "INGRESS_VERIFIED exit 0 against the deployed public endpoint",
            "runbook": "docs/guides/deployment.md#d11-live-ingress-verification-operator-must-run",
        },
    )
    return OperationsStatusView(
        generated_at=current,
        environment=environment,
        app_version=app_version,
        database="ok",
        pg_stat_statements=pg_stat_statements,
        shared_preload_libraries=shared_preload,
        retention=retention,
        backup=backup,
        restore_drill=restore_drill,
        ingress=ingress,
        branch_authorization=BranchPostureView(
            active_branch_count=active_count,
            mode="organization_scoped_deferral",
            warning=active_count > 1,
            note=branch_note,
        ),
    )
