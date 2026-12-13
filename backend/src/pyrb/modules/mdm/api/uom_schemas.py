"""P2.3 edge schemas. Protected fields (factor on system units, is_canonical,
is_system_defined, organization_id, ids, actors) are ABSENT from request
models. Decimal fields serialize as JSON strings via pydantic v2 (no float
round-trip). Conversion is GET-only: clients never supply factors."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

DimensionCode = Literal["mass", "length", "area", "volume", "count", "time"]


class DimensionResponse(BaseModel):
    code: str
    canonical_unit_code: str


class UnitCreateRequest(BaseModel):
    code: str = Field(min_length=1, max_length=20)
    name: str = Field(min_length=1, max_length=255)
    dimension_code: DimensionCode
    factor_to_canonical: Decimal
    symbol: str | None = Field(default=None, max_length=12)


class UnitUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    symbol: str | None = Field(default=None, max_length=12)


class UnitResponse(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    symbol: str | None
    dimension_code: str
    factor_to_canonical: Decimal
    is_canonical: bool
    is_system_defined: bool
    is_active: bool
    created_at: datetime
    updated_at: datetime
    deactivated_at: datetime | None


class ProvisionResponse(BaseModel):
    created_count: int
    units: list[UnitResponse]


class ConversionResponse(BaseModel):
    source_unit_id: uuid.UUID
    source_unit_code: str
    target_unit_id: uuid.UUID
    target_unit_code: str
    dimension_code: str
    quantity: Decimal
    factor_source: Decimal
    factor_target: Decimal
    result: Decimal
    canonical_result: Decimal
    result_rounded: bool
    canonical_rounded: bool
    scale: int
    rounding_mode: str


class ProductUnitAssignRequest(BaseModel):
    unit_id: uuid.UUID


class ProductUnitResponse(BaseModel):
    id: uuid.UUID
    product_id: uuid.UUID
    unit_id: uuid.UUID
    unit_code: str
    unit_name: str
    dimension_code: str
    factor_to_canonical: Decimal
    is_base: bool
    is_active: bool
    created_at: datetime
    updated_at: datetime


class ProductConversionCreateRequest(BaseModel):
    from_unit_id: uuid.UUID
    to_unit_id: uuid.UUID
    factor: Decimal


class ProductConversionResponse(BaseModel):
    id: uuid.UUID
    product_id: uuid.UUID
    from_unit_id: uuid.UUID
    from_unit_code: str
    to_unit_id: uuid.UUID
    to_unit_code: str
    factor: Decimal
    is_active: bool
    created_at: datetime
    updated_at: datetime
    deactivated_at: datetime | None
