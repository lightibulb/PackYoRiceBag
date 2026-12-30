"""Audit recording service. Transactionally correct, append-only.

Two recording paths:
  - AuditRecorder.record: adds the event to the CALLER'S session so a successful
    mutation and its audit event commit or roll back together.
  - record_independent: writes a denied/failed event in its OWN transaction so a
    security event survives rollback of the rejected business operation.

Failure policy: critical mutations use the same-transaction path, so an audit
insert failure fails the whole operation closed. Denied-event recording is
best-effort; a persistence failure is logged operationally, never silently dropped.
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import Session as SASession
from sqlalchemy.orm import sessionmaker

from pyrb.platform.audit.catalogue import (
    ACTOR_SERVICE,
    ACTOR_USER,
    OUTCOME_SUCCESS,
    SEVERITY_INFO,
)
from pyrb.platform.audit.context import (
    AuditActor,
    AuditEventSpec,
    AuditOrgContext,
    AuditResource,
)
from pyrb.platform.audit.models import AuditEvent
from pyrb.platform.audit.redaction import bound_metadata
from pyrb.platform.ids import uuid7
from pyrb.platform.log import get_correlation_id

logger = logging.getLogger("pyrb.audit")

_SCHEMA_VERSION = 1


def _build_event(spec: AuditEventSpec) -> AuditEvent:
    now = datetime.now(UTC)

    request_id = None
    correlation_id = None
    source = None
    client_ip = None
    if spec.request_context is not None:
        request_id = spec.request_context.request_id
        correlation_id = spec.request_context.correlation_id
        source = spec.request_context.source
        client_ip = spec.request_context.client_ip
    if correlation_id is None:
        correlation_id = get_correlation_id()

    metadata = None
    if spec.metadata is not None:
        metadata = bound_metadata(spec.metadata)

    org_id = spec.org_context.org_id if spec.org_context else None
    branch_id = spec.org_context.branch_id if spec.org_context else None
    warehouse_id = spec.org_context.warehouse_id if spec.org_context else None

    resource_type = spec.resource.type if spec.resource else None
    resource_id = spec.resource.id if spec.resource else None

    return AuditEvent(
        id=uuid7(),
        occurred_at=now,
        actor_type=spec.actor.type,
        actor_user_id=spec.actor.user_id,
        actor_display=spec.actor.display,
        org_id=org_id,
        branch_id=branch_id,
        warehouse_id=warehouse_id,
        category=spec.category,
        action=spec.action,
        resource_type=resource_type,
        resource_id=resource_id,
        outcome=spec.outcome,
        severity=spec.severity,
        request_id=request_id,
        correlation_id=correlation_id,
        source=source,
        client_ip=client_ip,
        metadata_=metadata,
        schema_version=_SCHEMA_VERSION,
    )


def user_action_spec(
    *,
    action: str,
    category: str,
    user_id: uuid.UUID,
    org_id: uuid.UUID | None = None,
    branch_id: uuid.UUID | None = None,
    outcome: str = OUTCOME_SUCCESS,
    resource: AuditResource | None = None,
    metadata: dict | None = None,
    severity: str = SEVERITY_INFO,
) -> AuditEventSpec:
    """Convenience builder for the common case: an authenticated user acting
    within an organization. Actor attribution comes from trusted context only."""
    return AuditEventSpec(
        action=action,
        category=category,
        outcome=outcome,
        actor=AuditActor(type=ACTOR_USER, user_id=user_id),
        severity=severity,
        org_context=AuditOrgContext(org_id=org_id, branch_id=branch_id)
        if org_id is not None
        else None,
        resource=resource,
        metadata=metadata,
    )


def service_action_spec(
    *,
    action: str,
    category: str,
    service_name: str,
    org_id: uuid.UUID | None = None,
    outcome: str = OUTCOME_SUCCESS,
    resource: AuditResource | None = None,
    metadata: dict | None = None,
    severity: str = SEVERITY_INFO,
) -> AuditEventSpec:
    """Builder for trusted background/system jobs with service actor attribution."""
    return AuditEventSpec(
        action=action,
        category=category,
        outcome=outcome,
        actor=AuditActor(type=ACTOR_SERVICE, display=service_name),
        severity=severity,
        org_context=AuditOrgContext(org_id=org_id) if org_id is not None else None,
        resource=resource,
        metadata=metadata,
    )


class AuditRecorder:
    """Records audit events inside the caller's transaction.

    The recorder never commits. The command handler owns the transaction
    (P0.1 rule 22), so the audit event commits or rolls back with the operation.
    """

    def __init__(self, session: SASession) -> None:
        self._session = session

    def record(self, spec: AuditEventSpec) -> AuditEvent:
        """Stage the event in the caller's transaction without flushing.

        Flushing here would emit pending business INSERTs early, so a unique or
        check violation would surface OUTSIDE the command handler's error-translation
        boundary and escape as a raw IntegrityError. Staging only keeps every
        constraint decision at the single commit the command owns.
        """
        event = _build_event(spec)
        self._session.add(event)
        return event


def record_independent(session_factory: sessionmaker[SASession], spec: AuditEventSpec) -> bool:
    """Record a denied/failed event in an independent transaction.

    Returns True if persisted. A failure is logged, not raised, so recording a
    denial never masks the original denial response.
    """
    session = session_factory()
    try:
        event = _build_event(spec)
        session.add(event)
        session.commit()
        return True
    except Exception:
        session.rollback()
        logger.error("audit.independent_record_failed", extra={"action": spec.action})
        return False
    finally:
        session.close()
