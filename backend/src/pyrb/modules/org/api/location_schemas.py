"""P2.4 edge schemas. Protected fields (organization_id, warehouse_id on update,
parent_id on update, status, ids, actors) are ABSENT from request models, so mass
assignment is impossible by construction. Update models use explicit-null
semantics via model_fields_set. Warehouse CRUD is NOT duplicated here: P1.3
already exposes it.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

LocationType = Literal["zone", "area", "section", "room", "rack", "shelf", "bin", "floor_location"]
LocationPurpose = Literal[
    "storage",
    "receiving",
    "dispatch",
    "staging",
    "quality_hold",
    "production_feed",
    "production_output",
    "damaged_goods",
    "other",
]
StatusFilter = Literal["active", "inactive"]
SortField = Literal["code", "name", "created_at"]
SortOrder = Literal["asc", "desc"]


class LocationCreateRequest(BaseModel):
    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=255)
    location_type: LocationType
    purpose: LocationPurpose
    parent_id: uuid.UUID | None = None
    floor_level: int | None = Field(default=None, ge=-20, le=200)


class LocationUpdateRequest(BaseModel):
    code: str | None = Field(default=None, min_length=1, max_length=64)
    name: str | None = Field(default=None, min_length=1, max_length=255)
    purpose: LocationPurpose | None = None
    floor_level: int | None = Field(default=None, ge=-20, le=200)


class LocationReparentRequest(BaseModel):
    parent_id: uuid.UUID | None = None


class LocationResponse(BaseModel):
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


class LocationNodeResponse(BaseModel):
    location: LocationResponse
    depth: int
