"""P2.2 edge schemas. Shape validation only; invariants live in product_rules.
Protected fields (status/is_active, organization_id, ids, actors, combination_key)
are ABSENT from request models: mass assignment is impossible by construction.
Update models use explicit-null semantics via model_fields_set.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, Field

ProductType = Literal["goods", "service"]
ProductStatusFilter = Literal["active", "inactive"]
ProductSortField = Literal["code", "name", "created_at"]
SortOrder = Literal["asc", "desc"]
ValueType = Literal["text", "decimal", "integer", "boolean", "enum"]


class OptionRequest(BaseModel):
    code: str = Field(min_length=1, max_length=40)
    label: str | None = Field(default=None, max_length=255)


class OptionResponse(BaseModel):
    code: str
    label: str


class CategoryCreateRequest(BaseModel):
    code: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=255)
    parent_id: uuid.UUID | None = None


class CategoryUpdateRequest(BaseModel):
    code: str | None = Field(default=None, min_length=1, max_length=40)
    name: str | None = Field(default=None, min_length=1, max_length=255)
    parent_id: uuid.UUID | None = None


class CategoryResponse(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    parent_id: uuid.UUID | None
    status: str
    created_at: datetime
    updated_at: datetime
    deactivated_at: datetime | None


class CategoryDetailResponse(BaseModel):
    category: CategoryResponse
    ancestors: list[CategoryResponse]


class AttributeCreateRequest(BaseModel):
    code: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=255)
    value_type: ValueType
    is_variant_defining: bool = False
    options: list[OptionRequest] | None = None
    min_value: Decimal | None = None
    max_value: Decimal | None = None


class AttributeUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    options: list[OptionRequest] | None = None
    min_value: Decimal | None = None
    max_value: Decimal | None = None


class AttributeResponse(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    value_type: str
    is_variant_defining: bool
    options: list[OptionResponse] | None
    min_value: Decimal | None
    max_value: Decimal | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class ProductCreateRequest(BaseModel):
    code: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=255)
    product_type: ProductType
    description: str | None = Field(default=None, max_length=2000)
    category_id: uuid.UUID | None = None
    brand_name: str | None = Field(default=None, max_length=255)
    barcode: str | None = Field(default=None, max_length=64)
    external_ref: str | None = Field(default=None, max_length=64)


class ProductUpdateRequest(BaseModel):
    code: str | None = Field(default=None, min_length=1, max_length=40)
    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=2000)
    category_id: uuid.UUID | None = None
    brand_name: str | None = Field(default=None, max_length=255)
    barcode: str | None = Field(default=None, max_length=64)
    external_ref: str | None = Field(default=None, max_length=64)


class ProductDuplicateWarningResponse(BaseModel):
    product_id: uuid.UUID
    name: str
    matched_on: str


class ProductResponse(BaseModel):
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


class ProductCreateResponse(BaseModel):
    product: ProductResponse
    duplicate_warnings: list[ProductDuplicateWarningResponse]


class VariantAttributeResponse(BaseModel):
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


class VariantResponse(BaseModel):
    id: uuid.UUID
    product_id: uuid.UUID
    code: str
    name: str | None
    combination_key: str
    is_active: bool
    created_at: datetime
    updated_at: datetime
    deactivated_at: datetime | None


class VariantDetailResponse(BaseModel):
    variant: VariantResponse
    attributes: list[VariantAttributeResponse]


class ProductDetailResponse(BaseModel):
    product: ProductResponse
    category: CategoryResponse | None


class VariantAssignmentRequest(BaseModel):
    attribute_id: uuid.UUID
    value: Any


class VariantCreateRequest(BaseModel):
    code: str = Field(min_length=1, max_length=64)
    name: str | None = Field(default=None, max_length=255)
    attributes: list[VariantAssignmentRequest] = Field(min_length=1)


class VariantUpdateRequest(BaseModel):
    code: str | None = Field(default=None, min_length=1, max_length=64)
    name: str | None = Field(default=None, max_length=255)
    attributes: list[VariantAssignmentRequest] | None = None
