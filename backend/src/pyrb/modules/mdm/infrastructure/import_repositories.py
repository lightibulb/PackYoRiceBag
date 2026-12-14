"""P2.5 repositories. Org-scoped, NEVER committing.

Execution uses a SESSION-scoped advisory lock, not a transaction-scoped one:
the delegated master-data handlers commit per row, which would release any
transaction-scoped lock (declared deviation P25-03, ADR-009).
"""

from __future__ import annotations

import uuid

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session as SASession

from pyrb.modules.mdm.infrastructure.import_models import ImportJob, ImportRow

PENDING_STATUSES = ("pending", "failed")


def try_lock_job(session: SASession, job_id: uuid.UUID) -> bool:
    row = session.execute(
        text("SELECT pg_try_advisory_lock(hashtext(:lock_key)::bigint)"),
        {"lock_key": f"mdm.import_job:{job_id}"},
    ).scalar_one()
    return bool(row)


def unlock_job(session: SASession, job_id: uuid.UUID) -> None:
    session.execute(
        text("SELECT pg_advisory_unlock(hashtext(:lock_key)::bigint)"),
        {"lock_key": f"mdm.import_job:{job_id}"},
    )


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
            .where(ImportRow.job_id == job_id, ImportRow.status.in_(PENDING_STATUSES))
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
