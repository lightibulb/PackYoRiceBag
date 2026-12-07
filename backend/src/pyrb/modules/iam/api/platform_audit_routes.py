"""Platform-wide audit HTTP edge.

Separated from organization audit routes so the two scopes cannot accidentally become
supersets of each other. This route requires a platform capability and returns only
events with no organization scope.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam.api.dependencies import require_platform_permission
from pyrb.modules.iam.domain.authorization import PlatformContext
from pyrb.platform.audit import queries
from pyrb.platform.audit.models import AuditEvent
from pyrb.platform.audit.permissions import PLATFORM_AUDIT_EVENTS_READ
from pyrb.platform.db import session_dependency

router = APIRouter(prefix="/api/v1/audit", tags=["audit"])

SessionDep = Annotated[SASession, Depends(session_dependency)]


class AuditEventResponse(dict):
    """Small response projection.

    Avoids exposing ORM objects directly while keeping the route thin.
    """


def _to_response(event: AuditEvent) -> AuditEventResponse:
    return AuditEventResponse(
        {
            "id": str(event.id),
            "occurred_at": event.occurred_at.isoformat(),
            "persisted_at": event.persisted_at.isoformat(),
            "actor_type": event.actor_type,
            "actor_user_id": str(event.actor_user_id) if event.actor_user_id else None,
            "actor_display": event.actor_display,
            "org_id": str(event.org_id) if event.org_id else None,
            "branch_id": str(event.branch_id) if event.branch_id else None,
            "warehouse_id": str(event.warehouse_id) if event.warehouse_id else None,
            "category": event.category,
            "action": event.action,
            "resource_type": event.resource_type,
            "resource_id": event.resource_id,
            "outcome": event.outcome,
            "severity": event.severity,
            "request_id": event.request_id,
            "correlation_id": event.correlation_id,
            "source": event.source,
            "client_ip": event.client_ip,
            "metadata": event.metadata_,
            "schema_version": event.schema_version,
        }
    )


@router.get("/platform/events", response_model=list[AuditEventResponse])
def list_platform_audit_events(
    session: SessionDep,
    context: Annotated[
        PlatformContext,
        Depends(require_platform_permission(PLATFORM_AUDIT_EVENTS_READ)),
    ],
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
    events = queries.list_platform_events(
        session,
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
    return [_to_response(event) for event in events]


@router.get("/platform/events/{event_id}", response_model=AuditEventResponse)
def get_platform_audit_event(
    event_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        PlatformContext,
        Depends(require_platform_permission(PLATFORM_AUDIT_EVENTS_READ)),
    ],
) -> AuditEventResponse:
    event = queries.get_platform_event(session, event_id)
    if event is None:
        from pyrb.platform.errors import NotFoundError

        raise NotFoundError()
    return _to_response(event)
