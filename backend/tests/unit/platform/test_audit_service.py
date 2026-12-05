# Unit tests for audit event building. No database.
from __future__ import annotations

import uuid

from pyrb.platform.audit import catalogue
from pyrb.platform.audit.context import (
    AuditActor,
    AuditEventSpec,
    AuditOrgContext,
    AuditRequestContext,
    AuditResource,
)
from pyrb.platform.audit.service import _build_event


def test_build_event_maps_all_fields() -> None:
    user_id = uuid.uuid4()
    org_id = uuid.uuid4()
    spec = AuditEventSpec(
        action=catalogue.IAM_ROLE_GRANTED,
        category=catalogue.CATEGORY_ACCESS_CONTROL,
        outcome=catalogue.OUTCOME_SUCCESS,
        actor=AuditActor(type=catalogue.ACTOR_USER, user_id=user_id, display="Admin"),
        severity=catalogue.SEVERITY_INFO,
        org_context=AuditOrgContext(org_id=org_id),
        resource=AuditResource(type="role", id="role-123"),
        request_context=AuditRequestContext(
            request_id="req-1",
            correlation_id="corr-1",
            source="POST /api/v1/iam/roles",
            client_ip="10.0.0.1",
        ),
        metadata={"role_name": "manager"},
    )

    event = _build_event(spec)

    assert event.action == catalogue.IAM_ROLE_GRANTED
    assert event.category == catalogue.CATEGORY_ACCESS_CONTROL
    assert event.outcome == catalogue.OUTCOME_SUCCESS
    assert event.actor_type == catalogue.ACTOR_USER
    assert event.actor_user_id == user_id
    assert event.org_id == org_id
    assert event.resource_type == "role"
    assert event.resource_id == "role-123"
    assert event.request_id == "req-1"
    assert event.correlation_id == "corr-1"
    assert event.client_ip == "10.0.0.1"
    assert event.metadata_ == {"role_name": "manager"}
    assert event.schema_version == 1
    assert event.occurred_at is not None


def test_build_event_redacts_metadata() -> None:
    spec = AuditEventSpec(
        action=catalogue.AUTH_LOGIN_FAILED,
        category=catalogue.CATEGORY_AUTH,
        outcome=catalogue.OUTCOME_FAILED,
        actor=AuditActor(type=catalogue.ACTOR_ANONYMOUS),
        metadata={"login_identity": "alice@example.com", "password": "hunter2"},
    )
    event = _build_event(spec)
    assert event.metadata_ is not None
    assert event.metadata_["login_identity"] == "alice@example.com"
    assert event.metadata_["password"] == "[REDACTED]"


def test_build_event_allows_missing_org_for_platform_events() -> None:
    spec = AuditEventSpec(
        action=catalogue.IAM_USER_DEACTIVATED,
        category=catalogue.CATEGORY_ACCESS_CONTROL,
        outcome=catalogue.OUTCOME_SUCCESS,
        actor=AuditActor(type=catalogue.ACTOR_USER, user_id=uuid.uuid4()),
    )
    event = _build_event(spec)
    assert event.org_id is None
    assert event.branch_id is None
    assert event.warehouse_id is None
    assert event.metadata_ is None
