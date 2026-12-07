"""Audit permission identifiers.

AUDIT_EVENTS_READ is organization-scoped (migration 0010).
PLATFORM_AUDIT_EVENTS_READ is platform-scoped (migration 0017) and uses the
iam:platform. prefix so is_platform_code() classifies it correctly, exactly as
config does for its platform capabilities.
"""

from __future__ import annotations

from typing import Final

AUDIT_EVENTS_READ: Final = "audit:events.read"
PLATFORM_AUDIT_EVENTS_READ: Final = "iam:platform.audit.read"

PERMISSIONS: Final[tuple[tuple[str, str], ...]] = (
    (AUDIT_EVENTS_READ, "Read audit events for the actor's organization."),
)

PLATFORM_PERMISSIONS: Final[tuple[tuple[str, str], ...]] = (
    (
        PLATFORM_AUDIT_EVENTS_READ,
        "Read platform-wide audit events that carry no organization scope.",
    ),
)
