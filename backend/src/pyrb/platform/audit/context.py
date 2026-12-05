"""Audit event value objects. Pure; no persistence or framework imports."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class AuditActor:
    """Who or what performed the action. Never fabricated for background work."""

    type: str
    user_id: uuid.UUID | None = None
    display: str | None = None


@dataclass(frozen=True)
class AuditOrgContext:
    """Validated organizational context. Absent for global platform events."""

    org_id: uuid.UUID | None = None
    branch_id: uuid.UUID | None = None
    warehouse_id: uuid.UUID | None = None


@dataclass(frozen=True)
class AuditResource:
    type: str
    id: str | None = None


@dataclass(frozen=True)
class AuditRequestContext:
    request_id: str | None = None
    correlation_id: str | None = None
    source: str | None = None
    client_ip: str | None = None


@dataclass(frozen=True)
class AuditEventSpec:
    """A complete, validated description of one audit event."""

    action: str
    category: str
    outcome: str
    actor: AuditActor
    severity: str = "info"
    org_context: AuditOrgContext | None = None
    resource: AuditResource | None = None
    request_context: AuditRequestContext | None = None
    metadata: dict[str, Any] | None = None
