"""Batch D2: platform and organization audit trails are mutually invisible.

Real PostgreSQL. Marker db.
"""

from __future__ import annotations

import pytest
from sqlalchemy import Engine

from pyrb.platform.audit import catalogue
from pyrb.platform.audit.context import AuditActor, AuditEventSpec, AuditOrgContext
from pyrb.platform.audit.queries import (
    get_event_in_org,
    get_platform_event,
    list_events,
    list_platform_events,
)
from pyrb.platform.audit.service import AuditRecorder
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7


def _seed(engine: Engine, org_id=None, action: str = catalogue.AUTH_LOGOUT):
    factory = create_session_factory(engine)
    session = factory()
    try:
        event = AuditRecorder(session).record(
            AuditEventSpec(
                action=action,
                category=catalogue.CATEGORY_AUTH,
                outcome=catalogue.OUTCOME_SUCCESS,
                actor=AuditActor(type=catalogue.ACTOR_ANONYMOUS),
                org_context=AuditOrgContext(org_id=org_id) if org_id is not None else None,
            )
        )
        session.commit()
        return event.id
    finally:
        session.close()


@pytest.mark.db
def test_platform_events_are_reachable_and_tenant_events_are_not(db_engine: Engine) -> None:
    org_id = uuid7()
    platform_id = _seed(db_engine, None, catalogue.AUTH_LOGOUT)
    tenant_id = _seed(db_engine, org_id, catalogue.AUTH_LOGOUT)

    factory = create_session_factory(db_engine)
    session = factory()
    try:
        platform_ids = {event.id for event in list_platform_events(session)}
        assert platform_id in platform_ids
        assert tenant_id not in platform_ids

        tenant_ids = {event.id for event in list_events(session, org_id=org_id)}
        assert tenant_id in tenant_ids
        assert platform_id not in tenant_ids

        assert get_platform_event(session, platform_id) is not None
        assert get_platform_event(session, tenant_id) is None

        assert get_event_in_org(session, tenant_id, org_id) is not None
        assert get_event_in_org(session, platform_id, org_id) is None
    finally:
        session.close()
