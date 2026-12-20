"""Pure authorization policy (P0.2 D6: domain imports no SQLAlchemy or FastAPI)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from pyrb.modules.iam.domain.errors import (
    EscalationDeniedError,
    PlatformAuthorityRequiredError,
)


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


@dataclass(frozen=True)
class PlatformContext:
    """Verified GLOBAL authority. Never carries an organization (ADR-020)."""

    user_id: uuid.UUID
    permissions: frozenset[str]

    def has(self, permission: str) -> bool:
        return permission in self.permissions


def assert_platform_capability(context: PlatformContext, permission: str) -> None:
    """Deny by default. Organization authority can never satisfy this."""
    if not context.has(permission):
        raise PlatformAuthorityRequiredError()


@dataclass(frozen=True)
class BranchContext:
    """Verified actor authority within one branch of one organization.

    Built server-side from the session and the user's verified branch assignment.
    Never built from client claims. Organization scope plus verified branch scope.
    """

    user_id: uuid.UUID
    org_id: uuid.UUID
    branch_id: uuid.UUID
    permissions: frozenset[str]

    def has(self, permission: str) -> bool:
        return permission in self.permissions
