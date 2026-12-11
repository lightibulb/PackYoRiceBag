"""mdm permission codes. Seeded by migration 0025 (frozen literals there).
Organization-scoped only; business roles (customer/supplier/...) are NOT
authorization roles and never appear here (ADR-019/020)."""

from __future__ import annotations

from typing import Final

PARTIES_READ: Final = "mdm:parties.read"
PARTIES_CREATE: Final = "mdm:parties.create"
PARTIES_UPDATE: Final = "mdm:parties.update"
PARTIES_DEACTIVATE: Final = "mdm:parties.deactivate"
PARTY_ROLES_ASSIGN: Final = "mdm:party_roles.assign"
PARTY_ROLES_REVOKE: Final = "mdm:party_roles.revoke"
PARTY_CONTACTS_MANAGE: Final = "mdm:party_contacts.manage"
PARTY_ADDRESSES_MANAGE: Final = "mdm:party_addresses.manage"

# Descriptions MUST match migration 0025 (contract test pins both).
PERMISSIONS: Final[tuple[tuple[str, str], ...]] = (
    (PARTIES_READ, "List and view parties within an organization."),
    (PARTIES_CREATE, "Create a party record."),
    (PARTIES_UPDATE, "Update party identity fields and reactivate a party."),
    (PARTIES_DEACTIVATE, "Deactivate a party."),
    (PARTY_ROLES_ASSIGN, "Assign or reactivate a business role for a party."),
    (PARTY_ROLES_REVOKE, "Deactivate a party business role assignment."),
    (PARTY_CONTACTS_MANAGE, "Create and manage party contacts."),
    (PARTY_ADDRESSES_MANAGE, "Create and manage party addresses."),
)
