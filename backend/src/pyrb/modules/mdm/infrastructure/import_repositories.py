"""P2.5 repositories. Org-scoped, NEVER committing.

Import execution holds a session-level advisory lock on a DEDICATED PHYSICAL
connection (see application/import_locks.py), not on the work Session. A
transaction-scoped lock would be released by the delegated per-row commits.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session as SASession

from pyrb.modules.mdm.infrastructure.import_models import ImportJob, ImportRow

PENDING_STATUSES = ("pending", "failed")


class ImportJobRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get_in_org(self, job_id: uuid.UUID, org_id: uuid.UUID) -> ImportJob | None:
        stmt = select(ImportJob).where(ImportJob.id == job_id, ImportJob.organization_id == org_id)
        return self._session.execute(stmt).scalar_one_or_none()

    def get_for_update(self, job_id: uuid.UUID, org_id: uuid.UUID) -> ImportJob | None:
        stmt = (
            select(ImportJob)
            .where(ImportJob.id == job_id, ImportJob.organization_id == org_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def list_in_org(
        self,
        org_id: uuid.UUID,
        *,
        entity_type: str | None,
        status: str | None,
        limit: int,
        offset: int,
    ) -> list[ImportJob]:
        stmt = select(ImportJob).where(ImportJob.organization_id == org_id)
        if entity_type is not None:
            stmt = stmt.where(ImportJob.entity_type == entity_type)
        if status is not None:
            stmt = stmt.where(ImportJob.status == status)
        stmt = stmt.order_by(ImportJob.created_at.desc(), ImportJob.id.desc())
        return list(self._session.execute(stmt.limit(limit).offset(offset)).scalars().all())

    def add(self, job: ImportJob) -> None:
        self._session.add(job)


class ImportRowRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get_in_job(
        self, row_id: uuid.UUID, job_id: uuid.UUID, org_id: uuid.UUID
    ) -> ImportRow | None:
        stmt = select(ImportRow).where(
            ImportRow.id == row_id,
            ImportRow.job_id == job_id,
            ImportRow.organization_id == org_id,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def list_for_job(
        self,
        job_id: uuid.UUID,
        org_id: uuid.UUID,
        *,
        status: str | None,
        limit: int,
        offset: int,
    ) -> list[ImportRow]:
        stmt = select(ImportRow).where(
            ImportRow.job_id == job_id, ImportRow.organization_id == org_id
        )
        if status is not None:
            stmt = stmt.where(ImportRow.status == status)
        stmt = stmt.order_by(ImportRow.row_number)
        return list(self._session.execute(stmt.limit(limit).offset(offset)).scalars().all())

    def executable_rows(self, job_id: uuid.UUID) -> list[ImportRow]:
        stmt = (
            select(ImportRow)
            .where(
                ImportRow.job_id == job_id,
                ImportRow.status.in_(PENDING_STATUSES),
                ImportRow.payload.is_not(None),
            )
            .order_by(ImportRow.row_number)
        )
        return list(self._session.execute(stmt).scalars().all())

    def counts_by_status(self, job_id: uuid.UUID) -> dict[str, int]:
        stmt = (
            select(ImportRow.status, func.count())
            .where(ImportRow.job_id == job_id)
            .group_by(ImportRow.status)
        )
        return {status: int(count) for status, count in self._session.execute(stmt).all()}

    def warning_count(self, job_id: uuid.UUID) -> int:
        stmt = (
            select(func.count())
            .select_from(ImportRow)
            .where(ImportRow.job_id == job_id, ImportRow.warning_detail.is_not(None))
        )
        return int(self._session.execute(stmt).scalar_one())

    def add(self, row: ImportRow) -> None:
        self._session.add(row)


# --- P2RES: payload retention -------------------------------------------------
# Rows in these states can NEVER need their raw input again.
TERMINAL_ROW_STATUSES = ("created", "already_exists", "blocked")

# D1: terminal jobs whose retryable row payloads may be purged explicitly.
# 'uploaded' and 'preview_ready' are NOT purged here; they are expired only by
# the D10 abandonment transition below after the owner-approved 90-day window.
PURGEABLE_JOB_STATUSES = (
    "validation_failed",
    "completed",
    "completed_with_errors",
    "failed",
)

# D10: only abandoned pre-approval jobs may transition to 'expired'.
# approved/processing are committed to execute and are never eligibility targets.
ABANDONABLE_JOB_STATUSES = ("uploaded", "preview_ready")

PAYLOAD_EXPIRED_CODE = "mdm.import_payload_expired"
_EXPIRED_DETAIL = (
    "Raw input expired under the retention policy. Re-upload the file to retry this row."
)


@dataclass(frozen=True)
class PurgeOutcome:
    """Observable result. No payload content is ever included."""

    jobs_examined: int
    jobs_skipped: int
    jobs_affected: int
    rows_purged: int


@dataclass(frozen=True)
class ExpiredJobRecord:
    """One job moved to the terminal expired state; never payload content."""

    job_id: uuid.UUID
    previous_status: str
    entity_type: str
    row_count: int
    rows_cleared: int


@dataclass(frozen=True)
class ExpireOutcome:
    jobs_examined: int
    jobs_skipped: int
    jobs_expired: int
    rows_cleared: int
    expired_jobs: tuple[ExpiredJobRecord, ...]


@dataclass(frozen=True)
class RetentionOutcome:
    """Combined D1 payload purge + D10 abandonment expiration counters."""

    jobs_examined: int
    jobs_skipped: int
    jobs_affected: int
    rows_purged: int
    abandoned_jobs_examined: int
    abandoned_jobs_skipped: int
    abandoned_jobs_expired: int
    abandoned_rows_cleared: int


def clear_terminal_payloads(session: SASession, job_id: uuid.UUID) -> int:
    """Clear raw input for rows that can never be retried. Never commits.

    flush() is required: autoflush=False hides in-session status changes from a
    SELECT. populate_existing=True is required: expire_on_commit=False otherwise
    returns a stale identity-map instance whose assignment becomes a no-op.
    Terminal row STATUS is never changed (0030/0031 forbid it).
    """
    session.flush()
    stmt = (
        select(ImportRow)
        .where(
            ImportRow.job_id == job_id,
            ImportRow.status.in_(TERMINAL_ROW_STATUSES),
            ImportRow.payload.is_not(None),
        )
        .execution_options(populate_existing=True)
    )
    rows = list(session.execute(stmt).scalars().all())
    for row in rows:
        row.payload = None
    return len(rows)


def expired_row_count(session: SASession, job_id: uuid.UUID) -> int:
    """Rows whose payload was irreversibly removed by retention."""
    stmt = (
        select(func.count())
        .select_from(ImportRow)
        .where(ImportRow.job_id == job_id, ImportRow.error_code == PAYLOAD_EXPIRED_CODE)
    )
    return int(session.execute(stmt).scalar_one())


def purge_expired_payloads(
    session: SASession, org_id: uuid.UUID, older_than_days: int, limit: int
) -> PurgeOutcome:
    """Clear expired raw input. Organization-scoped, bounded, idempotent.

    P2RES §5 CANONICAL LOCK ORDER (same as preview/approve/execute):
        org.organization FOR SHARE  (require_active_organization)
        -> mdm.import_job FOR UPDATE
        -> mdm.import_row
    The candidate SELECT is only a filter. Eligibility is RE-CHECKED under the
    parent row lock, so a job that became approved/processing while we waited is
    skipped rather than purged. Never commits.

    No default window exists in code: the period is an owner decision.
    """
    session.flush()
    cutoff = datetime.now(UTC) - timedelta(days=older_than_days)
    candidate = (
        select(ImportRow.job_id)
        .join(ImportJob, ImportJob.id == ImportRow.job_id)
        .where(
            ImportRow.organization_id == org_id,
            ImportJob.status.in_(PURGEABLE_JOB_STATUSES),
            ImportRow.payload.is_not(None),
            ImportRow.updated_at < cutoff,
        )
        .group_by(ImportRow.job_id)
        .order_by(ImportRow.job_id)
        .limit(limit)
    )
    job_ids = list(session.execute(candidate).scalars().all())
    jobs = ImportJobRepository(session)
    examined = skipped = affected = purged = 0
    for job_id in job_ids:
        examined += 1
        job = jobs.get_for_update(job_id, org_id)
        if job is None or job.status not in PURGEABLE_JOB_STATUSES:
            skipped += 1
            continue
        stmt = (
            select(ImportRow)
            .where(
                ImportRow.job_id == job_id,
                ImportRow.organization_id == org_id,
                ImportRow.payload.is_not(None),
                ImportRow.updated_at < cutoff,
            )
            .order_by(ImportRow.row_number)
            .execution_options(populate_existing=True)
        )
        rows = list(session.execute(stmt).scalars().all())
        if not rows:
            skipped += 1
            continue
        for row in rows:
            row.payload = None
            if row.status == "pending":
                row.status = "failed"
                row.error_code = PAYLOAD_EXPIRED_CODE
                row.error_detail = _EXPIRED_DETAIL
            elif row.status == "failed":
                row.error_code = PAYLOAD_EXPIRED_CODE
                row.error_detail = _EXPIRED_DETAIL
        affected += 1
        purged += len(rows)
    return PurgeOutcome(examined, skipped, affected, purged)


def expire_abandoned_jobs(
    session: SASession,
    org_id: uuid.UUID,
    older_than_days: int,
    limit: int,
) -> ExpireOutcome:
    """Expire abandoned uploaded/preview_ready jobs under the D10 policy.

    Organization-scoped, bounded, idempotent, never commits. Uses the canonical
    lock order: caller holds org.organization FOR SHARE, then this function locks
    mdm.import_job FOR UPDATE and re-checks eligibility under that lock before
    touching rows. An approval or preview that won the lock first changes status
    and updated_at, so the job is skipped instead of expired.

    Only payload bytes are removed; the job, its rows, and audit history remain.
    Pending rows transition to failed with mdm.import_payload_expired (legal in
    migration 0030), while other row statuses are preserved.
    """
    session.flush()
    cutoff = datetime.now(UTC) - timedelta(days=older_than_days)
    candidate = (
        select(ImportJob.id)
        .where(
            ImportJob.organization_id == org_id,
            ImportJob.status.in_(ABANDONABLE_JOB_STATUSES),
            ImportJob.updated_at < cutoff,
        )
        .order_by(ImportJob.id)
        .limit(limit)
    )
    job_ids = list(session.execute(candidate).scalars().all())
    jobs = ImportJobRepository(session)
    examined = skipped = expired = cleared_total = 0
    records: list[ExpiredJobRecord] = []
    for job_id in job_ids:
        examined += 1
        job = jobs.get_for_update(job_id, org_id)
        if job is None or job.status not in ABANDONABLE_JOB_STATUSES or job.updated_at >= cutoff:
            skipped += 1
            continue
        stmt = (
            select(ImportRow)
            .where(
                ImportRow.job_id == job_id,
                ImportRow.organization_id == org_id,
            )
            .order_by(ImportRow.row_number)
            .execution_options(populate_existing=True)
        )
        rows = list(session.execute(stmt).scalars().all())
        previous_status = job.status
        cleared_here = 0
        for row in rows:
            had_payload = row.payload is not None
            if had_payload:
                row.payload = None
                cleared_here += 1
            if row.status == "pending":
                row.status = "failed"
                row.error_code = PAYLOAD_EXPIRED_CODE
                row.error_detail = _EXPIRED_DETAIL
            elif row.status == "failed" and had_payload:
                row.error_code = PAYLOAD_EXPIRED_CODE
                row.error_detail = _EXPIRED_DETAIL
        job.status = "expired"
        expired += 1
        cleared_total += cleared_here
        records.append(
            ExpiredJobRecord(
                job_id=job.id,
                previous_status=previous_status,
                entity_type=job.entity_type,
                row_count=job.row_count,
                rows_cleared=cleared_here,
            )
        )
    return ExpireOutcome(
        jobs_examined=examined,
        jobs_skipped=skipped,
        jobs_expired=expired,
        rows_cleared=cleared_total,
        expired_jobs=tuple(records),
    )
