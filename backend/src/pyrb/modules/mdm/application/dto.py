"""mdm read models. The API layer never touches ORM classes (P0.2 D6)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class PartyView:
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


@dataclass(frozen=True)
class PartyRoleView:
    id: uuid.UUID
    role_code: str
    is_active: bool
    created_at: datetime
    deactivated_at: datetime | None
    reactivated_at: datetime | None


@dataclass(frozen=True)
class PartyContactView:
    id: uuid.UUID
    purpose: str
    contact_name: str | None
    phone: str | None
    email: str | None
    is_primary: bool
    is_active: bool
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class PartyAddressView:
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


@dataclass(frozen=True)
class DuplicateWarning:
    """Advisory only. Never blocks creation, never merges (P2.1 policy)."""

    party_id: uuid.UUID
    display_name: str
    matched_on: str  # 'display_name' | 'registration_number' | 'phone' | 'email'
