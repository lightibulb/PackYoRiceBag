# Batch G: command-level invariants and year lifecycle. Real PostgreSQL. Marker db.
from __future__ import annotations

import uuid
from datetime import date

import pytest
from sqlalchemy import Engine, select

from pyrb.modules.fiscal.application import permissions as perms
from pyrb.modules.fiscal.application.commands import periods, years
from pyrb.modules.fiscal.domain.fiscal import (
    YEAR_STATUS_CLOSED,
    FiscalOpenPeriodsExistError,
    FiscalPeriodTypeError,
    FiscalYearClosedError,
)
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.domain.errors import AuthorizationDeniedError
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.audit.catalogue import FISCAL_YEAR_CLOSED
from pyrb.platform.audit.models import AuditEvent
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

ALL = frozenset(
    {
        perms.FISCAL_YEARS_CREATE,
        perms.FISCAL_YEARS_CLOSE,
        perms.FISCAL_PERIODS_CREATE,
        perms.FISCAL_PERIODS_GENERATE,
        perms.FISCAL_PERIODS_CLOSE,
        perms.FISCAL_PERIODS_REOPEN,
    }
)


def _actor(session) -> uuid.UUID:
    from pyrb.modules.iam.application.auth_service import hash_password
    from pyrb.modules.iam.infrastructure.models import User

    u = User(
        id=uuid7(),
        login_identity=f"g-actor-{uuid7()}@example.com",
        password_hash=hash_password("g-password"),
        display_name="G Actor",
        is_active=True,
    )
    session.add(u)
    session.commit()
    return u.id


def _seed(db_engine: Engine):
    factory = create_session_factory(db_engine)
    s = factory()
    try:
        org = Organization(id=uuid7(), code=f"g-{uuid7()}", name="G", status="active")
        s.add(org)
        s.commit()
        ctx = AuthorizationContext(user_id=_actor(s), org_id=org.id, permissions=ALL)
        year = years.handle_create_fiscal_year(
            s, ctx, label="FY", start_date=date(2026, 1, 1), end_date=date(2027, 1, 1)
        )
        return factory, org.id, year.id, ctx
    finally:
        s.close()


@pytest.mark.db
def test_invalid_period_type_rejected_at_command_boundary(db_engine: Engine) -> None:
    """G1: must NOT fall through to a DB CHECK translated as an IAM conflict."""
    factory, _org, year_id, ctx = _seed(db_engine)
    s = factory()
    try:
        with pytest.raises(FiscalPeriodTypeError):
            periods.handle_create_period(
                s,
                ctx,
                fiscal_year_id=year_id,
                label="P1",
                start_date=date(2026, 1, 1),
                end_date=date(2026, 2, 1),
                period_type="fortnightly",
            )
        s.rollback()
    finally:
        s.close()


@pytest.mark.db
def test_year_close_requires_all_periods_closed(db_engine: Engine) -> None:
    factory, org_id, year_id, ctx = _seed(db_engine)
    s = factory()
    try:
        created = periods.handle_generate_periods(
            s, ctx, fiscal_year_id=year_id, period_type="monthly"
        )
        with pytest.raises(FiscalOpenPeriodsExistError):
            years.handle_close_fiscal_year(s, ctx, fiscal_year_id=year_id)
        s.rollback()

        for p in created:
            periods.handle_close_period(s, ctx, period_id=p.id)

        closed = years.handle_close_fiscal_year(s, ctx, fiscal_year_id=year_id)
        assert closed.status == YEAR_STATUS_CLOSED

        events = (
            s.execute(
                select(AuditEvent.id).where(
                    AuditEvent.org_id == org_id, AuditEvent.action == FISCAL_YEAR_CLOSED
                )
            )
            .scalars()
            .all()
        )
        assert len(events) == 1

        years.handle_close_fiscal_year(s, ctx, fiscal_year_id=year_id)
        again = (
            s.execute(
                select(AuditEvent.id).where(
                    AuditEvent.org_id == org_id, AuditEvent.action == FISCAL_YEAR_CLOSED
                )
            )
            .scalars()
            .all()
        )
        assert len(again) == 1
    finally:
        s.close()


@pytest.mark.db
def test_closed_year_rejects_new_periods(db_engine: Engine) -> None:
    factory, _org, year_id, ctx = _seed(db_engine)
    s = factory()
    try:
        years.handle_close_fiscal_year(s, ctx, fiscal_year_id=year_id)
        with pytest.raises(FiscalYearClosedError):
            periods.handle_create_period(
                s,
                ctx,
                fiscal_year_id=year_id,
                label="P1",
                start_date=date(2026, 1, 1),
                end_date=date(2026, 2, 1),
                period_type="custom",
            )
        s.rollback()
        with pytest.raises(FiscalYearClosedError):
            periods.handle_generate_periods(s, ctx, fiscal_year_id=year_id, period_type="monthly")
        s.rollback()
    finally:
        s.close()


@pytest.mark.db
def test_year_close_requires_capability(db_engine: Engine) -> None:
    factory, org_id, year_id, _ctx = _seed(db_engine)
    s = factory()
    try:
        weak = AuthorizationContext(user_id=_actor(s), org_id=org_id, permissions=frozenset())
        with pytest.raises(AuthorizationDeniedError):
            years.handle_close_fiscal_year(s, weak, fiscal_year_id=year_id)
        s.rollback()
    finally:
        s.close()
