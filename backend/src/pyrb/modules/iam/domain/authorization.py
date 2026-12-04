"""Pure authorization policy (P0.2 D6: domain imports no SQLAlchemy or FastAPI)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from pyrb.modules.iam.domain.errors import EscalationDeniedError


@dataclass(frozen=True)
class AuthorizationContext:
    """Verified actor authority inside one organization. Never built from client claims."""

    user_id: uuid.UUID
    org_id: uuid.UUID
    permissions: frozenset[str]

    def has(self, permission: str) -> bool:
        return permission in self.permissions


def assert_no_escalation(context: AuthorizationContext, required: frozenset[str]) -> None:
    """A grantor may only confer authority they already hold in this organization."""
    if not required.issubset(context.permissions):
        raise EscalationDeniedError()
