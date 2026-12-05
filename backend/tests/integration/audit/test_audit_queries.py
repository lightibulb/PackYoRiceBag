# P1.4 retrieval, tenant isolation, redaction, pagination, recursion tests. Marker db.
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import Engine, func, select

from pyrb.platform.audit import catalogue
from pyrb.platform.audit.context import (
    AuditActor,
    AuditEventSpec,
    AuditOrgContext,
    AuditResource,
)
from pyrb.platform.audit.models import AuditEvent
from pyrb.platform.audit.queries import get_event_in_org, list_events
from pyrb.platform.audit.service import AuditRecorder
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7


def _seed(
    db_engine: Engine,
    *,
    org_id: uuid.UUID,
    action: str,
    category: str = catalogue.CATEGORY_ORGANIZATIONAL,
    outcome: str = catalogue.OUTCOME_SUCCESS,
    resource_type: str | None = None,
    resource_id: str | None = None,
    metadata: dict | None = None,
) -> uuid.UUID:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        event = AuditRecorder(session).record(
            AuditEventSpec(
                action=action,
                category=category,
                outcome=outcome,
                actor=AuditActor(type=catalogue.ACTOR_ANONYMOUS),
                org_context=AuditOrgContext(org_id=org_id),
                resource=AuditResource(type=resource_type, id=resource_id)
                if resource_type is not None
                else None,
                metadata=metadata,
            )
        )
        session.commit()
        return event.id
    finally:
        session.close()


@pytest.mark.db
def test_org_a_cannot_list_org_b_events(db_engine: Engine) -> None:
    org_a = uuid7()
    org_b = uuid7()
    _seed(db_engine, org_id=org_a, action=catalogue.ORG_BRANCH_CREATED)
    _seed(db_engine, org_id=org_b, action=catalogue.ORG_WAREHOUSE_CREATED)

    factory = create_session_factory(db_engine)
    session = factory()
    try:
        events = list_events(session, org_id=org_a)
        assert len(events) == 1
        assert events[0].org_id == org_a
        assert events[0].action == catalogue.ORG_BRANCH_CREATED
    finally:
        session.close()


@pytest.mark.db
def test_get_event_in_org_blocks_cross_tenant_fetch(db_engine: Engine) -> None:
    org_a = uuid7()
    org_b = uuid7()
    event_id = _seed(db_engine, org_id=org_a, action=catalogue.ORG_BRANCH_CREATED)

    factory = create_session_factory(db_engine)
    session = factory()
    try:
        assert get_event_in_org(session, event_id, org_a) is not None
        assert get_event_in_org(session, event_id, org_b) is None
    finally:
        session.close()


@pytest.mark.db
def test_filters_by_action_category_outcome_and_resource(db_engine: Engine) -> None:
    org_id = uuid7()
    _seed(
        db_engine,
        org_id=org_id,
        action=catalogue.ORG_BRANCH_CREATED,
        category=catalogue.CATEGORY_ORGANIZATIONAL,
        outcome=catalogue.OUTCOME_SUCCESS,
        resource_type="branch",
        resource_id="branch-1",
    )
    _seed(
        db_engine,
        org_id=org_id,
        action=catalogue.AUTH_LOGIN_FAILED,
        category=catalogue.CATEGORY_AUTH,
        outcome=catalogue.OUTCOME_FAILED,
        resource_type="session",
        resource_id="session-1",
    )

    factory = create_session_factory(db_engine)
    session = factory()
    try:
        assert len(list_events(session, org_id=org_id, action=catalogue.AUTH_LOGIN_FAILED)) == 1
        assert (
            len(list_events(session, org_id=org_id, category=catalogue.CATEGORY_ORGANIZATIONAL))
            == 1
        )
        assert len(list_events(session, org_id=org_id, outcome=catalogue.OUTCOME_FAILED)) == 1
        res = list_events(session, org_id=org_id, resource_type="branch", resource_id="branch-1")
        assert len(res) == 1 and res[0].resource_id == "branch-1"
    finally:
        session.close()


@pytest.mark.db
def test_pagination_is_stable_and_non_overlapping(db_engine: Engine) -> None:
    org_id = uuid7()
    for i in range(5):
        _seed(db_engine, org_id=org_id, action=f"org.test.pagination.{i}")

    factory = create_session_factory(db_engine)
    session = factory()
    try:
        p1 = list_events(session, org_id=org_id, limit=2, offset=0)
        p2 = list_events(session, org_id=org_id, limit=2, offset=2)
        p3 = list_events(session, org_id=org_id, limit=2, offset=4)
        assert (len(p1), len(p2), len(p3)) == (2, 2, 1)
        ids = [e.id for e in p1 + p2 + p3]
        assert len(ids) == 5 and len(set(ids)) == 5
        assert [e.id for e in list_events(session, org_id=org_id, limit=2, offset=0)] == [
            e.id for e in p1
        ]
    finally:
        session.close()


@pytest.mark.db
def test_date_filters_use_occurred_at(db_engine: Engine) -> None:
    org_id = uuid7()
    _seed(db_engine, org_id=org_id, action=catalogue.ORG_BRANCH_CREATED)

    factory = create_session_factory(db_engine)
    session = factory()
    try:
        future = datetime.now(UTC) + timedelta(days=1)
        past = datetime.now(UTC) - timedelta(days=1)
        assert list_events(session, org_id=org_id, since=past, until=future)
        assert list_events(session, org_id=org_id, since=future) == []
        assert list_events(session, org_id=org_id, until=past) == []
    finally:
        session.close()


@pytest.mark.db
def test_audit_query_does_not_create_recursive_events(db_engine: Engine) -> None:
    org_id = uuid7()
    _seed(db_engine, org_id=org_id, action=catalogue.ORG_BRANCH_CREATED)

    factory = create_session_factory(db_engine)
    session = factory()
    try:
        before = session.execute(
            select(func.count()).select_from(AuditEvent).where(AuditEvent.org_id == org_id)
        ).scalar_one()
        list_events(session, org_id=org_id)
        list_events(session, org_id=org_id, action=catalogue.ORG_BRANCH_CREATED)
        after = session.execute(
            select(func.count()).select_from(AuditEvent).where(AuditEvent.org_id == org_id)
        ).scalar_one()
        assert before == after == 1
    finally:
        session.close()


@pytest.mark.db
def test_stored_metadata_is_redacted_before_persistence(db_engine: Engine) -> None:
    org_id = uuid7()
    _seed(
        db_engine,
        org_id=org_id,
        action=catalogue.AUTH_LOGIN_FAILED,
        category=catalogue.CATEGORY_AUTH,
        outcome=catalogue.OUTCOME_FAILED,
        metadata={"login_identity": "alice@example.com", "password": "hunter2"},
    )

    factory = create_session_factory(db_engine)
    session = factory()
    try:
        events = list_events(session, org_id=org_id)
        assert len(events) == 1
        assert events[0].metadata_ is not None
        assert events[0].metadata_["login_identity"] == "alice@example.com"
        assert events[0].metadata_["password"] == "[REDACTED]"
    finally:
        session.close()
