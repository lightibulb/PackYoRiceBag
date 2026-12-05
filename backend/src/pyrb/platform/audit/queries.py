"""Read-only audit query service.

This module never writes. Audit-query access is intentionally NOT itself audited in
P1.4, which removes any recursion risk (documented policy, revisitible later).
Every query is bounded by org_id so one organization cannot read another's trail.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session as SASession

from pyrb.platform.audit.models import AuditEvent

DEFAULT_PAGE_SIZE = 50
MAX_PAGE_SIZE = 200


def list_events(
    session: SASession,
    *,
    org_id: uuid.UUID,
    action: str | None = None,
    category: str | None = None,
    actor_user_id: uuid.UUID | None = None,
    resource_type: str | None = None,
    resource_id: str | None = None,
    outcome: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    limit: int = DEFAULT_PAGE_SIZE,
    offset: int = 0,
) -> list[AuditEvent]:
    limit = min(max(1, limit), MAX_PAGE_SIZE)
    offset = max(0, offset)

    stmt = select(AuditEvent).where(AuditEvent.org_id == org_id)
    if action is not None:
        stmt = stmt.where(AuditEvent.action == action)
    if category is not None:
        stmt = stmt.where(AuditEvent.category == category)
    if actor_user_id is not None:
        stmt = stmt.where(AuditEvent.actor_user_id == actor_user_id)
    if resource_type is not None:
        stmt = stmt.where(AuditEvent.resource_type == resource_type)
    if resource_id is not None:
        stmt = stmt.where(AuditEvent.resource_id == resource_id)
    if outcome is not None:
        stmt = stmt.where(AuditEvent.outcome == outcome)
    if since is not None:
        stmt = stmt.where(AuditEvent.occurred_at >= since)
    if until is not None:
        stmt = stmt.where(AuditEvent.occurred_at <= until)

    stmt = (
        stmt.order_by(AuditEvent.occurred_at.desc(), AuditEvent.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(session.execute(stmt).scalars().all())


def get_event_in_org(
    session: SASession,
    event_id: uuid.UUID,
    org_id: uuid.UUID,
) -> AuditEvent | None:
    """Fetch one event only if it belongs to the requested organization."""
    stmt = select(AuditEvent).where(
        AuditEvent.id == event_id,
        AuditEvent.org_id == org_id,
    )
    return session.execute(stmt).scalar_one_or_none()
