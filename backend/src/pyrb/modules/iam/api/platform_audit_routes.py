"""Platform-wide audit HTTP edge.

Separated from the organization audit routes so the two scopes cannot accidentally
become supersets of each other. This route requires a platform capability and returns
only events with no organization scope.

Response models are real Pydantic BaseModels. A dict subclass is NOT a valid
response_model: FastAPI validates it at route-registration time, which breaks app
creation for every integration test. (This was a regression I introduced and am
correcting here rather than dodging again.)
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam.api.dependencies import require_platform_permission
from pyrb.modules.iam.domain.authorization import PlatformContext
from pyrb.platform.audit import queries
from pyrb.platform.audit.models import AuditEvent
from pyrb.platform.audit.permissions import PLATFORM_AUDIT_EVENTS_READ
from pyrb.platform.db import session_dependency
from pyrb.platform.errors import NotFoundError

router = APIRouter(prefix="/api/v1/audit", tags=["audit"])

SessionDep = Annotated[SASession, Depends(session_dependency)]


class PlatformAuditEventResponse(BaseModel):
    """Typed projection of a platform-wide audit event. No ORM object escapes."""

    id: uuid.UUID
    occurred_at: datetime
    persisted_at: datetime
    actor_type: str
    actor_user_id: uuid.UUID | None
    actor_display: str | None
    org_id: uuid.UUID | None
    branch_id: uuid.UUID | None
    warehouse_id: uuid.UUID | None
    category: str
    action: str
    resource_type: str | None
    resource_id: str | None
    outcome: str
    severity: str
    request_id: str | None
    correlation_id: str | None
    source: str | None
    client_ip: str | None
    metadata: dict[str, Any] | None
    schema_version: int


def _to_response(event: AuditEvent) -> PlatformAuditEventResponse:
    return PlatformAuditEventResponse(
        id=event.id,
        occurred_at=event.occurred_at,
        persisted_at=event.persisted_at,
        actor_type=event.actor_type,
        actor_user_id=event.actor_user_id,
        actor_display=event.actor_display,
        org_id=event.org_id,
        branch_id=event.branch_id,
        warehouse_id=event.warehouse_id,
        category=event.category,
        action=event.action,
        resource_type=event.resource_type,
        resource_id=event.resource_id,
        outcome=event.outcome,
        severity=event.severity,
        request_id=event.request_id,
        correlation_id=event.correlation_id,
        source=event.source,
        client_ip=event.client_ip,
        metadata=event.metadata_,
        schema_version=event.schema_version,
    )


@router.get(
    "/platform/events",
    response_model=list[PlatformAuditEventResponse],
)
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
) -> list[PlatformAuditEventResponse]:
    """Platform-wide trail. Returns only events with no organization scope.

    An organization administrator cannot reach this route: the capability is resolved
    exclusively from platform roles (ADR-020 / ADR-024).
    """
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


@router.get(
    "/platform/events/{event_id}",
    response_model=PlatformAuditEventResponse,
)
def get_platform_audit_event(
    event_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        PlatformContext,
        Depends(require_platform_permission(PLATFORM_AUDIT_EVENTS_READ)),
    ],
) -> PlatformAuditEventResponse:
    event = queries.get_platform_event(session, event_id)
    if event is None:
        raise NotFoundError()
    return _to_response(event)
