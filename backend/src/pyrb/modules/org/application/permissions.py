"""Organizational permission codes (P1.3)."""

from __future__ import annotations

from typing import Final

ORGANIZATIONS_READ: Final = "org:organizations.read"
ORGANIZATIONS_UPDATE: Final = "org:organizations.update"
BRANCHES_READ: Final = "org:branches.read"
BRANCHES_CREATE: Final = "org:branches.create"
BRANCHES_UPDATE: Final = "org:branches.update"
BRANCHES_DEACTIVATE: Final = "org:branches.deactivate"
WAREHOUSES_READ: Final = "org:warehouses.read"
WAREHOUSES_CREATE: Final = "org:warehouses.create"
WAREHOUSES_UPDATE: Final = "org:warehouses.update"
WAREHOUSES_DEACTIVATE: Final = "org:warehouses.deactivate"

# Authoritative tuple. Descriptions MUST match migration 0008 literals; a contract
# test pins the code set so drift between code and migration fails CI.
PERMISSIONS: Final[tuple[tuple[str, str], ...]] = (
    (ORGANIZATIONS_READ, "View organization details."),
    (ORGANIZATIONS_UPDATE, "Update organization profile."),
    (BRANCHES_READ, "List and view branches."),
    (BRANCHES_CREATE, "Create a new branch."),
    (BRANCHES_UPDATE, "Update branch details."),
    (BRANCHES_DEACTIVATE, "Deactivate a branch."),
    (WAREHOUSES_READ, "List and view warehouses."),
    (WAREHOUSES_CREATE, "Create a new warehouse."),
    (WAREHOUSES_UPDATE, "Update warehouse details."),
    (WAREHOUSES_DEACTIVATE, "Deactivate a warehouse."),
)

# Platform-scoped provisioning capability (Batch E). The iam:platform. prefix makes
# is_platform_code() classify it correctly, matching the config precedent.
PLATFORM_ORGANIZATIONS_CREATE: Final = "iam:platform.organizations.create"

PLATFORM_PERMISSIONS: Final[tuple[tuple[str, str], ...]] = (
    (
        PLATFORM_ORGANIZATIONS_CREATE,
        "Provision a new organization with its initial administrator.",
    ),
)
