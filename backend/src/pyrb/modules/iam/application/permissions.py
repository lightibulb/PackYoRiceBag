"""IAM permission catalogue (ADR-019). Format: module:resource.action.

This module owns the identifiers; migration 0003 seeds them. Other modules register
their own permissions in their own migrations when they are implemented.

CATALOGUE is FROZEN at 17 codes for P1.2. Do not extend it; new modules define their
own permission constants and seed them via their own migrations (see org/permissions.py
and migration 0008 for the pattern).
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

BRANCHES_ASSIGN: Final = "iam:branches.assign"
BRANCHES_REVOKE: Final = "iam:branches.revoke"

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
    (USER_ROLES_GRANT, "Grant a role to a user."),
    (USER_ROLES_REVOKE, "Revoke a role from a user."),
    (PERMISSIONS_READ, "Read the permission catalogue."),
    (MEMBERSHIPS_READ, "List organization memberships."),
    (MEMBERSHIPS_GRANT, "Add a user to the organization."),
    (MEMBERSHIPS_REVOKE, "Remove a user from the organization."),
)

# Seeded by migration 0033. Kept SEPARATE from the frozen P1.2 CATALOGUE so
# migration 0003 replay stays deterministic (R6).
BRANCH_CATALOGUE: Final[tuple[tuple[str, str], ...]] = (
    (BRANCHES_ASSIGN, "Assign a user to a branch within the organization."),
    (BRANCHES_REVOKE, "Revoke a user's branch assignment."),
)

PLATFORM_PREFIX: Final = "iam:platform."
PLATFORM_USERS_DEACTIVATE: Final = "iam:platform.users.deactivate"
PLATFORM_USERS_ACTIVATE: Final = "iam:platform.users.activate"
PLATFORM_ROLES_REVOKE: Final = "iam:platform.roles.revoke"

PLATFORM_CATALOGUE: Final[tuple[tuple[str, str], ...]] = (
    (PLATFORM_USERS_DEACTIVATE, "Deactivate a global user account across every organization."),
    (PLATFORM_USERS_ACTIVATE, "Reactivate a global user account across every organization."),
)


# Seeded by migration 0015. Kept SEPARATE from PLATFORM_CATALOGUE so each tuple
# maps 1:1 to the migration that seeds it, preserving historical replay (R6).
PLATFORM_GRANT_CATALOGUE: Final[tuple[tuple[str, str], ...]] = (
    (PLATFORM_ROLES_REVOKE, "Revoke a platform role grant. Platform authority only."),
)


def is_platform_code(code: str) -> bool:
    """Platform capabilities are never organization-scoped (ADR-020)."""
    return code.startswith(PLATFORM_PREFIX)
