"""P2.4 storage-location permission codes. Seeded by migration 0028 (frozen
literals there). Organization-scoped only. Location types and purposes are NOT
authorization roles (ADR-019/020)."""

from __future__ import annotations

from typing import Final

LOCATIONS_READ: Final = "org:locations.read"
LOCATIONS_CREATE: Final = "org:locations.create"
LOCATIONS_UPDATE: Final = "org:locations.update"
LOCATIONS_REPARENT: Final = "org:locations.reparent"
LOCATIONS_DEACTIVATE: Final = "org:locations.deactivate"

# Descriptions MUST match migration 0028 (contract test pins both).
PERMISSIONS: Final[tuple[tuple[str, str], ...]] = (
    (LOCATIONS_READ, "List and view storage locations and their hierarchy."),
    (LOCATIONS_CREATE, "Create a storage location within a warehouse."),
    (LOCATIONS_UPDATE, "Update storage location metadata and reactivate a location."),
    (LOCATIONS_REPARENT, "Move a childless storage location under a different parent."),
    (LOCATIONS_DEACTIVATE, "Deactivate a storage location."),
)
