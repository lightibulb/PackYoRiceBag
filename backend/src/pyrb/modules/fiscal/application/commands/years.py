"""Fiscal-year command handlers.

Concurrency (ADR-022 D4): a transaction-scoped advisory lock keyed by organization
serializes year creation, so the overlap check cannot race. Closing locks the year
row FOR UPDATE and re-checks status after the lock.

Lifecycle (Batch G2): a year may be CLOSED only when every period in it is closed.
A year with zero periods may close (vacuously satisfied) — otherwise an unused year
could never be closed. Year REOPEN is deliberately NOT implemented: it requires a
policy decision about whether closed periods reopen with it.

Error translation (G4): only the known uniqueness constraint maps to a domain
conflict. Any other integrity failure is re-raised so it stays observable instead
of being disguised as a user mistake.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as SASession

from pyrb.modules.fiscal.application.permissions import (
    FISCAL_YEARS_CLOSE,
    FISCAL_YEARS_CREATE,
)
from pyrb.modules.fiscal.domain.fiscal import (
    YEAR_STATUS_ACTIVE,
    YEAR_STATUS_CLOSED,
    FiscalOpenPeriodsExistError,
    FiscalYearLabelConflictError,
    FiscalYearNotFoundError,
    assert_no_year_overlap,
    require_label,
    validate_interval,
)
from pyrb.modules.fiscal.infrastructure.models import FiscalYear
from pyrb.modules.fiscal.infrastructure.repositories import (
    FiscalPeriodRepository,
    FiscalYearRepository,
)
from pyrb.modules.iam import (
    AuthorizationContext,
    AuthorizationDeniedError,
    require_active_organization,
)
from pyrb.platform.audit.catalogue import (
    CATEGORY_FISCAL,
    FISCAL_YEAR_CLOSED,
    FISCAL_YEAR_CREATED,
    SEVERITY_WARNING,
)
from pyrb.platform.audit.context import AuditResource
from pyrb.platform.audit.service import AuditRecorder, user_action_spec
from pyrb.platform.errors import integrity_constraint_name
from pyrb.platform.ids import uuid7

_YEAR_LABEL_UQ = "uq_fiscal_year_org_label"


def _raise_for_integrity(exc: IntegrityError) -> None:
    if integrity_constraint_name(exc) == _YEAR_LABEL_UQ:
        raise FiscalYearLabelConflictError() from exc
    raise exc


def handle_create_fiscal_year(
    session: SASession,
    context: AuthorizationContext,
    *,
    label: str,
    start_date: date,
    end_date: date,
) -> FiscalYear:
    if FISCAL_YEARS_CREATE not in context.permissions:
        raise AuthorizationDeniedError()
    require_active_organization(session, context.org_id)

    cleaned = require_label(label)
    validate_interval(start_date, end_date)

    years = FiscalYearRepository(session)
    years.lock_organization(context.org_id)
    assert_no_year_overlap(
        candidate_start=start_date,
        candidate_end=end_date,
        existing=years.intervals_in_org(context.org_id),
    )

    year = FiscalYear(
        id=uuid7(),
        organization_id=context.org_id,
        label=cleaned,
        start_date=start_date,
        end_date=end_date,
        status=YEAR_STATUS_ACTIVE,
    )
    years.add(year)

    AuditRecorder(session).record(
        user_action_spec(
            action=FISCAL_YEAR_CREATED,
            category=CATEGORY_FISCAL,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=AuditResource(type="fiscal_year", id=str(year.id)),
            metadata={
                "label": cleaned,
                "start_date": start_date.isoformat(),
                "end_date_exclusive": end_date.isoformat(),
            },
        )
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        _raise_for_integrity(exc)
    return year


def handle_close_fiscal_year(
    session: SASession,
    context: AuthorizationContext,
    *,
    fiscal_year_id: uuid.UUID,
) -> FiscalYear:
    """Close a fiscal year. Idempotent: an already-closed year is a silent no-op.

    ADR-028 exemption: closeout remains available on inactive organizations.
    """
    if FISCAL_YEARS_CLOSE not in context.permissions:
        raise AuthorizationDeniedError()

    years = FiscalYearRepository(session)
    years.lock_organization(context.org_id)
    year = years.get_for_update(fiscal_year_id, context.org_id)
    if year is None:
        raise FiscalYearNotFoundError()
    if year.status == YEAR_STATUS_CLOSED:
        return year

    if FiscalPeriodRepository(session).open_count_in_year(year.id) > 0:
        raise FiscalOpenPeriodsExistError()

    year.status = YEAR_STATUS_CLOSED
    AuditRecorder(session).record(
        user_action_spec(
            action=FISCAL_YEAR_CLOSED,
            category=CATEGORY_FISCAL,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=AuditResource(type="fiscal_year", id=str(year.id)),
            severity=SEVERITY_WARNING,
            metadata={"label": year.label, "closed_at": datetime.now(UTC).isoformat()},
        )
    )
    session.commit()
    return year
