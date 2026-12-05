"""Authorized, read-only audit-event retrieval.

Lives in the iam module because platform cannot import iam authorization (dependency
direction). It imports platform.audit, which is permitted. Events are strictly scoped
to the caller's organization via AuthorizationContext.org_id. No update/delete path
exists: this is read-only by construction.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam.api.dependencies import require_permission
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.platform.audit import queries
from pyrb.platform.audit.models import AuditEvent
from pyrb.platform.audit.permissions import AUDIT_EVENTS_READ
from pyrb.platform.db import session_dependency

router = APIRouter(prefix="/api/v1/audit", tags=["audit"])

SessionDep = Annotated[SASession, Depends(session_dependency)]


class AuditEventResponse(BaseModel):
    id: uuid.UUID
    occurred_at: datetime
    persisted_at: datetime
    actor_type: str
    actor_user_id: uuid.UUID | None
    org_id: uuid.UUID | None
    branch_id: uuid.UUID | None
    warehouse_id: uuid.UUID | None
    category: str
    action: str
    resource_type: str | None
    resource_id: str | None
    outcome: str
    severity: str
    correlation_id: str | None
    metadata: dict | None


def _to_response(event: AuditEvent) -> AuditEventResponse:
    return AuditEventResponse(
        id=event.id,
        occurred_at=event.occurred_at,
        persisted_at=event.persisted_at,
        actor_type=event.actor_type,
        actor_user_id=event.actor_user_id,
        org_id=event.org_id,
        branch_id=event.branch_id,
        warehouse_id=event.warehouse_id,
        category=event.category,
        action=event.action,
        resource_type=event.resource_type,
        resource_id=event.resource_id,
        outcome=event.outcome,
        severity=event.severity,
        correlation_id=event.correlation_id,
        metadata=event.metadata_,
    )


@router.get("/events", response_model=list[AuditEventResponse])
def list_audit_events(
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(AUDIT_EVENTS_READ))],
    action: str | None = None,
    category: str | None = None,
    actor_user_id: uuid.UUID | None = None,
    resource_type: str | None = None,
    resource_id: str | None = None,
    outcome: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[AuditEventResponse]:
    events = queries.list_events(
        session,
        org_id=context.org_id,
        action=action,
        category=category,
        actor_user_id=actor_user_id,
        resource_type=resource_type,
        resource_id=resource_id,
        outcome=outcome,
        since=since,
        until=until,
        limit=limit,
        offset=offset,
    )
    return [_to_response(e) for e in events]
