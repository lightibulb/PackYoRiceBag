"""P2.4 read models. The API layer never touches ORM classes (P0.2 D6).

P2R-F10 (Option B, additive): `status` remains the location's OWN stored status.
`effective_status` is DERIVED and is what future inventory must consult: a
location is usable only when it is active, its warehouse is active, and every
ancestor is active. Nothing is mutated to produce it, and P1.3 warehouse
deactivation semantics are unchanged.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class LocationView:
    id: uuid.UUID
    warehouse_id: uuid.UUID
    parent_id: uuid.UUID | None
    code: str
    name: str
    location_type: str
    purpose: str
    floor_level: int | None
    status: str
    effective_status: str
    created_at: datetime
    updated_at: datetime
    deactivated_at: datetime | None


@dataclass(frozen=True)
class LocationNodeView:
    """A location plus its depth relative to the requested subtree root."""

    location: LocationView
    depth: int
