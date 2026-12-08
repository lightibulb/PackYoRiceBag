"""Fiscal HTTP edge. Thin: parse, delegate, return views.

Domain errors subclass AppError and are rendered as RFC 9457 problem+json by the
central handler in platform/web/errors.py. Routes deliberately do NOT convert them
to HTTPException, which would bypass that convention.

No route commits. No route imports infrastructure.
"""

from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session as SASession

from pyrb.modules.fiscal.api import schemas
from pyrb.modules.fiscal.application import permissions as perms
from pyrb.modules.fiscal.application import policy, queries
from pyrb.modules.fiscal.application.commands import periods, years
from pyrb.modules.fiscal.application.dto import FiscalPeriodView, FiscalYearView
from pyrb.modules.iam.api.dependencies import require_permission
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.platform.db import session_dependency

router = APIRouter(prefix="/api/v1/fiscal", tags=["fiscal"])

SessionDep = Annotated[SASession, Depends(session_dependency)]


def _year_response(view: FiscalYearView) -> schemas.FiscalYearResponse:
    return schemas.FiscalYearResponse(**view.__dict__)


def _period_response(view: FiscalPeriodView) -> schemas.FiscalPeriodResponse:
    return schemas.FiscalPeriodResponse(**view.__dict__)


@router.get("/years", response_model=list[schemas.FiscalYearResponse])
def list_fiscal_years(
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.FISCAL_YEARS_READ))],
) -> list[schemas.FiscalYearResponse]:
    return [_year_response(v) for v in queries.list_years(session, context.org_id)]


@router.post("/years", response_model=schemas.FiscalYearResponse, status_code=201)
def create_fiscal_year(
    body: schemas.FiscalYearCreateRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.FISCAL_YEARS_CREATE))
    ],
) -> schemas.FiscalYearResponse:
    year = years.handle_create_fiscal_year(
        session, context, label=body.label, start_date=body.start_date, end_date=body.end_date
    )
    return _year_response(queries.year_view(year))


@router.post("/years/{fiscal_year_id}/close", response_model=schemas.FiscalYearResponse)
def close_fiscal_year(
    fiscal_year_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.FISCAL_YEARS_CLOSE))],
) -> schemas.FiscalYearResponse:
    year = years.handle_close_fiscal_year(session, context, fiscal_year_id=fiscal_year_id)
    return _year_response(queries.year_view(year))


@router.get("/years/{fiscal_year_id}/periods", response_model=list[schemas.FiscalPeriodResponse])
def list_periods(
    fiscal_year_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.FISCAL_PERIODS_READ))
    ],
) -> list[schemas.FiscalPeriodResponse]:
    views = queries.list_periods_in_year(session, context.org_id, fiscal_year_id)
    return [_period_response(v) for v in views]


@router.post(
    "/years/{fiscal_year_id}/periods",
    response_model=schemas.FiscalPeriodResponse,
    status_code=201,
)
def create_period(
    fiscal_year_id: uuid.UUID,
    body: schemas.PeriodCreateRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.FISCAL_PERIODS_CREATE))
    ],
) -> schemas.FiscalPeriodResponse:
    period = periods.handle_create_period(
        session,
        context,
        fiscal_year_id=fiscal_year_id,
        label=body.label,
        start_date=body.start_date,
        end_date=body.end_date,
        period_type=body.period_type,
    )
    return _period_response(queries.period_view(period))


@router.post(
    "/years/{fiscal_year_id}/periods/generate",
    response_model=list[schemas.FiscalPeriodResponse],
    status_code=201,
)
def generate_periods(
    fiscal_year_id: uuid.UUID,
    body: schemas.PeriodGenerateRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.FISCAL_PERIODS_GENERATE))
    ],
) -> list[schemas.FiscalPeriodResponse]:
    created = periods.handle_generate_periods(
        session, context, fiscal_year_id=fiscal_year_id, period_type=body.period_type
    )
    return [_period_response(queries.period_view(p)) for p in created]


@router.post("/periods/{period_id}/close", response_model=schemas.FiscalPeriodResponse)
def close_period(
    period_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.FISCAL_PERIODS_CLOSE))
    ],
) -> schemas.FiscalPeriodResponse:
    period = periods.handle_close_period(session, context, period_id=period_id)
    return _period_response(queries.period_view(period))


@router.post("/periods/{period_id}/reopen", response_model=schemas.FiscalPeriodResponse)
def reopen_period(
    period_id: uuid.UUID,
    body: schemas.PeriodReopenRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.FISCAL_PERIODS_REOPEN))
    ],
) -> schemas.FiscalPeriodResponse:
    period = periods.handle_reopen_period(session, context, period_id=period_id, reason=body.reason)
    return _period_response(queries.period_view(period))


@router.get("/periods/lookup", response_model=schemas.PeriodWindowResponse)
def lookup_period_for_date(
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.FISCAL_PERIODS_READ))
    ],
    on_date: Annotated[date, Query(description="Date to map to a fiscal period.")],
) -> schemas.PeriodWindowResponse:
    window = policy.resolve_for_date(session, org_id=context.org_id, on_date=on_date)
    return schemas.PeriodWindowResponse(
        period_id=window.period_id,
        fiscal_year_id=window.fiscal_year_id,
        organization_id=window.organization_id,
        label=window.label,
        sequence=window.sequence,
        start_date=window.start_date,
        end_date=window.end_date,
        status=window.status,
        is_open=window.is_open,
    )
