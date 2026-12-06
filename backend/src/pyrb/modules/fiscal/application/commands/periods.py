"""Fiscal-period command handlers: create, generate, close, reopen.

Concurrency (D4):
  - create/generate lock the parent fiscal_year row FOR UPDATE, then validate overlap
    inside that lock. Concurrent overlapping inserts therefore serialize.
  - close/reopen lock the period row FOR UPDATE and re-check status after the lock.

Idempotency (declared): closing an already-closed period, and reopening an
already-open period, are no-ops that return the period unchanged and emit NO audit
event, because no logical change occurred.

Generation refuses a year that already has periods. It never silently regenerates.

Reopen preserves closed_at and closed_by_id so the prior closure remains interpretable.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as SASession

from pyrb.modules.fiscal.application import permissions as perms
from pyrb.modules.fiscal.application.preclose import run_pre_close
from pyrb.modules.fiscal.domain.fiscal import (
    STATUS_CLOSED,
    STATUS_OPEN,
    FiscalPeriodNotFoundError,
    FiscalPeriodsExistError,
    FiscalReopenReasonRequiredError,
    FiscalYearNotFoundError,
    assert_no_overlap,
    generate_boundaries,
    generated_period_label,
    require_label,
    validate_within_year,
)
from pyrb.modules.fiscal.infrastructure.models import FiscalPeriod, FiscalYear
from pyrb.modules.fiscal.infrastructure.repositories import (
    FiscalPeriodRepository,
    FiscalYearRepository,
)
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.domain.errors import AuthorizationDeniedError, GrantConflictError
from pyrb.platform.audit.catalogue import (
    CATEGORY_FISCAL,
    FISCAL_PERIOD_CLOSED,
    FISCAL_PERIOD_CREATED,
    FISCAL_PERIOD_REOPENED,
    FISCAL_PERIODS_GENERATED,
    SEVERITY_CRITICAL,
    SEVERITY_WARNING,
)
from pyrb.platform.audit.context import AuditResource
from pyrb.platform.audit.service import AuditRecorder, user_action_spec
from pyrb.platform.ids import uuid7


def _locked_year(
    session: SASession, context: AuthorizationContext, fiscal_year_id: uuid.UUID
) -> FiscalYear:
    year = FiscalYearRepository(session).get_for_update(fiscal_year_id, context.org_id)
    if year is None:
        raise FiscalYearNotFoundError()
    return year


def _period_resource(period_id: uuid.UUID) -> AuditResource:
    return AuditResource(type="fiscal_period", id=str(period_id))


def handle_create_period(
    session: SASession,
    context: AuthorizationContext,
    *,
    fiscal_year_id: uuid.UUID,
    label: str,
    start_date: date,
    end_date: date,
    period_type: str,
) -> FiscalPeriod:
    if perms.FISCAL_PERIODS_CREATE not in context.permissions:
        raise AuthorizationDeniedError()

    cleaned = require_label(label)
    year = _locked_year(session, context, fiscal_year_id)
    validate_within_year(
        period_start=start_date,
        period_end=end_date,
        year_start=year.start_date,
        year_end=year.end_date,
    )

    periods = FiscalPeriodRepository(session)
    assert_no_overlap(
        candidate_start=start_date,
        candidate_end=end_date,
        existing=periods.intervals_in_year(year.id),
    )

    period = FiscalPeriod(
        id=uuid7(),
        organization_id=context.org_id,
        fiscal_year_id=year.id,
        label=cleaned,
        sequence=periods.next_sequence(year.id),
        start_date=start_date,
        end_date=end_date,
        period_type=period_type,
        status=STATUS_OPEN,
    )
    periods.add(period)

    AuditRecorder(session).record(
        user_action_spec(
            action=FISCAL_PERIOD_CREATED,
            category=CATEGORY_FISCAL,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=_period_resource(period.id),
            metadata={
                "label": cleaned,
                "sequence": period.sequence,
                "start_date": start_date.isoformat(),
                "end_date_exclusive": end_date.isoformat(),
            },
        )
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise GrantConflictError("Period label or sequence already exists.") from exc
    return period


def handle_generate_periods(
    session: SASession,
    context: AuthorizationContext,
    *,
    fiscal_year_id: uuid.UUID,
    period_type: str,
) -> list[FiscalPeriod]:
    if perms.FISCAL_PERIODS_GENERATE not in context.permissions:
        raise AuthorizationDeniedError()

    year = _locked_year(session, context, fiscal_year_id)
    periods = FiscalPeriodRepository(session)
    if periods.list_in_year(year.id):
        raise FiscalPeriodsExistError()

    boundaries = generate_boundaries(
        year_start=year.start_date, year_end=year.end_date, period_type=period_type
    )

    created: list[FiscalPeriod] = []
    for sequence, (start_date, end_date) in enumerate(boundaries, start=1):
        period = FiscalPeriod(
            id=uuid7(),
            organization_id=context.org_id,
            fiscal_year_id=year.id,
            label=generated_period_label(
                period_type=period_type, sequence=sequence, start_date=start_date
            ),
            sequence=sequence,
            start_date=start_date,
            end_date=end_date,
            period_type=period_type,
            status=STATUS_OPEN,
        )
        periods.add(period)
        created.append(period)

    AuditRecorder(session).record(
        user_action_spec(
            action=FISCAL_PERIODS_GENERATED,
            category=CATEGORY_FISCAL,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=AuditResource(type="fiscal_year", id=str(year.id)),
            metadata={"period_type": period_type, "period_count": len(created)},
        )
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise GrantConflictError("Period generation conflicted with existing rows.") from exc
    return created


def handle_close_period(
    session: SASession,
    context: AuthorizationContext,
    *,
    period_id: uuid.UUID,
) -> FiscalPeriod:
    if perms.FISCAL_PERIODS_CLOSE not in context.permissions:
        raise AuthorizationDeniedError()

    period = FiscalPeriodRepository(session).get_for_update(period_id, context.org_id)
    if period is None:
        raise FiscalPeriodNotFoundError()
    if period.status == STATUS_CLOSED:
        return period

    validator_names = run_pre_close(session, period=period)

    now = datetime.now(UTC)
    period.status = STATUS_CLOSED
    period.closed_at = now
    period.closed_by_id = context.user_id

    AuditRecorder(session).record(
        user_action_spec(
            action=FISCAL_PERIOD_CLOSED,
            category=CATEGORY_FISCAL,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=_period_resource(period.id),
            severity=SEVERITY_WARNING,
            metadata={"pre_close_validators": list(validator_names)},
        )
    )
    session.commit()
    return period


def handle_reopen_period(
    session: SASession,
    context: AuthorizationContext,
    *,
    period_id: uuid.UUID,
    reason: str,
) -> FiscalPeriod:
    if perms.FISCAL_PERIODS_REOPEN not in context.permissions:
        raise AuthorizationDeniedError()

    cleaned = reason.strip()
    if not cleaned:
        raise FiscalReopenReasonRequiredError()

    period = FiscalPeriodRepository(session).get_for_update(period_id, context.org_id)
    if period is None:
        raise FiscalPeriodNotFoundError()
    if period.status == STATUS_OPEN:
        return period

    previous_closed_at = period.closed_at
    period.status = STATUS_OPEN
    period.reopened_at = datetime.now(UTC)
    period.reopened_by_id = context.user_id
    period.reopen_reason = cleaned

    AuditRecorder(session).record(
        user_action_spec(
            action=FISCAL_PERIOD_REOPENED,
            category=CATEGORY_FISCAL,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=_period_resource(period.id),
            severity=SEVERITY_CRITICAL,
            metadata={
                "reason": cleaned,
                "previous_closed_at": (
                    previous_closed_at.isoformat() if previous_closed_at is not None else None
                ),
            },
        )
    )
    session.commit()
    return period
