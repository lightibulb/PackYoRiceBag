"""Audit-related permission identifiers (P1.4).

Seeded by migration 0010. Lives in platform/audit so the read API and any future
platform-wide tooling share one source of truth.
"""

from __future__ import annotations

from typing import Final

AUDIT_EVENTS_READ: Final = "audit:events.read"

# Descriptions MUST match migration 0010.
PERMISSIONS: Final[tuple[tuple[str, str], ...]] = (
    (AUDIT_EVENTS_READ, "Read audit events for the actor's organization."),
)
