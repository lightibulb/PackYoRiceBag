"""IAM permission catalogue (ADR-019). Format: module:resource.action.

This module owns the identifiers; migration 0003 seeds them. Other modules register
their own permissions in their own migrations when they are implemented.
"""

from __future__ import annotations

from typing import Final

USERS_READ: Final = "iam:users.read"
USERS_CREATE: Final = "iam:users.create"
USERS_UPDATE: Final = "iam:users.update"
USERS_DEACTIVATE: Final = "iam:users.deactivate"
USERS_ACTIVATE: Final = "iam:users.activate"

ROLES_READ: Final = "iam:roles.read"
ROLES_CREATE: Final = "iam:roles.create"
ROLES_UPDATE: Final = "iam:roles.update"
ROLES_DEACTIVATE: Final = "iam:roles.deactivate"
ROLE_PERMISSIONS_ASSIGN: Final = "iam:roles.permissions.assign"
ROLE_PERMISSIONS_REVOKE: Final = "iam:roles.permissions.revoke"

USER_ROLES_GRANT: Final = "iam:users.roles.grant"
USER_ROLES_REVOKE: Final = "iam:users.roles.revoke"

PERMISSIONS_READ: Final = "iam:permissions.read"

MEMBERSHIPS_READ: Final = "iam:memberships.read"
MEMBERSHIPS_GRANT: Final = "iam:memberships.grant"
MEMBERSHIPS_REVOKE: Final = "iam:memberships.revoke"

PLATFORM_PREFIX: Final = "iam:platform."
PLATFORM_USERS_DEACTIVATE: Final = "iam:platform.users.deactivate"
PLATFORM_USERS_ACTIVATE: Final = "iam:platform.users.activate"

# CATALOGUE is the FROZEN P1.2 set seeded by merged migration 0003.
# Never append to it: 0003 iterates it, so appending changes historical replay.
CATALOGUE: Final[tuple[tuple[str, str], ...]] = (
    (USERS_READ, "List and view users within an organization."),
    (USERS_CREATE, "Create a user record."),
    (USERS_UPDATE, "Update permitted user profile fields."),
    (USERS_DEACTIVATE, "Deactivate a user account."),
    (USERS_ACTIVATE, "Reactivate a deactivated user account."),
    (ROLES_READ, "List and view roles visible to the organization."),
    (ROLES_CREATE, "Create a custom organization role."),
    (ROLES_UPDATE, "Update a custom organization role."),
    (ROLES_DEACTIVATE, "Deactivate a custom organization role."),
    (ROLE_PERMISSIONS_ASSIGN, "Attach permissions to a role."),
    (ROLE_PERMISSIONS_REVOKE, "Remove permissions from a role."),
    (USER_ROLES_GRANT, "Grant a role to an organization membership."),
    (USER_ROLES_REVOKE, "Revoke a role from an organization membership."),
    (PERMISSIONS_READ, "Read the permission catalogue."),
    (MEMBERSHIPS_READ, "List organization memberships."),
    (MEMBERSHIPS_GRANT, "Add a user to the organization."),
    (MEMBERSHIPS_REVOKE, "Deactivate an organization membership."),
)


# Seeded only by migration 0004 (ADR-020).
PLATFORM_CATALOGUE: Final[tuple[tuple[str, str], ...]] = (
    (PLATFORM_USERS_DEACTIVATE, "Deactivate a global user account across every organization."),
    (PLATFORM_USERS_ACTIVATE, "Reactivate a global user account across every organization."),
)


def is_platform_code(code: str) -> bool:
    """Platform capabilities are never organization-scoped (ADR-020)."""
    return code.startswith(PLATFORM_PREFIX)
