"""Configuration authorization policy (Batch F).

One source of truth shared by the HTTP edge and the application layer, so a route
and its command can never demand different capabilities (finding F1) and a
registered capability can never be decorative (finding F2).

NO INHERITANCE: organization capabilities do not confer branch capabilities.
This is explicit and deny-by-default, consistent with ADR-025, which defers
branch-scoped grants and forbids invented inheritance semantics.
"""

from __future__ import annotations

import uuid

from pyrb.modules.config.application import permissions as perms
from pyrb.modules.config.application.registry import (
    SCOPE_BRANCH,
    SCOPE_ORGANIZATION,
    SCOPE_SYSTEM,
)
from pyrb.modules.iam.domain.authorization import PlatformContext
from pyrb.modules.iam.domain.errors import AuthorizationDeniedError

READ_BY_SCOPE = {
    SCOPE_ORGANIZATION: perms.ORG_CONFIG_READ,
    SCOPE_BRANCH: perms.BRANCH_CONFIG_READ,
}
WRITE_BY_SCOPE = {
    SCOPE_ORGANIZATION: perms.ORG_CONFIG_UPDATE,
    SCOPE_BRANCH: perms.BRANCH_CONFIG_UPDATE,
}

ORG_READ_CAPABILITIES = frozenset(READ_BY_SCOPE.values())
ORG_WRITE_CAPABILITIES = frozenset(WRITE_BY_SCOPE.values())


def scope_for_branch(branch_id: uuid.UUID | None) -> str:
    return SCOPE_BRANCH if branch_id is not None else SCOPE_ORGANIZATION


def assert_read(context: object, scope: str) -> None:
    required = READ_BY_SCOPE.get(scope)
    if required is None or required not in getattr(context, "permissions", frozenset()):
        raise AuthorizationDeniedError()


def assert_write(context: object, scope: str) -> None:
    required = WRITE_BY_SCOPE.get(scope)
    if required is None or required not in getattr(context, "permissions", frozenset()):
        raise AuthorizationDeniedError()


def assert_platform_read(context: PlatformContext) -> None:
    if not context.has(perms.PLATFORM_SYSTEM_CONFIG_READ):
        raise AuthorizationDeniedError()


def assert_platform_write(context: PlatformContext) -> None:
    if not context.has(perms.PLATFORM_SYSTEM_CONFIG_UPDATE):
        raise AuthorizationDeniedError()


__all__ = [
    "ORG_READ_CAPABILITIES",
    "ORG_WRITE_CAPABILITIES",
    "READ_BY_SCOPE",
    "SCOPE_SYSTEM",
    "WRITE_BY_SCOPE",
    "assert_platform_read",
    "assert_platform_write",
    "assert_read",
    "assert_write",
    "scope_for_branch",
]
