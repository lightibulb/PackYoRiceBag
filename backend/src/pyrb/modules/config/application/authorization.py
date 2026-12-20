"""Configuration authorization policy (Batch F, D12 B3).

Two distinct authority paths, with NO INHERITANCE between them:

- Organization-scoped configuration (SCOPE_ORGANIZATION) is authorized by the
  organization context's ``config:organization.read`` / ``config:organization.update``.
  Organization context is never accepted for a branch-scoped operation.
- Branch-scoped configuration (SCOPE_BRANCH) requires a server-validated
  ``BranchContext``: active organization membership, an active branch assignment,
  and a branch-scoped grant for ``config:branch.read`` / ``config:branch.update``
  (resolved through ``iam.authorize_branch``). An organization-scoped grant of
  the branch capability does not satisfy it.

Platform (system) configuration uses ``PlatformContext`` only.
"""

from __future__ import annotations

import uuid

from sqlalchemy.orm import Session as SASession

from pyrb.modules.config.application import permissions as perms
from pyrb.modules.config.application.registry import (
    SCOPE_BRANCH,
    SCOPE_ORGANIZATION,
    SCOPE_SYSTEM,
)
from pyrb.modules.iam import (
    AuthorizationContext,
    AuthorizationDeniedError,
    BranchContext,
    PlatformContext,
    authorize_branch,
)

READ_BY_SCOPE = {
    SCOPE_ORGANIZATION: perms.ORG_CONFIG_READ,
}
WRITE_BY_SCOPE = {
    SCOPE_ORGANIZATION: perms.ORG_CONFIG_UPDATE,
}

ORG_READ_CAPABILITIES = frozenset(READ_BY_SCOPE.values())
ORG_WRITE_CAPABILITIES = frozenset(WRITE_BY_SCOPE.values())


def scope_for_branch(branch_id: uuid.UUID | None) -> str:
    return SCOPE_BRANCH if branch_id is not None else SCOPE_ORGANIZATION


def assert_read(context: AuthorizationContext, scope: str) -> None:
    """Organization-scope read gate. Branch scope is denied here (D12 B3)."""
    required = READ_BY_SCOPE.get(scope)
    if required is None or required not in context.permissions:
        raise AuthorizationDeniedError()


def assert_write(context: AuthorizationContext, scope: str) -> None:
    """Organization-scope write gate. Branch scope is denied here (D12 B3)."""
    required = WRITE_BY_SCOPE.get(scope)
    if required is None or required not in context.permissions:
        raise AuthorizationDeniedError()


def authorize_branch_read(
    session: SASession,
    context: AuthorizationContext,
    branch_id: uuid.UUID | None,
) -> BranchContext:
    """Resolve a verified branch read context from the database."""
    if branch_id is None:
        raise AuthorizationDeniedError()
    return authorize_branch(
        session,
        user_id=context.user_id,
        org_id=context.org_id,
        branch_id=branch_id,
        permission=perms.BRANCH_CONFIG_READ,
    )


def authorize_branch_write(
    session: SASession,
    context: AuthorizationContext,
    branch_id: uuid.UUID | None,
) -> BranchContext:
    """Resolve a verified branch write context from the database."""
    if branch_id is None:
        raise AuthorizationDeniedError()
    return authorize_branch(
        session,
        user_id=context.user_id,
        org_id=context.org_id,
        branch_id=branch_id,
        permission=perms.BRANCH_CONFIG_UPDATE,
    )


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
    "authorize_branch_read",
    "authorize_branch_write",
    "scope_for_branch",
]
