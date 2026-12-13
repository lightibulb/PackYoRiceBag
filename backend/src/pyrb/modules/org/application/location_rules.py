"""Pure storage-location rules (P2.4). No ORM, no HTTP, no infrastructure.
Pinned by the org-location-rules-purity import-linter contract.

These helpers are module-local by necessity: org depends on iam only, so it
cannot reuse mdm's text normalizers (that would create an org -> mdm cycle).

BOUNDARIES: a storage location answers WHERE material physically is. It never
answers who owns it, whether it is reserved, damaged, available, valued, or
which production batch it belongs to (P0.1 D7). Capacity is deliberately absent
(P24-03): a capacity unit FK would create an org -> mdm module cycle.
"""

from __future__ import annotations

import re
from typing import Any, Final

from pyrb.modules.org.application.errors import (
    LocationInvalidError,
    LocationLeafParentError,
)

LOCATION_TYPE_ZONE: Final = "zone"
LOCATION_TYPE_AREA: Final = "area"
LOCATION_TYPE_SECTION: Final = "section"
LOCATION_TYPE_ROOM: Final = "room"
LOCATION_TYPE_RACK: Final = "rack"
LOCATION_TYPE_SHELF: Final = "shelf"
LOCATION_TYPE_BIN: Final = "bin"
LOCATION_TYPE_FLOOR: Final = "floor_location"
# Controlled catalogue. Extension = code change + new migration (TEXT+CHECK).
# 'other' is deliberately excluded: physical structure must be named.
LOCATION_TYPES: Final = frozenset(
    {
        LOCATION_TYPE_ZONE,
        LOCATION_TYPE_AREA,
        LOCATION_TYPE_SECTION,
        LOCATION_TYPE_ROOM,
        LOCATION_TYPE_RACK,
        LOCATION_TYPE_SHELF,
        LOCATION_TYPE_BIN,
        LOCATION_TYPE_FLOOR,
    }
)
# Leaf types hold material, not other locations (P24-07). DB trigger enforces.
LEAF_LOCATION_TYPES: Final = frozenset({LOCATION_TYPE_BIN, LOCATION_TYPE_FLOOR})

PURPOSE_STORAGE: Final = "storage"
PURPOSE_RECEIVING: Final = "receiving"
PURPOSE_DISPATCH: Final = "dispatch"
PURPOSE_STAGING: Final = "staging"
PURPOSE_QUALITY_HOLD: Final = "quality_hold"
PURPOSE_PRODUCTION_FEED: Final = "production_feed"
PURPOSE_PRODUCTION_OUTPUT: Final = "production_output"
PURPOSE_DAMAGED_GOODS: Final = "damaged_goods"
PURPOSE_OTHER: Final = "other"
# 'other' IS allowed for purpose: a soft operational label carrying no invariant.
LOCATION_PURPOSES: Final = frozenset(
    {
        PURPOSE_STORAGE,
        PURPOSE_RECEIVING,
        PURPOSE_DISPATCH,
        PURPOSE_STAGING,
        PURPOSE_QUALITY_HOLD,
        PURPOSE_PRODUCTION_FEED,
        PURPOSE_PRODUCTION_OUTPUT,
        PURPOSE_DAMAGED_GOODS,
        PURPOSE_OTHER,
    }
)

STATUS_ACTIVE: Final = "active"
STATUS_INACTIVE: Final = "inactive"
LOCATION_STATUSES: Final = frozenset({STATUS_ACTIVE, STATUS_INACTIVE})

MAX_ANCESTORS: Final = 7  # 8 levels including the node; matches the DB trigger
MAX_SUBTREE_NODES: Final = 500
MIN_FLOOR_LEVEL: Final = -20
MAX_FLOOR_LEVEL: Final = 200
MAX_CODE_LENGTH: Final = 64
MAX_NAME_LENGTH: Final = 255

_CODE = re.compile(r"^[A-Z0-9][A-Z0-9._/-]*$")


def normalize_code(value: Any) -> str:
    """Trim + uppercase. Codes are permanent labels; identity is the UUID."""
    if not isinstance(value, str):
        raise LocationInvalidError("code must be a string.")
    cleaned = value.strip().upper()
    if not cleaned or len(cleaned) > MAX_CODE_LENGTH or not _CODE.match(cleaned):
        raise LocationInvalidError(
            f"code must be 1-{MAX_CODE_LENGTH} characters of A-Z, 0-9, '.', '_', '/' or '-'."
        )
    return cleaned


def normalize_name(value: Any) -> str:
    """Trim and collapse internal whitespace; reject empty/whitespace-only."""
    if not isinstance(value, str):
        raise LocationInvalidError("name must be a string.")
    cleaned = " ".join(value.split())
    if not cleaned:
        raise LocationInvalidError("name must not be empty.")
    if len(cleaned) > MAX_NAME_LENGTH:
        raise LocationInvalidError(f"name exceeds {MAX_NAME_LENGTH} characters.")
    return cleaned


def require_location_type(value: Any) -> str:
    if value not in LOCATION_TYPES:
        raise LocationInvalidError("Unknown location_type.")
    return str(value)


def require_location_purpose(value: Any) -> str:
    if value not in LOCATION_PURPOSES:
        raise LocationInvalidError("Unknown purpose.")
    return str(value)


def require_parent_type_allowed(parent_type: str) -> None:
    if parent_type in LEAF_LOCATION_TYPES:
        raise LocationLeafParentError()


def validate_floor_level(value: Any) -> int | None:
    """Optional physical locator. bool is rejected BEFORE int (bool subclasses int)."""
    if value is None:
        return None
    if isinstance(value, bool):
        raise LocationInvalidError("floor_level must be an integer, not a boolean.")
    if not isinstance(value, int):
        raise LocationInvalidError("floor_level must be an integer or null.")
    if value < MIN_FLOOR_LEVEL or value > MAX_FLOOR_LEVEL:
        raise LocationInvalidError(
            f"floor_level must be between {MIN_FLOOR_LEVEL} and {MAX_FLOOR_LEVEL}."
        )
    return value
