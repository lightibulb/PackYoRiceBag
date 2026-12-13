"""P2.3 read models. API never touches ORM (P0.2 D6)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal


@dataclass(frozen=True)
class DimensionView:
    code: str
    canonical_unit_code: str


@dataclass(frozen=True)
class UnitView:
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


@dataclass(frozen=True)
class ConversionView:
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


@dataclass(frozen=True)
class ProductUnitView:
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


@dataclass(frozen=True)
class ProductConversionView:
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
