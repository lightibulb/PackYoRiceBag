"""P2.2 read models. The API layer never touches ORM classes (P0.2 D6)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal


@dataclass(frozen=True)
class ProductCategoryView:
    id: uuid.UUID
    code: str
    name: str
    parent_id: uuid.UUID | None
    status: str
    created_at: datetime
    updated_at: datetime
    deactivated_at: datetime | None


@dataclass(frozen=True)
class ProductView:
    id: uuid.UUID
    code: str
    name: str
    description: str | None
    product_type: str
    category_id: uuid.UUID | None
    brand_name: str | None
    barcode: str | None
    external_ref: str | None
    status: str
    created_at: datetime
    updated_at: datetime
    deactivated_at: datetime | None


@dataclass(frozen=True)
class ProductAttributeView:
    id: uuid.UUID
    code: str
    name: str
    value_type: str
    is_variant_defining: bool
    options: tuple[dict[str, str], ...] | None
    min_value: Decimal | None
    max_value: Decimal | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class ProductVariantView:
    id: uuid.UUID
    product_id: uuid.UUID
    code: str
    name: str | None
    combination_key: str
    is_active: bool
    created_at: datetime
    updated_at: datetime
    deactivated_at: datetime | None


@dataclass(frozen=True)
class VariantAttributeView:
    attribute_id: uuid.UUID
    attribute_code: str
    attribute_name: str
    value_type: str
    is_variant_defining: bool
    value_text: str | None
    value_decimal: Decimal | None
    value_integer: int | None
    value_boolean: bool | None
    value_enum: str | None


@dataclass(frozen=True)
class ProductDuplicateWarning:
    """Advisory only. Never blocks creation, never merges."""

    product_id: uuid.UUID
    name: str
    matched_on: str
