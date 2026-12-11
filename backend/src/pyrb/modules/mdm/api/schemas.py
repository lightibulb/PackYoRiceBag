"""mdm edge schemas. Shape validation only; invariants live in application
rules. Protected fields (status, organization_id, ids, actors) are ABSENT
from request models: mass assignment is impossible by construction. Update
models use explicit-null semantics via model_fields_set (omitted = unchanged,
null/empty = clear where the field is optional)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

PartyType = Literal["individual", "organization"]
StatusFilter = Literal["active", "inactive"]
SortField = Literal["display_name", "created_at"]
SortOrder = Literal["asc", "desc"]


class PartyCreateRequest(BaseModel):
    party_type: PartyType
    display_name: str = Field(min_length=1, max_length=255)
    legal_name: str | None = Field(default=None, max_length=255)
    trading_name: str | None = Field(default=None, max_length=255)
    registration_number: str | None = Field(default=None, max_length=64)
    external_ref: str | None = Field(default=None, max_length=64)


class PartyUpdateRequest(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=255)
    legal_name: str | None = Field(default=None, max_length=255)
    trading_name: str | None = Field(default=None, max_length=255)
    registration_number: str | None = Field(default=None, max_length=64)
    external_ref: str | None = Field(default=None, max_length=64)


class DuplicateWarningResponse(BaseModel):
    party_id: uuid.UUID
    display_name: str
    matched_on: str


class PartyResponse(BaseModel):
    id: uuid.UUID
    party_type: str
    display_name: str
    legal_name: str | None
    trading_name: str | None
    registration_number: str | None
    external_ref: str | None
    status: str
    created_at: datetime
    updated_at: datetime
    deactivated_at: datetime | None


class PartyCreateResponse(BaseModel):
    party: PartyResponse
    duplicate_warnings: list[DuplicateWarningResponse]


class PartyRoleResponse(BaseModel):
    id: uuid.UUID
    role_code: str
    is_active: bool
    created_at: datetime
    deactivated_at: datetime | None
    reactivated_at: datetime | None


class PartyDetailResponse(BaseModel):
    party: PartyResponse
    roles: list[PartyRoleResponse]


class RoleAssignRequest(BaseModel):
    role_code: str = Field(min_length=1, max_length=32)


class PartyContactResponse(BaseModel):
    id: uuid.UUID
    purpose: str
    contact_name: str | None
    phone: str | None
    email: str | None
    is_primary: bool
    is_active: bool
    created_at: datetime
    updated_at: datetime


class ContactCreateRequest(BaseModel):
    purpose: str = Field(min_length=1, max_length=20)
    contact_name: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=32)
    email: str | None = Field(default=None, max_length=254)
    is_primary: bool = False


class ContactUpdateRequest(BaseModel):
    purpose: str | None = Field(default=None, min_length=1, max_length=20)
    contact_name: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=32)
    email: str | None = Field(default=None, max_length=254)
    is_primary: bool | None = None


class ContactCreateResponse(BaseModel):
    # F2: PartyContactResponse is defined ABOVE; no forward reference.
    contact: PartyContactResponse
    duplicate_warnings: list[DuplicateWarningResponse]


class PartyAddressResponse(BaseModel):
    id: uuid.UUID
    purpose: str
    address_line1: str
    address_line2: str | None
    locality: str | None
    district: str | None
    region: str | None
    postal_code: str | None
    country_code: str
    is_primary: bool
    is_active: bool
    created_at: datetime
    updated_at: datetime


class AddressCreateRequest(BaseModel):
    purpose: str = Field(min_length=1, max_length=20)
    address_line1: str = Field(min_length=1, max_length=255)
    address_line2: str | None = Field(default=None, max_length=255)
    locality: str | None = Field(default=None, max_length=120)
    district: str | None = Field(default=None, max_length=120)
    region: str | None = Field(default=None, max_length=120)
    postal_code: str | None = Field(default=None, max_length=16)
    country_code: str = Field(min_length=2, max_length=2)
    is_primary: bool = False


class AddressUpdateRequest(BaseModel):
    purpose: str | None = Field(default=None, min_length=1, max_length=20)
    address_line1: str | None = Field(default=None, min_length=1, max_length=255)
    address_line2: str | None = Field(default=None, max_length=255)
    locality: str | None = Field(default=None, max_length=120)
    district: str | None = Field(default=None, max_length=120)
    region: str | None = Field(default=None, max_length=120)
    postal_code: str | None = Field(default=None, max_length=16)
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    is_primary: bool | None = None
