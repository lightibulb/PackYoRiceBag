# P1.4 append-only regression tests. Real PostgreSQL. Marker db.
from __future__ import annotations

import uuid

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import IntegrityError, ProgrammingError

from pyrb.platform.audit import catalogue
from pyrb.platform.audit.context import AuditActor, AuditEventSpec, AuditOrgContext
from pyrb.platform.audit.models import AuditEvent
from pyrb.platform.audit.service import AuditRecorder
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7


def _insert_event(db_engine: Engine, org_id: uuid.UUID) -> uuid.UUID:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        event = AuditRecorder(session).record(
            AuditEventSpec(
                action=catalogue.IAM_ROLE_GRANTED,
                category=catalogue.CATEGORY_ACCESS_CONTROL,
                outcome=catalogue.OUTCOME_SUCCESS,
                actor=AuditActor(type=catalogue.ACTOR_ANONYMOUS),
                org_context=AuditOrgContext(org_id=org_id),
            )
        )
        session.commit()
        return event.id
    finally:
        session.close()


@pytest.mark.db
def test_audit_event_update_is_blocked_by_database(db_engine: Engine) -> None:
    org_id = uuid7()
    event_id = _insert_event(db_engine, org_id)
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        with pytest.raises((IntegrityError, ProgrammingError)):
            session.execute(
                text("UPDATE audit.event SET action = :action WHERE id = :id"),
                {"action": "tampered", "id": event_id},
            )
            session.commit()
        session.rollback()
    finally:
        session.close()

    verify = factory()
    try:
        row = verify.get(AuditEvent, event_id)
        assert row is not None
        assert row.action == catalogue.IAM_ROLE_GRANTED
    finally:
        verify.close()


@pytest.mark.db
def test_audit_event_delete_is_blocked_by_database(db_engine: Engine) -> None:
    org_id = uuid7()
    event_id = _insert_event(db_engine, org_id)
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        with pytest.raises((IntegrityError, ProgrammingError)):
            session.execute(text("DELETE FROM audit.event WHERE id = :id"), {"id": event_id})
            session.commit()
        session.rollback()
    finally:
        session.close()

    verify = factory()
    try:
        assert verify.get(AuditEvent, event_id) is not None
    finally:
        verify.close()
