"""P2.5 repositories. Org-scoped, NEVER committing.

Execution uses a SESSION-scoped advisory lock, not a transaction-scoped one:
the delegated master-data handlers commit per row, which would release any
transaction-scoped lock (declared deviation P25-03, ADR-009).
"""

from __future__ import annotations

import uuid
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


# --- P2R-F5 / P2R-25 / P2R-27: payload retention ------------------------------
# Rows in these states can NEVER need their raw input again:
#   created        -> the record exists; entity_id is retained
#   already_exists -> execution skips it; entity_id is retained
#   blocked        -> the job is validation_failed, which has NO outgoing
#                     transition in fn_import_job_guard, so it can never execute
# Validation metadata (error_code / error_field / error_detail / natural_key) is
# always retained. ImportRowView never exposes payload, so nothing visible is lost.
TERMINAL_ROW_STATUSES = ("created", "already_exists", "blocked")

# 'approved' and 'processing' are DELIBERATELY EXCLUDED: they are committed to
# execute, and purging them would destroy legitimate pending work. An existing
# regression (test_purge_is_org_scoped_and_spares_active_jobs) encodes that.
PURGEABLE_JOB_STATUSES = (
    "uploaded",
    "preview_ready",
    "validation_failed",
    "completed",
    "completed_with_errors",
    "failed",
)

PAYLOAD_EXPIRED_CODE = "mdm.import_payload_expired"
_EXPIRED_DETAIL = (
    "Raw input expired under the retention policy. Re-upload the file to retry this row."
)


def clear_terminal_payloads(session: SASession, job_id: uuid.UUID) -> int:
    """Clear raw input for rows that can never be retried. Never commits.

    P2R-27 (two real defects, both from P0.3 D11):
      * autoflush=False means status changes made earlier in the SAME session are
        invisible to a SELECT until flushed. Without the flush this matched ZERO
        rows and silently cleared nothing.
      * expire_on_commit=False means a plain SELECT returns the identity-map
        instance WITHOUT refreshing it. Assigning the value it already holds is
        a no-op for the unit of work, so no UPDATE is emitted.
        populate_existing=True forces the refresh.
    Terminal row STATUS is never changed: migration 0030 forbids it.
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


def purge_expired_payloads(
    session: SASession, org_id: uuid.UUID, older_than_days: int, limit: int
) -> int:
    """Clear raw input older than an EXPLICIT operator-supplied window.

    Organization-scoped, bounded, idempotent. Never commits. No default window
    exists in code: the retention period is a business decision (P0.1 rule 26).

    P2R-27: populate_existing=True is REQUIRED. Without it a stale identity-map
    instance already holding payload=None makes the assignment a no-op, so the
    function counted rows while writing nothing.

    An expired PENDING row transitions to 'failed' with an expiry code; that is a
    LEGAL transition in migration 0030. executable_rows filters payload IS NOT
    NULL, so retry skips it instead of failing on a malformed payload.
    """
    session.flush()
    cutoff = datetime.now(UTC) - timedelta(days=older_than_days)
    stmt = (
        select(ImportRow)
        .join(ImportJob, ImportJob.id == ImportRow.job_id)
        .where(
            ImportRow.organization_id == org_id,
            ImportJob.status.in_(PURGEABLE_JOB_STATUSES),
            ImportRow.payload.is_not(None),
            ImportRow.updated_at < cutoff,
        )
        .order_by(ImportRow.updated_at, ImportRow.id)
        .limit(limit)
        .execution_options(populate_existing=True)
    )
    rows = list(session.execute(stmt).scalars().all())
    for row in rows:
        row.payload = None
        if row.status == "pending":
            row.status = "failed"
            row.error_code = PAYLOAD_EXPIRED_CODE
            row.error_detail = _EXPIRED_DETAIL
        elif row.status == "failed":
            row.error_code = PAYLOAD_EXPIRED_CODE
            row.error_detail = _EXPIRED_DETAIL
    return len(rows)
