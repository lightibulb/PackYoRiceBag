# P1.5 D4 proof: real PostgreSQL, one connection per thread, barrier-synchronized.
# Markers concurrency, db.
from __future__ import annotations

import time
import uuid
from datetime import date
from threading import Barrier, Event, Thread

import pytest
from sqlalchemy import Engine, select, text

from pyrb.modules.fiscal.application import permissions as perms
from pyrb.modules.fiscal.application import policy
from pyrb.modules.fiscal.application.commands import periods, years
from pyrb.modules.fiscal.domain.fiscal import (
    STATUS_CLOSED,
    FiscalOverlapError,
    FiscalPeriodsExistError,
)
from pyrb.modules.fiscal.infrastructure.models import FiscalPeriod
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.audit.catalogue import FISCAL_PERIOD_CLOSED
from pyrb.platform.audit.models import AuditEvent
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

ALL_PERMS = frozenset(
    {
        perms.FISCAL_YEARS_CREATE,
        perms.FISCAL_PERIODS_CREATE,
        perms.FISCAL_PERIODS_GENERATE,
        perms.FISCAL_PERIODS_CLOSE,
        perms.FISCAL_PERIODS_REOPEN,
    }
)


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


def _seed_year(db_engine: Engine):
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org = Organization(
            id=uuid7(), code=f"cc-{uuid7()}", name="Concurrency Org", status="active"
        )
        session.add(org)
        session.commit()
        ctx = AuthorizationContext(user_id=_actor(session), org_id=org.id, permissions=ALL_PERMS)
        year = years.handle_create_fiscal_year(
            session, ctx, label="FY", start_date=date(2026, 1, 1), end_date=date(2027, 1, 1)
        )
        return factory, org.id, year.id, ctx
    finally:
        session.close()


@pytest.mark.concurrency
@pytest.mark.db
def test_concurrent_generation_yields_exactly_one_set(db_engine: Engine) -> None:
    factory, _org_id, year_id, ctx = _seed_year(db_engine)
    attempts = 4
    barrier = Barrier(attempts)
    outcomes: list[str] = []
    errors: list[BaseException] = []

    def worker() -> None:
        session = factory()
        try:
            barrier.wait(timeout=20)
            periods.handle_generate_periods(
                session, ctx, fiscal_year_id=year_id, period_type="monthly"
            )
            outcomes.append("created")
        except FiscalPeriodsExistError:
            outcomes.append("rejected")
        except BaseException as exc:
            errors.append(exc)
        finally:
            session.close()

    threads = [Thread(target=worker) for _ in range(attempts)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=45)

    assert not errors, errors
    assert outcomes.count("created") == 1
    assert outcomes.count("rejected") == attempts - 1

    verify = factory()
    try:
        rows = (
            verify.execute(select(FiscalPeriod.id).where(FiscalPeriod.fiscal_year_id == year_id))
            .scalars()
            .all()
        )
        assert len(rows) == 12
    finally:
        verify.close()


@pytest.mark.concurrency
@pytest.mark.db
def test_concurrent_overlapping_creation_allows_only_one(db_engine: Engine) -> None:
    factory, _org_id, year_id, ctx = _seed_year(db_engine)
    attempts = 4
    barrier = Barrier(attempts)
    outcomes: list[str] = []
    errors: list[BaseException] = []

    def worker(index: int) -> None:
        session = factory()
        try:
            barrier.wait(timeout=20)
            periods.handle_create_period(
                session,
                ctx,
                fiscal_year_id=year_id,
                label=f"P{index}",
                start_date=date(2026, 1, 1),
                end_date=date(2026, 4, 1),
                period_type="custom",
            )
            outcomes.append("created")
        except FiscalOverlapError:
            outcomes.append("rejected")
        except BaseException as exc:
            errors.append(exc)
        finally:
            session.close()

    threads = [Thread(target=worker, args=(i,)) for i in range(attempts)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=45)

    assert not errors, errors
    assert outcomes.count("created") == 1

    verify = factory()
    try:
        rows = (
            verify.execute(select(FiscalPeriod.id).where(FiscalPeriod.fiscal_year_id == year_id))
            .scalars()
            .all()
        )
        assert len(rows) == 1
    finally:
        verify.close()


@pytest.mark.concurrency
@pytest.mark.db
def test_concurrent_close_produces_one_audit_event(db_engine: Engine) -> None:
    factory, org_id, year_id, ctx = _seed_year(db_engine)
    setup = factory()
    try:
        target = periods.handle_generate_periods(
            setup, ctx, fiscal_year_id=year_id, period_type="annual"
        )[0]
        period_id = target.id
    finally:
        setup.close()

    attempts = 5
    barrier = Barrier(attempts)
    errors: list[BaseException] = []

    def worker() -> None:
        session = factory()
        try:
            barrier.wait(timeout=20)
            periods.handle_close_period(session, ctx, period_id=period_id)
        except BaseException as exc:
            errors.append(exc)
        finally:
            session.close()

    threads = [Thread(target=worker) for _ in range(attempts)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=45)

    assert not errors, errors

    verify = factory()
    try:
        row = verify.get(FiscalPeriod, period_id)
        assert row is not None
        assert row.status == STATUS_CLOSED
        events = (
            verify.execute(
                select(AuditEvent.id).where(
                    AuditEvent.org_id == org_id, AuditEvent.action == FISCAL_PERIOD_CLOSED
                )
            )
            .scalars()
            .all()
        )
        assert len(events) == 1
    finally:
        verify.close()


@pytest.mark.concurrency
@pytest.mark.db
def test_locked_date_validation_serializes_with_close(db_engine: Engine) -> None:
    """FOR SHARE held by the validator blocks the closer's FOR UPDATE."""
    factory, org_id, year_id, ctx = _seed_year(db_engine)
    setup = factory()
    try:
        target = periods.handle_generate_periods(
            setup, ctx, fiscal_year_id=year_id, period_type="annual"
        )[0]
        period_id = target.id
    finally:
        setup.close()

    holding = Event()
    release = Event()
    order: list[tuple[str, float]] = []
    errors: list[BaseException] = []

    def validator() -> None:
        session = factory()
        try:
            window = policy.require_open_period(
                session, org_id=org_id, on_date=date(2026, 6, 1), lock=True
            )
            assert window.is_open
            holding.set()
            release.wait(timeout=20)
            session.commit()
            order.append(("validator_commit", time.monotonic()))
        except BaseException as exc:
            errors.append(exc)
        finally:
            session.close()

    def closer() -> None:
        session = factory()
        try:
            holding.wait(timeout=20)
            periods.handle_close_period(session, ctx, period_id=period_id)
            order.append(("close_commit", time.monotonic()))
        except BaseException as exc:
            errors.append(exc)
        finally:
            session.close()

    tv = Thread(target=validator)
    tc = Thread(target=closer)
    tv.start()
    holding.wait(timeout=20)
    tc.start()
    probe = factory()
    try:
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            waiting = probe.execute(
                text(
                    "SELECT count(*) FROM pg_stat_activity "
                    "WHERE usename = current_user AND pid <> pg_backend_pid() "
                    "AND wait_event_type = 'Lock'"
                )
            ).scalar_one()
            probe.rollback()
            if waiting:
                break
            time.sleep(0.05)
        else:
            raise AssertionError("closer did not wait for validator lock")
    finally:
        probe.close()
    release.set()
    tv.join(timeout=45)
    tc.join(timeout=45)

    assert not errors, errors
    stamps = dict(order)
    assert "validator_commit" in stamps
    assert "close_commit" in stamps
    assert stamps["close_commit"] >= stamps["validator_commit"]

    verify = factory()
    try:
        row = verify.get(FiscalPeriod, period_id)
        assert row is not None
        assert row.status == STATUS_CLOSED
    finally:
        verify.close()
