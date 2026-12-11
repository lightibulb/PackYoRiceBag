"""Pure party rules (P2.1). No SQLAlchemy, no FastAPI, no infrastructure:
unit-testable without PostgreSQL. Pinned by the mdm-rules-purity contract.

Validation honesty (config/validators.py precedent):
- Phone: E.164-SHAPED after separator removal. No country assumed; no
  libphonenumber dependency.
- Email: pragmatic structural check, NOT full RFC 5322.
- Country: ISO-3166-1 alpha-2 FORMAT only; registry membership NOT claimed.
"""

from __future__ import annotations

import re
from typing import Any, Final

from pyrb.modules.mdm.application.errors import (
    AddressInvalidError,
    ContactInvalidError,
    PartyInvalidError,
    RoleInvalidError,
)
from pyrb.platform.errors import AppError

PARTY_TYPE_INDIVIDUAL: Final = "individual"
PARTY_TYPE_ORGANIZATION: Final = "organization"
PARTY_TYPES: Final = frozenset({PARTY_TYPE_INDIVIDUAL, PARTY_TYPE_ORGANIZATION})

STATUS_ACTIVE: Final = "active"
STATUS_INACTIVE: Final = "inactive"
PARTY_STATUSES: Final = frozenset({STATUS_ACTIVE, STATUS_INACTIVE})

ROLE_CUSTOMER: Final = "customer"
ROLE_SUPPLIER: Final = "supplier"
ROLE_FARMER: Final = "farmer"
ROLE_BROKER: Final = "broker"  # covers arthi
ROLE_TRANSPORTER: Final = "transporter"
ROLE_SERVICE_PROVIDER: Final = "service_provider"
# Frozen catalogue. Extension = code change + new migration (TEXT+CHECK, P0.3
# D4). 'other' is deliberately excluded: no free-form escape hatch.
ROLE_CODES: Final = frozenset(
    {
        ROLE_CUSTOMER,
        ROLE_SUPPLIER,
        ROLE_FARMER,
        ROLE_BROKER,
        ROLE_TRANSPORTER,
        ROLE_SERVICE_PROVIDER,
    }
)

CONTACT_PURPOSES: Final = frozenset({"general", "billing", "sales", "procurement", "logistics"})
ADDRESS_PURPOSES: Final = frozenset({"registered", "residential", "mailing", "delivery"})

_PHONE = re.compile(r"^\+?[0-9]{6,15}$")
_EMAIL = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
_COUNTRY = re.compile(r"^[A-Z]{2}$")
_PHONE_SEPARATORS = str.maketrans("", "", " ()-.")


def normalize_required_text(
    value: Any,
    *,
    field: str,
    max_length: int,
    error: type[AppError] = PartyInvalidError,
) -> str:
    """Trim and collapse internal whitespace; reject empty/whitespace-only."""
    if not isinstance(value, str):
        raise error(f"{field} must be a string.")
    cleaned = " ".join(value.split())
    if not cleaned:
        raise error(f"{field} must not be empty.")
    if len(cleaned) > max_length:
        raise error(f"{field} exceeds {max_length} characters.")
    return cleaned


def normalize_optional_text(
    value: Any,
    *,
    field: str,
    max_length: int,
    error: type[AppError] = PartyInvalidError,
) -> str | None:
    """None or whitespace-only clears the field; otherwise normalized."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise error(f"{field} must be a string or null.")
    cleaned = " ".join(value.split())
    if not cleaned:
        return None
    if len(cleaned) > max_length:
        raise error(f"{field} exceeds {max_length} characters.")
    return cleaned


def normalized_name_key(display_name: str) -> str:
    """Case-insensitive duplicate-detection key. Display case is preserved."""
    return display_name.casefold()


def validate_party_type(party_type: Any) -> str:
    if party_type not in PARTY_TYPES:
        raise PartyInvalidError("party_type must be 'individual' or 'organization'.")
    return str(party_type)


def validate_registration_for_type(party_type: str, registration_number: str | None) -> None:
    if party_type != PARTY_TYPE_ORGANIZATION and registration_number is not None:
        raise PartyInvalidError("registration_number is only valid for organization parties.")


def require_role_code(code: Any) -> str:
    if code not in ROLE_CODES:
        raise RoleInvalidError()
    return str(code)


def require_contact_purpose(purpose: Any) -> str:
    if purpose not in CONTACT_PURPOSES:
        raise ContactInvalidError("Unknown contact purpose.")
    return str(purpose)


def require_address_purpose(purpose: Any) -> str:
    if purpose not in ADDRESS_PURPOSES:
        raise AddressInvalidError("Unknown address purpose.")
    return str(purpose)


def normalize_phone(value: Any) -> str:
    if not isinstance(value, str):
        raise ContactInvalidError("phone must be a string.")
    cleaned = value.strip().translate(_PHONE_SEPARATORS)
    if not _PHONE.match(cleaned):
        raise ContactInvalidError("phone must be 6-15 digits, optionally starting with '+'.")
    return cleaned


def normalize_email(value: Any) -> str:
    if not isinstance(value, str):
        raise ContactInvalidError("email must be a string.")
    cleaned = value.strip().lower()
    if len(cleaned) > 254 or not _EMAIL.match(cleaned):
        raise ContactInvalidError("email is not a valid address.")
    return cleaned


def validate_contact_channels(phone: str | None, email: str | None) -> None:
    if phone is None and email is None:
        raise ContactInvalidError("A contact requires a phone number or an email address.")


def normalize_country_code(value: Any) -> str:
    if not isinstance(value, str):
        raise AddressInvalidError("country_code must be a string.")
    cleaned = value.strip().upper()
    if not _COUNTRY.match(cleaned):
        raise AddressInvalidError("country_code must be two letters (ISO 3166-1 alpha-2 format).")
    return cleaned
