# P1.5 fiscal integration tests. Real PostgreSQL 17. Marker db.
from __future__ import annotations

import uuid
from datetime import date

import pytest
from sqlalchemy import Engine, select

from pyrb.modules.fiscal.application import permissions as perms
from pyrb.modules.fiscal.application import policy
from pyrb.modules.fiscal.application.commands import periods, years
from pyrb.modules.fiscal.domain.fiscal import (
    STATUS_CLOSED,
    STATUS_OPEN,
    FiscalDateNotCoveredError,
    FiscalOverlapError,
    FiscalPeriodClosedError,
    FiscalPeriodNotFoundError,
    FiscalPeriodsExistError,
    FiscalReopenReasonRequiredError,
    FiscalYearLabelConflictError,
    FiscalYearOverlapError,
)
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.domain.errors import AuthorizationDeniedError
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.audit.catalogue import (
    FISCAL_PERIOD_CLOSED,
    FISCAL_PERIOD_REOPENED,
    FISCAL_PERIODS_GENERATED,
    FISCAL_YEAR_CREATED,
)
from pyrb.platform.audit.models import AuditEvent
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

ALL_PERMS = frozenset(
    {
        perms.FISCAL_YEARS_CREATE,
        perms.FISCAL_YEARS_READ,
        perms.FISCAL_PERIODS_CREATE,
        perms.FISCAL_PERIODS_GENERATE,
        perms.FISCAL_PERIODS_CLOSE,
        perms.FISCAL_PERIODS_REOPEN,
        perms.FISCAL_PERIODS_READ,
    }
)


def _org(session, code_prefix: str) -> Organization:
    org = Organization(
        id=uuid7(), code=f"{code_prefix}-{uuid7()}", name="Fiscal Org", status="active"
    )
    session.add(org)
    session.commit()
    return org


def _actor(session) -> uuid.UUID:
    """Create a real iam.user row: audit.actor_user_id has a FK to it."""
    from pyrb.modules.iam.application.auth_service import hash_password
    from pyrb.modules.iam.infrastructure.models import User

    user = User(
        id=uuid7(),
        login_identity=f"actor-{uuid7()}@example.com",
        password_hash=hash_password("actor-password"),
        display_name="Actor",
        is_active=True,
    )
    session.add(user)
    session.commit()
    return user.id


def _ctx(session, org_id: uuid.UUID, codes: frozenset[str] = ALL_PERMS) -> AuthorizationContext:
    return AuthorizationContext(user_id=_actor(session), org_id=org_id, permissions=codes)


def _audit_count(session, org_id: uuid.UUID, action: str) -> int:
    rows = (
        session.execute(
            select(AuditEvent.id).where(AuditEvent.org_id == org_id, AuditEvent.action == action)
        )
        .scalars()
        .all()
    )
    return len(rows)


@pytest.mark.db
def test_year_creation_emits_audit(db_engine: Engine) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org = _org(session, "fy")
        year = years.handle_create_fiscal_year(
            session,
            _ctx(session, org.id),
            label="FY2026-27",
            start_date=date(2026, 7, 1),
            end_date=date(2027, 7, 1),
        )
        assert year.organization_id == org.id
        assert _audit_count(session, org.id, FISCAL_YEAR_CREATED) == 1
    finally:
        session.close()


@pytest.mark.db
def test_overlapping_year_is_rejected(db_engine: Engine) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org = _org(session, "ov")
        ctx = _ctx(session, org.id)
        years.handle_create_fiscal_year(
            session, ctx, label="A", start_date=date(2026, 1, 1), end_date=date(2027, 1, 1)
        )
        with pytest.raises(FiscalYearOverlapError):
            years.handle_create_fiscal_year(
                session,
                ctx,
                label="B",
                start_date=date(2026, 6, 1),
                end_date=date(2027, 6, 1),
            )
    finally:
        session.close()


@pytest.mark.db
def test_duplicate_year_label_is_rejected(db_engine: Engine) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org = _org(session, "dup")
        ctx = _ctx(session, org.id)
        years.handle_create_fiscal_year(
            session, ctx, label="SAME", start_date=date(2026, 1, 1), end_date=date(2027, 1, 1)
        )
        with pytest.raises(FiscalYearLabelConflictError):
            years.handle_create_fiscal_year(
                session,
                ctx,
                label="SAME",
                start_date=date(2027, 1, 1),
                end_date=date(2028, 1, 1),
            )
    finally:
        session.close()


@pytest.mark.db
def test_generation_is_gap_free_and_audited(db_engine: Engine) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org = _org(session, "gen")
        ctx = _ctx(session, org.id)
        year = years.handle_create_fiscal_year(
            session, ctx, label="FY", start_date=date(2026, 7, 1), end_date=date(2027, 7, 1)
        )
        created = periods.handle_generate_periods(
            session, ctx, fiscal_year_id=year.id, period_type="monthly"
        )
        assert len(created) == 12
        assert [p.sequence for p in created] == list(range(1, 13))
        assert created[0].start_date == date(2026, 7, 1)
        assert created[-1].end_date == date(2027, 7, 1)
        assert _audit_count(session, org.id, FISCAL_PERIODS_GENERATED) == 1

        with pytest.raises(FiscalPeriodsExistError):
            periods.handle_generate_periods(
                session, ctx, fiscal_year_id=year.id, period_type="monthly"
            )
    finally:
        session.close()


@pytest.mark.db
def test_manual_period_overlap_is_rejected(db_engine: Engine) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org = _org(session, "mo")
        ctx = _ctx(session, org.id)
        year = years.handle_create_fiscal_year(
            session, ctx, label="FY", start_date=date(2026, 1, 1), end_date=date(2027, 1, 1)
        )
        periods.handle_create_period(
            session,
            ctx,
            fiscal_year_id=year.id,
            label="P1",
            start_date=date(2026, 1, 1),
            end_date=date(2026, 3, 1),
            period_type="custom",
        )
        with pytest.raises(FiscalOverlapError):
            periods.handle_create_period(
                session,
                ctx,
                fiscal_year_id=year.id,
                label="P2",
                start_date=date(2026, 2, 1),
                end_date=date(2026, 4, 1),
                period_type="custom",
            )
    finally:
        session.close()


@pytest.mark.db
def test_close_is_audited_and_idempotent(db_engine: Engine) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org = _org(session, "cl")
        ctx = _ctx(session, org.id)
        year = years.handle_create_fiscal_year(
            session, ctx, label="FY", start_date=date(2026, 1, 1), end_date=date(2027, 1, 1)
        )
        created = periods.handle_generate_periods(
            session, ctx, fiscal_year_id=year.id, period_type="monthly"
        )
        target = created[0]

        closed = periods.handle_close_period(session, ctx, period_id=target.id)
        assert closed.status == STATUS_CLOSED
        assert closed.closed_at is not None
        assert closed.closed_by_id == ctx.user_id
        assert _audit_count(session, org.id, FISCAL_PERIOD_CLOSED) == 1

        periods.handle_close_period(session, ctx, period_id=target.id)
        assert _audit_count(session, org.id, FISCAL_PERIOD_CLOSED) == 1
    finally:
        session.close()


@pytest.mark.db
def test_reopen_requires_reason_and_preserves_closure(db_engine: Engine) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org = _org(session, "ro")
        ctx = _ctx(session, org.id)
        year = years.handle_create_fiscal_year(
            session, ctx, label="FY", start_date=date(2026, 1, 1), end_date=date(2027, 1, 1)
        )
        target = periods.handle_generate_periods(
            session, ctx, fiscal_year_id=year.id, period_type="annual"
        )[0]
        closed = periods.handle_close_period(session, ctx, period_id=target.id)
        original_closed_at = closed.closed_at

        with pytest.raises(FiscalReopenReasonRequiredError):
            periods.handle_reopen_period(session, ctx, period_id=target.id, reason="   ")

        reopened = periods.handle_reopen_period(
            session, ctx, period_id=target.id, reason="audit correction"
        )
        assert reopened.status == STATUS_OPEN
        assert reopened.closed_at == original_closed_at
        assert reopened.closed_by_id == ctx.user_id
        assert reopened.reopened_at is not None
        assert reopened.reopen_reason == "audit correction"
        assert _audit_count(session, org.id, FISCAL_PERIOD_REOPENED) == 1
    finally:
        session.close()


@pytest.mark.db
def test_command_rejects_missing_capability(db_engine: Engine) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org = _org(session, "cap")
        ctx = _ctx(session, org.id)
        year = years.handle_create_fiscal_year(
            session, ctx, label="FY", start_date=date(2026, 1, 1), end_date=date(2027, 1, 1)
        )
        target = periods.handle_generate_periods(
            session, ctx, fiscal_year_id=year.id, period_type="annual"
        )[0]
        periods.handle_close_period(session, ctx, period_id=target.id)

        weak = _ctx(session, org.id, frozenset({perms.FISCAL_PERIODS_READ}))
        with pytest.raises(AuthorizationDeniedError):
            periods.handle_reopen_period(session, weak, period_id=target.id, reason="nope")
    finally:
        session.close()


@pytest.mark.db
def test_date_policy_open_closed_and_uncovered(db_engine: Engine) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org = _org(session, "pol")
        ctx = _ctx(session, org.id)
        year = years.handle_create_fiscal_year(
            session, ctx, label="FY", start_date=date(2026, 1, 1), end_date=date(2027, 1, 1)
        )
        created = periods.handle_generate_periods(
            session, ctx, fiscal_year_id=year.id, period_type="monthly"
        )

        window = policy.require_open_period(session, org_id=org.id, on_date=date(2026, 1, 15))
        assert window.period_id == created[0].id
        assert window.is_open

        # Half-open: the end date belongs to the NEXT period.
        boundary = policy.resolve_for_date(session, org_id=org.id, on_date=date(2026, 2, 1))
        assert boundary.period_id == created[1].id

        periods.handle_close_period(session, ctx, period_id=created[0].id)
        with pytest.raises(FiscalPeriodClosedError):
            policy.require_open_period(session, org_id=org.id, on_date=date(2026, 1, 15))

        with pytest.raises(FiscalDateNotCoveredError):
            policy.resolve_for_date(session, org_id=org.id, on_date=date(2030, 1, 1))
    finally:
        session.close()


@pytest.mark.db
def test_cross_tenant_period_is_invisible(db_engine: Engine) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org_a = _org(session, "ta")
        org_b = _org(session, "tb")
        ctx_a = _ctx(session, org_a.id)
        ctx_b = _ctx(session, org_b.id)
        year_a = years.handle_create_fiscal_year(
            session, ctx_a, label="FY", start_date=date(2026, 1, 1), end_date=date(2027, 1, 1)
        )
        target = periods.handle_generate_periods(
            session, ctx_a, fiscal_year_id=year_a.id, period_type="annual"
        )[0]

        with pytest.raises(FiscalPeriodNotFoundError):
            periods.handle_close_period(session, ctx_b, period_id=target.id)

        session.refresh(target)
        assert target.status == STATUS_OPEN
        assert _audit_count(session, org_b.id, FISCAL_PERIOD_CLOSED) == 0
    finally:
        session.close()
