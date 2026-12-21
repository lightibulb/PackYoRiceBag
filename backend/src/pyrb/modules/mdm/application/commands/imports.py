"""P2.5 import commands. One transaction per metadata change; execution uses
PER-ROW transactions because the delegated master-data handlers commit (P25-02).

P25-16: the row payload is stored as ORDERED ARRAYS {"headers": [...],
"cells": [...]}. PostgreSQL JSONB does NOT preserve object key order, so a
{header: value} object would silently misalign fields on re-read.
P25-17: persisted cells are the RAW trimmed strings, so preview and execution
run the IDENTICAL validate_row path.
P25-28: the broad exception handler uses `current`, never rebinding the
non-optional `job`.
P25-31: preview AND execution both call adapters.require_entity_capability, so
a preview can never approve work the actor is not authorized to perform.

Execution holds a session-level advisory lock on a DEDICATED PHYSICAL
connection (application/import_locks.py) across the per-row commits
(P25-03). Row state makes resume idempotent.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam import (
    AuthorizationContext,
    AuthorizationDeniedError,
    require_active_organization,
)
from pyrb.modules.mdm.application import import_adapters as adapters
from pyrb.modules.mdm.application import import_permissions as perms
from pyrb.modules.mdm.application import import_queries as queries
from pyrb.modules.mdm.application import import_rules as rules
from pyrb.modules.mdm.application.import_errors import (
    ImportBlockedError,
    ImportFileInvalidError,
    ImportJobNotFoundError,
    ImportStateError,
)
from pyrb.modules.mdm.application.import_locks import import_job_lock
from pyrb.modules.mdm.infrastructure.import_models import ImportJob, ImportRow
from pyrb.modules.mdm.infrastructure.import_repositories import (
    ImportJobRepository,
    ImportRowRepository,
    RetentionOutcome,
    clear_terminal_payloads,
    expire_abandoned_jobs,
    expired_row_count,
    purge_expired_payloads,
)
from pyrb.platform.audit.catalogue import (
    CATEGORY_BUSINESS,
    MDM_IMPORT_APPROVED,
    MDM_IMPORT_CREATED,
    MDM_IMPORT_EXECUTED,
    MDM_IMPORT_EXPIRED,
    MDM_IMPORT_FAILED,
    MDM_IMPORT_FINISHED,
    MDM_IMPORT_PAYLOADS_PURGED,
    MDM_IMPORT_PREVIEWED,
    MDM_MASTER_DATA_EXPORTED,
)
from pyrb.platform.audit.context import AuditResource
from pyrb.platform.audit.service import AuditRecorder, user_action_spec
from pyrb.platform.errors import AppError
from pyrb.platform.ids import uuid7

EXECUTABLE_FROM = frozenset({"approved", "processing", "failed", "completed_with_errors"})
TERMINAL_OK = "completed"
TERMINAL_PARTIAL = "completed_with_errors"
TERMINAL_FAILED = "failed"
# Owner-approved D10 policy: abandoned pre-approval jobs expire after 90 days.
ABANDONMENT_WINDOW_DAYS = 90


def _resource(job_id: uuid.UUID) -> AuditResource:
    return AuditResource(type="import_job", id=str(job_id))


def _row_input(payload: dict[str, object] | None) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Read the ordered header/cell arrays. Never rely on JSONB key order."""
    data = payload or {}
    headers = data.get("headers")
    cells = data.get("cells")
    if not isinstance(headers, list) or not isinstance(cells, list):
        raise ImportFileInvalidError("The stored row payload is malformed.")
    return (
        tuple(str(header) for header in headers),
        tuple(str(cell) for cell in cells),
    )


def _locked_job(session: SASession, context: AuthorizationContext, job_id: uuid.UUID) -> ImportJob:
    job = ImportJobRepository(session).get_for_update(job_id, context.org_id)
    if job is None:
        raise ImportJobNotFoundError()
    return job


def handle_create_import(
    session: SASession,
    context: AuthorizationContext,
    *,
    entity_type: str,
    file_name: str,
    content: bytes,
) -> ImportJob:
    if not context.has(perms.IMPORTS_CREATE):
        raise AuthorizationDeniedError()
    require_active_organization(session, context.org_id)
    spec = queries.require_spec(entity_type)
    cleaned_name = rules.normalize_file_name(file_name)
    parsed = rules.parse_csv(content)
    rules.validate_headers(spec, parsed.headers)
    job = ImportJob(
        id=uuid7(),
        organization_id=context.org_id,
        entity_type=spec.entity_type,
        mode="create_only",
        status="uploaded",
        file_name=cleaned_name,
        file_sha256=rules.fingerprint(content),
        byte_size=len(content),
        row_count=len(parsed.rows),
        created_by_id=context.user_id,
    )
    jobs = ImportJobRepository(session)
    rows = ImportRowRepository(session)
    jobs.add(job)
    for number, cells in enumerate(parsed.rows, start=1):
        trimmed = tuple(cell.strip() for cell in cells)
        values, _issues = rules.validate_row(spec, parsed.headers, trimmed)
        rows.add(
            ImportRow(
                id=uuid7(),
                organization_id=context.org_id,
                job_id=job.id,
                row_number=number,
                natural_key=rules.natural_key_display(spec, values),
                status="pending",
                payload={"headers": list(parsed.headers), "cells": list(trimmed)},
            )
        )
    AuditRecorder(session).record(
        user_action_spec(
            action=MDM_IMPORT_CREATED,
            category=CATEGORY_BUSINESS,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=_resource(job.id),
            metadata={
                "entity_type": spec.entity_type,
                "row_count": len(parsed.rows),
                "byte_size": len(content),
                "file_sha256": job.file_sha256,
            },
        )
    )
    session.commit()
    return job


def handle_preview_import(
    session: SASession, context: AuthorizationContext, *, job_id: uuid.UUID
) -> ImportJob:
    """Validate every row with the SAME rules used at execution.

    P2RES §8: state-dependent parity (product-unit dimension) is evaluated here
    through the shared adapter, so preview cannot approve work execution rejects.
    Mutates only import metadata, never master data.
    """
    if not context.has(perms.IMPORTS_PREVIEW):
        raise AuthorizationDeniedError()
    require_active_organization(session, context.org_id)
    job = _locked_job(session, context, job_id)
    if job.status != "uploaded":
        raise ImportStateError()
    spec = queries.require_spec(job.entity_type)
    adapters.require_entity_capability(context, spec)
    rows = ImportRowRepository(session)
    declared: dict[str, set[str]] = {}
    seen_keys: dict[str, int] = {}
    blocked = 0
    exists = 0
    warnings = 0
    for row in rows.list_for_job(
        job.id, context.org_id, status=None, limit=rules.MAX_ROWS, offset=0
    ):
        headers, cells = _row_input(row.payload)
        values, issues = rules.validate_row(spec, headers, cells)
        blocking = [issue for issue in issues if issue.blocking]
        token = rules.natural_key_token(spec, values)
        if not blocking and token and token in seen_keys:
            first = seen_keys[token]
            blocking = [
                rules.RowIssue(
                    spec.natural_key_field,
                    "duplicate_in_file",
                    f"Duplicate of row {first} in this file.",
                    f"Remove this row or change its key; row {first} declares it.",
                    True,
                )
            ]
        error_code: str | None = None
        error_field: str | None = None
        detail: str | None = None
        warning: str | None = None
        if not blocking:
            try:
                resolved = adapters.resolve_references(
                    session, context.org_id, spec, values, declared
                )
            except adapters.UnresolvedReferenceError as exc:
                error_code = "mdm.import_row_unresolved_reference"
                error_field = exc.field
                detail = rules.truncate_detail(
                    f"Reference {exc.code!r} does not exist in this organization. "
                    "Create it first or order rows parents-first."
                )
            else:
                parity = adapters.state_dependent_issues(session, context.org_id, spec, resolved)
                if parity:
                    blocking = parity
                else:
                    found = adapters.existing_entity_id(
                        session, context.org_id, spec, values, resolved
                    )
                    if found is not None:
                        exists += 1
                        row.status = "already_exists"
                        row.entity_id = found
                        row.payload = None
                        warning = "Record already exists; execution will skip it."
                    if token and token not in seen_keys:
                        seen_keys[token] = row.row_number
                        key = rules.natural_key_parts(spec, values)[0]
                        if key:
                            declared.setdefault(spec.entity_type, set()).add(key)
        if blocking:
            error_code = f"mdm.import_row_{blocking[0].code}"
            error_field = blocking[0].field
            detail = rules.truncate_detail(f"{blocking[0].message} {blocking[0].suggestion}")
        if error_code is not None:
            blocked += 1
            row.status = "blocked"
            row.error_code = error_code
            row.error_field = error_field
            row.error_detail = detail
            row.payload = None
        elif row.status != "already_exists":
            row.status = "pending"
            row.error_code = None
            row.error_field = None
            row.error_detail = None
        if warning is not None:
            warnings += 1
            row.warning_detail = rules.truncate_detail(warning)
    clear_terminal_payloads(session, job.id)
    job.blocked_count = blocked
    job.exists_count = exists
    job.warning_count = warnings
    job.previewed_at = datetime.now(UTC)
    job.status = "validation_failed" if blocked else "preview_ready"
    AuditRecorder(session).record(
        user_action_spec(
            action=MDM_IMPORT_PREVIEWED,
            category=CATEGORY_BUSINESS,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=_resource(job.id),
            metadata={
                "entity_type": job.entity_type,
                "blocked_count": blocked,
                "exists_count": exists,
                "warning_count": warnings,
                "outcome": job.status,
            },
        )
    )
    session.commit()
    return job


def handle_approve_import(
    session: SASession, context: AuthorizationContext, *, job_id: uuid.UUID
) -> ImportJob:
    """P2RES §5: a job whose payload was irreversibly removed must never become
    executable again, so approval refuses expired rows."""
    if not context.has(perms.IMPORTS_EXECUTE):
        raise AuthorizationDeniedError()
    require_active_organization(session, context.org_id)
    job = _locked_job(session, context, job_id)
    if job.status not in ("preview_ready", "failed", "completed_with_errors"):
        raise ImportStateError()
    if ImportRowRepository(session).counts_by_status(job.id).get("blocked", 0):
        raise ImportBlockedError()
    if expired_row_count(session, job.id):
        raise ImportStateError("Import payload expired; re-upload the file.")
    job.status = "approved"
    job.approved_at = datetime.now(UTC)
    job.approved_by_id = context.user_id
    AuditRecorder(session).record(
        user_action_spec(
            action=MDM_IMPORT_APPROVED,
            category=CATEGORY_BUSINESS,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=_resource(job.id),
            metadata={
                "entity_type": job.entity_type,
                "row_count": job.row_count,
                "exists_count": job.exists_count,
            },
        )
    )
    session.commit()
    return job


def _finalize(session: SASession, context: AuthorizationContext, job_id: uuid.UUID) -> ImportJob:
    job = ImportJobRepository(session).get_for_update(job_id, context.org_id)
    if job is None:
        raise ImportJobNotFoundError()
    rows = ImportRowRepository(session)
    counts = rows.counts_by_status(job.id)
    job.created_count = counts.get("created", 0)
    job.exists_count = counts.get("already_exists", 0)
    job.failed_count = counts.get("failed", 0)
    job.blocked_count = counts.get("blocked", 0)
    job.warning_count = rows.warning_count(job.id)
    if counts.get("pending", 0) or job.blocked_count:
        job.status = TERMINAL_FAILED
    elif job.failed_count:
        job.status = TERMINAL_PARTIAL
    else:
        job.status = TERMINAL_OK
    clear_terminal_payloads(session, job.id)
    job.completed_at = datetime.now(UTC)
    action = MDM_IMPORT_FINISHED if job.status == TERMINAL_OK else MDM_IMPORT_FAILED
    AuditRecorder(session).record(
        user_action_spec(
            action=action,
            category=CATEGORY_BUSINESS,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=_resource(job.id),
            metadata={
                "entity_type": job.entity_type,
                "outcome": job.status,
                "created_count": job.created_count,
                "failed_count": job.failed_count,
                "exists_count": job.exists_count,
            },
        )
    )
    session.commit()
    return job


def handle_execute_import(
    session: SASession, context: AuthorizationContext, *, job_id: uuid.UUID
) -> ImportJob:
    """F1: the mutex is held on a DEDICATED pinned physical connection for the
    whole execution, so delegated per-row commits cannot release or orphan it."""
    if not context.has(perms.IMPORTS_EXECUTE):
        raise AuthorizationDeniedError()
    require_active_organization(session, context.org_id)
    with import_job_lock(session, job_id):
        return _execute_locked(session, context, job_id=job_id)


def _execute_locked(
    session: SASession, context: AuthorizationContext, *, job_id: uuid.UUID
) -> ImportJob:
    try:
        job = _locked_job(session, context, job_id)
        spec = queries.require_spec(job.entity_type)
        # P25-31: same requirement as preview; an import cannot escalate privilege.
        adapters.require_entity_capability(context, spec)
        if job.status not in EXECUTABLE_FROM:
            raise ImportStateError()
        rows = ImportRowRepository(session)
        if rows.counts_by_status(job.id).get("blocked", 0):
            raise ImportBlockedError()
        if expired_row_count(session, job.id):
            raise ImportStateError("Import payload expired; re-upload the file.")
        job.status = "processing"
        job.executed_at = job.executed_at or datetime.now(UTC)
        job.executed_by_id = context.user_id
        job.completed_at = None
        AuditRecorder(session).record(
            user_action_spec(
                action=MDM_IMPORT_EXECUTED,
                category=CATEGORY_BUSINESS,
                user_id=context.user_id,
                org_id=context.org_id,
                resource=_resource(job.id),
                metadata={"entity_type": job.entity_type},
            )
        )
        # Commit BEFORE delegating: handlers commit per row, and a second
        # executor must observe 'processing', not a stale 'approved'.
        session.commit()
        for row in rows.executable_rows(job.id):
            headers, cells = _row_input(row.payload)
            values, issues = rules.validate_row(spec, headers, cells)
            blocking = [issue for issue in issues if issue.blocking]
            if blocking:
                fresh = rows.get_in_job(row.id, job.id, context.org_id)
                if fresh is not None:
                    fresh.status = "failed"
                    fresh.error_code = f"mdm.import_row_{blocking[0].code}"
                    fresh.error_field = blocking[0].field
                    fresh.error_detail = rules.truncate_detail(blocking[0].message)
                    session.commit()
                continue
            try:
                resolved = adapters.resolve_references(session, context.org_id, spec, values, None)
                entity_id = adapters.create_record(session, context, spec, values, resolved)
            except AppError as exc:
                session.rollback()
                fresh = rows.get_in_job(row.id, job.id, context.org_id)
                if fresh is None:
                    raise
                if exc.code in adapters.ALREADY_EXISTS_CODES:
                    fresh.status = "already_exists"
                    fresh.warning_detail = "Record already exists; skipped."
                    fresh.payload = None  # P2R-27
                    fresh.error_code = None
                    fresh.error_field = None
                    fresh.error_detail = None
                else:
                    fresh.status = "failed"
                    fresh.error_code = exc.code
                    fresh.error_field = None
                    fresh.error_detail = rules.truncate_detail(exc.safe_detail)
                session.commit()
                continue
            except adapters.UnresolvedReferenceError as exc:
                session.rollback()
                fresh = rows.get_in_job(row.id, job.id, context.org_id)
                if fresh is None:
                    raise
                fresh.status = "failed"
                fresh.error_code = "mdm.import_row_unresolved_reference"
                fresh.error_field = exc.field
                fresh.error_detail = rules.truncate_detail(
                    f"Reference {exc.code!r} does not exist in this organization."
                )
                session.commit()
                continue
            fresh = rows.get_in_job(row.id, job.id, context.org_id)
            if fresh is not None:
                fresh.status = "created"
                fresh.entity_id = entity_id
                fresh.payload = None  # minimization: the file is not retained
                fresh.error_code = None
                fresh.error_field = None
                fresh.error_detail = None
                session.commit()
        return _finalize(session, context, job.id)
    except Exception:
        session.rollback()
        current = ImportJobRepository(session).get_for_update(job_id, context.org_id)
        if current is not None and current.status == "processing":
            current.status = TERMINAL_FAILED
            current.completed_at = datetime.now(UTC)
            AuditRecorder(session).record(
                user_action_spec(
                    action=MDM_IMPORT_FAILED,
                    category=CATEGORY_BUSINESS,
                    user_id=context.user_id,
                    org_id=context.org_id,
                    resource=_resource(current.id),
                    metadata={"entity_type": current.entity_type, "outcome": "failed"},
                )
            )
            session.commit()
        raise


def handle_record_export(
    session: SASession, context: AuthorizationContext, *, entity_type: str, row_count: int
) -> None:
    """Audit the egress event in its own transaction. The CSV is never logged."""
    if not context.has(perms.MASTER_DATA_EXPORT):
        raise AuthorizationDeniedError()
    AuditRecorder(session).record(
        user_action_spec(
            action=MDM_MASTER_DATA_EXPORTED,
            category=CATEGORY_BUSINESS,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=AuditResource(type="master_data_export", id=entity_type),
            metadata={"entity_type": entity_type, "row_count": row_count},
        )
    )
    session.commit()


def handle_purge_import_payloads(
    session: SASession,
    context: AuthorizationContext,
    *,
    older_than_days: int,
    limit: int = 1000,
) -> RetentionOutcome:
    """P2RES §4/§5/§7C + D10: retention is a DISTINCT privilege from execution.

    The D1 retryable-row window is supplied by the OPERATOR; no default exists in
    code. D10 expiration uses the owner-approved fixed 90-day abandonment window
    for uploaded/preview_ready jobs. Both operations lock each parent job in the
    same order as preview/approve/execute and re-check eligibility under that
    lock. Idempotent; a zero-mutation run emits no audit event. Only payload
    bytes are removed -- jobs, rows and audit events are never deleted. Each
    expired job records its own audit event in the same transaction.
    """
    if not context.has(perms.IMPORTS_RETENTION_MANAGE):
        raise AuthorizationDeniedError()
    require_active_organization(session, context.org_id)
    if older_than_days < 1:
        raise ImportStateError("older_than_days must be at least 1.")
    purge_outcome = purge_expired_payloads(session, context.org_id, older_than_days, limit)
    expire_outcome = expire_abandoned_jobs(
        session,
        context.org_id,
        ABANDONMENT_WINDOW_DAYS,
        limit,
    )
    if purge_outcome.rows_purged:
        AuditRecorder(session).record(
            user_action_spec(
                action=MDM_IMPORT_PAYLOADS_PURGED,
                category=CATEGORY_BUSINESS,
                user_id=context.user_id,
                org_id=context.org_id,
                resource=AuditResource(type="import_payload_retention", id=str(context.org_id)),
                metadata={
                    "older_than_days": older_than_days,
                    "jobs_examined": purge_outcome.jobs_examined,
                    "jobs_skipped": purge_outcome.jobs_skipped,
                    "jobs_affected": purge_outcome.jobs_affected,
                    "rows_purged": purge_outcome.rows_purged,
                },
            )
        )
    for expired_job in expire_outcome.expired_jobs:
        AuditRecorder(session).record(
            user_action_spec(
                action=MDM_IMPORT_EXPIRED,
                category=CATEGORY_BUSINESS,
                user_id=context.user_id,
                org_id=context.org_id,
                resource=_resource(expired_job.job_id),
                metadata={
                    "entity_type": expired_job.entity_type,
                    "previous_status": expired_job.previous_status,
                    "outcome": "expired",
                    "row_count": expired_job.row_count,
                    "rows_cleared": expired_job.rows_cleared,
                    "abandonment_window_days": ABANDONMENT_WINDOW_DAYS,
                },
            )
        )
    if purge_outcome.rows_purged or expire_outcome.jobs_expired:
        session.commit()
    return RetentionOutcome(
        jobs_examined=purge_outcome.jobs_examined,
        jobs_skipped=purge_outcome.jobs_skipped,
        jobs_affected=purge_outcome.jobs_affected,
        rows_purged=purge_outcome.rows_purged,
        abandoned_jobs_examined=expire_outcome.jobs_examined,
        abandoned_jobs_skipped=expire_outcome.jobs_skipped,
        abandoned_jobs_expired=expire_outcome.jobs_expired,
        abandoned_rows_cleared=expire_outcome.rows_cleared,
    )
