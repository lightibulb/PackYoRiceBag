"""Address commands. Mirrors contacts: party-row-lock serialization, one
primary ACTIVE address per party (partial unique index + CHECK), demote ->
FLUSH -> promote ordering (F1), soft deactivate only. Audit metadata carries
field NAMES only — never address values."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam import (
    AuthorizationContext,
    AuthorizationDeniedError,
    require_active_organization,
)
from pyrb.modules.mdm.application import permissions as perms
from pyrb.modules.mdm.application import rules
from pyrb.modules.mdm.application.errors import (
    AddressInvalidError,
    PartyAddressNotFoundError,
    PartyInactiveError,
    PartyNotFoundError,
)
from pyrb.modules.mdm.infrastructure.models import Party, PartyAddress
from pyrb.modules.mdm.infrastructure.repositories import (
    PartyAddressRepository,
    PartyRepository,
)
from pyrb.platform.audit.catalogue import (
    CATEGORY_BUSINESS,
    MDM_PARTY_ADDRESS_CREATED,
    MDM_PARTY_ADDRESS_DEACTIVATED,
    MDM_PARTY_ADDRESS_REACTIVATED,
    MDM_PARTY_ADDRESS_UPDATED,
)
from pyrb.platform.audit.context import AuditResource
from pyrb.platform.audit.service import AuditRecorder, user_action_spec
from pyrb.platform.ids import uuid7

_UPDATABLE = frozenset(
    {
        "purpose",
        "address_line1",
        "address_line2",
        "locality",
        "district",
        "region",
        "postal_code",
        "country_code",
        "is_primary",
    }
)
_OPTIONAL_TEXT = (
    ("address_line2", 255),
    ("locality", 120),
    ("district", 120),
    ("region", 120),
    ("postal_code", 16),
)


def _locked_active_party(
    session: SASession, context: AuthorizationContext, party_id: uuid.UUID
) -> Party:
    party = PartyRepository(session).get_for_update(party_id, context.org_id)
    if party is None:
        raise PartyNotFoundError()
    if party.status != rules.STATUS_ACTIVE:
        raise PartyInactiveError()
    return party


def _demote_other_primaries(
    repo: PartyAddressRepository, party_id: uuid.UUID, keep_id: uuid.UUID | None
) -> list[uuid.UUID]:
    demoted: list[uuid.UUID] = []
    for primary in repo.active_primaries_for_update(party_id):
        if primary.id != keep_id:
            primary.is_primary = False
            demoted.append(primary.id)
    return demoted


def _address_resource(address_id: uuid.UUID) -> AuditResource:
    return AuditResource(type="party_address", id=str(address_id))


def handle_create_address(
    session: SASession,
    context: AuthorizationContext,
    *,
    party_id: uuid.UUID,
    purpose: str,
    address_line1: str,
    address_line2: str | None = None,
    locality: str | None = None,
    district: str | None = None,
    region: str | None = None,
    postal_code: str | None = None,
    country_code: str,
    is_primary: bool = False,
) -> PartyAddress:
    if not context.has(perms.PARTY_ADDRESSES_MANAGE):
        raise AuthorizationDeniedError()
    require_active_organization(session, context.org_id)
    party = _locked_active_party(session, context, party_id)
    cleaned_purpose = rules.require_address_purpose(purpose)
    cleaned_line1 = rules.normalize_required_text(
        address_line1, field="address_line1", max_length=255, error=AddressInvalidError
    )
    cleaned_country = rules.normalize_country_code(country_code)
    optionals = {
        field: rules.normalize_optional_text(
            value, field=field, max_length=maximum, error=AddressInvalidError
        )
        for (field, maximum), value in zip(
            _OPTIONAL_TEXT,
            (address_line2, locality, district, region, postal_code),
            strict=True,
        )
    }
    repo = PartyAddressRepository(session)
    primary = is_primary or not repo.has_active(party.id)
    demoted: list[uuid.UUID] = []
    if primary:
        demoted = _demote_other_primaries(repo, party.id, None)
        session.flush()  # F1: demotions land BEFORE the promoted INSERT
    address = PartyAddress(
        id=uuid7(),
        organization_id=context.org_id,
        party_id=party.id,
        purpose=cleaned_purpose,
        address_line1=cleaned_line1,
        country_code=cleaned_country,
        is_primary=primary,
        is_active=True,
        created_by_id=context.user_id,
        updated_by_id=context.user_id,
        **optionals,
    )
    repo.add(address)
    metadata: dict[str, Any] = {
        "party_id": str(party.id),
        "purpose": cleaned_purpose,
        "country_code": cleaned_country,
        "is_primary": primary,
    }
    if demoted:
        metadata["demoted_address_ids"] = [str(i) for i in demoted]
    AuditRecorder(session).record(
        user_action_spec(
            action=MDM_PARTY_ADDRESS_CREATED,
            category=CATEGORY_BUSINESS,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=_address_resource(address.id),
            metadata=metadata,
        )
    )
    session.commit()
    return address


def handle_update_address(
    session: SASession,
    context: AuthorizationContext,
    *,
    party_id: uuid.UUID,
    address_id: uuid.UUID,
    changes: dict[str, Any],
) -> PartyAddress:
    if not context.has(perms.PARTY_ADDRESSES_MANAGE):
        raise AuthorizationDeniedError()
    require_active_organization(session, context.org_id)
    party = _locked_active_party(session, context, party_id)
    unknown = set(changes) - _UPDATABLE
    if unknown:
        raise AddressInvalidError(f"Fields not updatable: {sorted(unknown)}")
    repo = PartyAddressRepository(session)
    if repo.get_in_party(address_id, party.id, context.org_id) is None:
        raise PartyAddressNotFoundError()
    address = repo.get_for_update(address_id)
    if address is None:
        raise PartyAddressNotFoundError()
    changed: list[str] = []
    demoted: list[uuid.UUID] = []
    if "purpose" in changes:
        cleaned_purpose = rules.require_address_purpose(changes["purpose"])
        if cleaned_purpose != address.purpose:
            address.purpose = cleaned_purpose
            changed.append("purpose")
    if "address_line1" in changes:
        cleaned_line1 = rules.normalize_required_text(
            changes["address_line1"],
            field="address_line1",
            max_length=255,
            error=AddressInvalidError,
        )
        if cleaned_line1 != address.address_line1:
            address.address_line1 = cleaned_line1
            changed.append("address_line1")
    for field, maximum in _OPTIONAL_TEXT:
        if field in changes:
            cleaned_optional = rules.normalize_optional_text(
                changes[field], field=field, max_length=maximum, error=AddressInvalidError
            )
            if cleaned_optional != getattr(address, field):
                setattr(address, field, cleaned_optional)
                changed.append(field)
    if "country_code" in changes:
        cleaned_country = rules.normalize_country_code(changes["country_code"])
        if cleaned_country != address.country_code:
            address.country_code = cleaned_country
            changed.append("country_code")
    if "is_primary" in changes:
        requested = bool(changes["is_primary"])
        if requested and not address.is_active:
            raise AddressInvalidError("An inactive address cannot be primary.")
        if requested and not address.is_primary:
            demoted = _demote_other_primaries(repo, party.id, address.id)
            session.flush()  # F1: demotions land BEFORE the promotion UPDATE
            address.is_primary = True
            changed.append("is_primary")
        elif not requested and address.is_primary:
            address.is_primary = False
            changed.append("is_primary")
    if not changed:
        return address
    address.updated_by_id = context.user_id
    metadata: dict[str, Any] = {
        "party_id": str(party.id),
        "changed_fields": sorted(changed),
    }
    if demoted:
        metadata["demoted_address_ids"] = [str(i) for i in demoted]
    AuditRecorder(session).record(
        user_action_spec(
            action=MDM_PARTY_ADDRESS_UPDATED,
            category=CATEGORY_BUSINESS,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=_address_resource(address.id),
            metadata=metadata,
        )
    )
    session.commit()
    return address


def handle_set_address_active(
    session: SASession,
    context: AuthorizationContext,
    *,
    party_id: uuid.UUID,
    address_id: uuid.UUID,
    active: bool,
) -> PartyAddress:
    if not context.has(perms.PARTY_ADDRESSES_MANAGE):
        raise AuthorizationDeniedError()
    require_active_organization(session, context.org_id)
    party = _locked_active_party(session, context, party_id)
    repo = PartyAddressRepository(session)
    if repo.get_in_party(address_id, party.id, context.org_id) is None:
        raise PartyAddressNotFoundError()
    address = repo.get_for_update(address_id)
    if address is None:
        raise PartyAddressNotFoundError()
    if address.is_active == active:
        return address
    address.is_active = active
    if not active:
        address.is_primary = False
    address.updated_by_id = context.user_id
    AuditRecorder(session).record(
        user_action_spec(
            action=(MDM_PARTY_ADDRESS_REACTIVATED if active else MDM_PARTY_ADDRESS_DEACTIVATED),
            category=CATEGORY_BUSINESS,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=_address_resource(address.id),
            metadata={"party_id": str(party.id)},
        )
    )
    session.commit()
    return address
