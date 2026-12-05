# P1.4 concurrent independent audit event persistence. Markers concurrency, db.
from __future__ import annotations

import uuid
from threading import Barrier, Thread

import pytest
from sqlalchemy import Engine, func, select

from pyrb.platform.audit import catalogue
from pyrb.platform.audit.context import AuditActor, AuditEventSpec, AuditOrgContext
from pyrb.platform.audit.models import AuditEvent
from pyrb.platform.audit.service import record_independent
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7


def _spec(org_id: uuid.UUID) -> AuditEventSpec:
    return AuditEventSpec(
        action=catalogue.AUTH_LOGIN_FAILED,
        category=catalogue.CATEGORY_AUTH,
        outcome=catalogue.OUTCOME_DENIED,
        actor=AuditActor(type=catalogue.ACTOR_ANONYMOUS),
        org_context=AuditOrgContext(org_id=org_id),
    )


@pytest.mark.concurrency
@pytest.mark.db
def test_concurrent_independent_audit_events_all_persist(db_engine: Engine) -> None:
    factory = create_session_factory(db_engine)
    org_id = uuid7()
    attempts = 5
    barrier = Barrier(attempts)
    errors: list[BaseException] = []

    def worker() -> None:
        try:
            barrier.wait(timeout=20)
            if not record_independent(factory, _spec(org_id)):
                errors.append(RuntimeError("independent audit record returned False"))
        except BaseException as exc:
            errors.append(exc)

    threads = [Thread(target=worker) for _ in range(attempts)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=45)

    assert not errors, errors

    session = factory()
    try:
        count = session.execute(
            select(func.count())
            .select_from(AuditEvent)
            .where(
                AuditEvent.org_id == org_id,
                AuditEvent.action == catalogue.AUTH_LOGIN_FAILED,
                AuditEvent.outcome == catalogue.OUTCOME_DENIED,
            )
        ).scalar_one()
        assert count == attempts
    finally:
        session.close()
