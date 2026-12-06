"""Fiscal-year command handler.

Concurrency (D4): a transaction-scoped advisory lock keyed by organization serializes
year creation, so the overlap check cannot race. The parent organization row lives in
another module's schema, so a conventional row lock would require a cross-module
infrastructure import; the advisory lock avoids that.

Capability is re-checked here, not only at the route, so no alternate call path bypasses
authorization.
"""

from __future__ import annotations

from datetime import date

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as SASession

from pyrb.modules.fiscal.application.permissions import FISCAL_YEARS_CREATE
from pyrb.modules.fiscal.domain.fiscal import (
    YEAR_STATUS_ACTIVE,
    assert_no_year_overlap,
    require_label,
    validate_interval,
)
from pyrb.modules.fiscal.infrastructure.models import FiscalYear
from pyrb.modules.fiscal.infrastructure.repositories import FiscalYearRepository
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.domain.errors import AuthorizationDeniedError, GrantConflictError
from pyrb.platform.audit.catalogue import CATEGORY_FISCAL, FISCAL_YEAR_CREATED
from pyrb.platform.audit.context import AuditResource
from pyrb.platform.audit.service import AuditRecorder, user_action_spec
from pyrb.platform.ids import uuid7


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
        raise GrantConflictError("Fiscal year label already exists.") from exc
    return year
