# P1.4 transaction-consistency regression tests. Real PostgreSQL. Marker db.
from __future__ import annotations

import uuid

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.exc import IntegrityError

from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.audit import catalogue
from pyrb.platform.audit.context import AuditActor, AuditEventSpec, AuditOrgContext
from pyrb.platform.audit.models import AuditEvent
from pyrb.platform.audit.service import AuditRecorder, record_independent
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7


def _spec(
    *,
    org_id: uuid.UUID | None = None,
    action: str = catalogue.ORG_BRANCH_CREATED,
    category: str = catalogue.CATEGORY_ORGANIZATIONAL,
    outcome: str = catalogue.OUTCOME_SUCCESS,
) -> AuditEventSpec:
    return AuditEventSpec(
        action=action,
        category=category,
        outcome=outcome,
        actor=AuditActor(type=catalogue.ACTOR_ANONYMOUS),
        org_context=AuditOrgContext(org_id=org_id) if org_id is not None else None,
    )


@pytest.mark.db
def test_audit_event_commits_with_business_mutation(db_engine: Engine) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    org_id = uuid7()
    event_id = None
    try:
        org = Organization(id=org_id, code=f"tx-{uuid7()}", name="Transaction Org", status="active")
        session.add(org)
        event = AuditRecorder(session).record(_spec(org_id=org_id))
        event_id = event.id
        session.commit()
    finally:
        session.close()

    assert event_id is not None
    verify = factory()
    try:
        assert verify.get(Organization, org_id) is not None
        assert verify.get(AuditEvent, event_id) is not None
    finally:
        verify.close()


@pytest.mark.db
def test_business_rollback_removes_audit_event(db_engine: Engine) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    org_id = uuid7()
    event_id = None
    try:
        org = Organization(id=org_id, code=f"rb-{uuid7()}", name="Rollback Org", status="active")
        session.add(org)
        event = AuditRecorder(session).record(_spec(org_id=org_id))
        event_id = event.id
        session.rollback()
    finally:
        session.close()

    assert event_id is not None
    verify = factory()
    try:
        assert verify.get(Organization, org_id) is None
        assert verify.get(AuditEvent, event_id) is None
    finally:
        verify.close()


@pytest.mark.db
def test_invalid_audit_event_prevents_business_commit(db_engine: Engine) -> None:
    """Same-transaction path fails closed if audit persistence violates a constraint."""
    factory = create_session_factory(db_engine)
    session = factory()
    org_id = uuid7()
    try:
        org = Organization(
            id=org_id, code=f"inv-{uuid7()}", name="Invalid Audit Org", status="active"
        )
        session.add(org)
        bad_spec = AuditEventSpec(
            action=catalogue.ORG_BRANCH_CREATED,
            category="invalid_category",
            outcome=catalogue.OUTCOME_SUCCESS,
            actor=AuditActor(type=catalogue.ACTOR_ANONYMOUS),
            org_context=AuditOrgContext(org_id=org_id),
        )
        AuditRecorder(session).record(bad_spec)
        # The invariant is that the BUSINESS COMMIT fails closed. record() only
        # stages the event, so the violation surfaces at the transaction boundary.
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()
    finally:
        session.close()

    verify = factory()
    try:
        assert verify.get(Organization, org_id) is None
        rows = (
            verify.execute(select(AuditEvent.id).where(AuditEvent.org_id == org_id)).scalars().all()
        )
        assert rows == []
    finally:
        verify.close()


@pytest.mark.db
def test_denied_event_survives_business_rollback(db_engine: Engine) -> None:
    """Denied security events use an independent transaction."""
    factory = create_session_factory(db_engine)
    business_session = factory()
    business_org_id = uuid7()
    audit_org_id = uuid7()
    try:
        org = Organization(
            id=business_org_id, code=f"denied-{uuid7()}", name="Denied Org", status="active"
        )
        business_session.add(org)
        business_session.rollback()

        assert record_independent(
            factory,
            _spec(
                org_id=audit_org_id,
                action=catalogue.AUTH_LOGIN_FAILED,
                category=catalogue.CATEGORY_AUTH,
                outcome=catalogue.OUTCOME_DENIED,
            ),
        )
    finally:
        business_session.close()

    verify = factory()
    try:
        assert verify.get(Organization, business_org_id) is None
        rows = (
            verify.execute(
                select(AuditEvent.id).where(
                    AuditEvent.org_id == audit_org_id,
                    AuditEvent.action == catalogue.AUTH_LOGIN_FAILED,
                    AuditEvent.outcome == catalogue.OUTCOME_DENIED,
                )
            )
            .scalars()
            .all()
        )
        assert rows
    finally:
        verify.close()
