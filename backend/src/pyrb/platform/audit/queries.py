"""Read-only audit query service.

Two deliberately separate scopes:

- organization queries are bounded by org_id and can NEVER see platform events;
- platform queries return ONLY events with org_id IS NULL and can NEVER see tenant
  events.

Neither path is a superset of the other, so a mistake in one cannot leak the other.
Authorization is enforced by the caller's dependency, not here.

Audit-query access is intentionally not itself audited in Phase 1 to avoid recursive
audit noise. If audit-read access must become traceable, that is a separate policy
decision, not a silent change here.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Select, select
from sqlalchemy.orm import Session as SASession

from pyrb.platform.audit.models import AuditEvent

DEFAULT_PAGE_SIZE = 50
MAX_PAGE_SIZE = 200


def _apply_filters(
    stmt: Select,
    *,
    action: str | None,
    category: str | None,
    actor_user_id: uuid.UUID | None,
    resource_type: str | None,
    resource_id: str | None,
    outcome: str | None,
    since: datetime | None,
    until: datetime | None,
    limit: int,
    offset: int,
) -> Select:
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
    return (
        stmt.order_by(AuditEvent.occurred_at.desc(), AuditEvent.id.desc())
        .limit(min(max(1, limit), MAX_PAGE_SIZE))
        .offset(max(0, offset))
    )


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
    """Organization-scoped audit trail only.

    This cannot return platform events because platform events have org_id NULL.
    """
    stmt = _apply_filters(
        select(AuditEvent).where(AuditEvent.org_id == org_id),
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
    return list(session.execute(stmt).scalars().all())


def get_event_in_org(
    session: SASession, event_id: uuid.UUID, org_id: uuid.UUID
) -> AuditEvent | None:
    return session.execute(
        select(AuditEvent).where(
            AuditEvent.id == event_id,
            AuditEvent.org_id == org_id,
        )
    ).scalar_one_or_none()


def list_platform_events(
    session: SASession,
    *,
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
    """Platform-wide audit trail only.

    Returns only events with no organization scope: login/logout, platform account
    lifecycle, platform grants, and platform configuration. Tenant events are excluded
    by construction.
    """
    stmt = _apply_filters(
        select(AuditEvent).where(AuditEvent.org_id.is_(None)),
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
    return list(session.execute(stmt).scalars().all())


def get_platform_event(session: SASession, event_id: uuid.UUID) -> AuditEvent | None:
    return session.execute(
        select(AuditEvent).where(
            AuditEvent.id == event_id,
            AuditEvent.org_id.is_(None),
        )
    ).scalar_one_or_none()
