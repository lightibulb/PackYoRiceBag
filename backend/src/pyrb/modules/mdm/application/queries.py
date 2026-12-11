"""mdm read services and view builders. Application owns the infrastructure
import so routes stay thin (P0.2 D6). Every read is bounded by org_id; a
foreign resource is indistinguishable from a missing one. Duplicate detection
is ADVISORY (warnings), never a merge and never a hard block."""

from __future__ import annotations

import uuid

from sqlalchemy.orm import Session as SASession

from pyrb.modules.mdm.application.dto import (
    DuplicateWarning,
    PartyAddressView,
    PartyContactView,
    PartyRoleView,
    PartyView,
)
from pyrb.modules.mdm.application.errors import PartyInvalidError, PartyNotFoundError
from pyrb.modules.mdm.application.rules import require_role_code
from pyrb.modules.mdm.infrastructure.models import (
    Party,
    PartyAddress,
    PartyContact,
    PartyRole,
)
from pyrb.modules.mdm.infrastructure.repositories import (
    SORT_COLUMNS,
    PartyAddressRepository,
    PartyContactRepository,
    PartyRepository,
    PartyRoleRepository,
)

MAX_WARNINGS = 5


def party_view(party: Party) -> PartyView:
    return PartyView(
        id=party.id,
        party_type=party.party_type,
        display_name=party.display_name,
        legal_name=party.legal_name,
        trading_name=party.trading_name,
        registration_number=party.registration_number,
        external_ref=party.external_ref,
        status=party.status,
        created_at=party.created_at,
        updated_at=party.updated_at,
        deactivated_at=party.deactivated_at,
    )


def role_view(role: PartyRole) -> PartyRoleView:
    return PartyRoleView(
        id=role.id,
        role_code=role.role_code,
        is_active=role.is_active,
        created_at=role.created_at,
        deactivated_at=role.deactivated_at,
        reactivated_at=role.reactivated_at,
    )


def contact_view(contact: PartyContact) -> PartyContactView:
    return PartyContactView(
        id=contact.id,
        purpose=contact.purpose,
        contact_name=contact.contact_name,
        phone=contact.phone,
        email=contact.email,
        is_primary=contact.is_primary,
        is_active=contact.is_active,
        created_at=contact.created_at,
        updated_at=contact.updated_at,
    )


def address_view(address: PartyAddress) -> PartyAddressView:
    return PartyAddressView(
        id=address.id,
        purpose=address.purpose,
        address_line1=address.address_line1,
        address_line2=address.address_line2,
        locality=address.locality,
        district=address.district,
        region=address.region,
        postal_code=address.postal_code,
        country_code=address.country_code,
        is_primary=address.is_primary,
        is_active=address.is_active,
        created_at=address.created_at,
        updated_at=address.updated_at,
    )


def get_party(session: SASession, party_id: uuid.UUID, org_id: uuid.UUID) -> PartyView | None:
    """Public read facade for foreign modules (ADR-026). DTO only."""
    party = PartyRepository(session).get_in_org(party_id, org_id)
    return None if party is None else party_view(party)


def has_active_role(
    session: SASession, org_id: uuid.UUID, party_id: uuid.UUID, role_code: str
) -> bool:
    """Public relationship test for future modules (procurement/sales).
    Org-scoped: a foreign party yields False, never existence disclosure."""
    require_role_code(role_code)
    if PartyRepository(session).get_in_org(party_id, org_id) is None:
        return False
    return PartyRoleRepository(session).has_active(party_id, role_code)


def list_party_roles(
    session: SASession, org_id: uuid.UUID, party_id: uuid.UUID
) -> list[PartyRoleView]:
    if PartyRepository(session).get_in_org(party_id, org_id) is None:
        raise PartyNotFoundError()
    return [role_view(r) for r in PartyRoleRepository(session).list_for_party(party_id)]


def list_parties(
    session: SASession,
    org_id: uuid.UUID,
    *,
    q: str | None = None,
    party_type: str | None = None,
    status: str | None = None,
    role_code: str | None = None,
    sort_by: str = "display_name",
    descending: bool = False,
    limit: int = 50,
    offset: int = 0,
) -> list[PartyView]:
    if sort_by not in SORT_COLUMNS:
        raise PartyInvalidError("sort_by is not a whitelisted column.")
    if role_code is not None:
        require_role_code(role_code)
    rows = PartyRepository(session).list_in_org(
        org_id,
        q=q,
        party_type=party_type,
        status=status,
        role_code=role_code,
        sort_by=sort_by,
        descending=descending,
        limit=limit,
        offset=offset,
    )
    return [party_view(p) for p in rows]


def list_contacts(
    session: SASession, org_id: uuid.UUID, party_id: uuid.UUID, *, limit: int, offset: int
) -> list[PartyContactView]:
    if PartyRepository(session).get_in_org(party_id, org_id) is None:
        raise PartyNotFoundError()
    rows = PartyContactRepository(session).list_for_party(
        party_id, org_id, limit=limit, offset=offset
    )
    return [contact_view(c) for c in rows]


def list_addresses(
    session: SASession, org_id: uuid.UUID, party_id: uuid.UUID, *, limit: int, offset: int
) -> list[PartyAddressView]:
    if PartyRepository(session).get_in_org(party_id, org_id) is None:
        raise PartyNotFoundError()
    rows = PartyAddressRepository(session).list_for_party(
        party_id, org_id, limit=limit, offset=offset
    )
    return [address_view(a) for a in rows]


def duplicate_warnings(
    session: SASession,
    org_id: uuid.UUID,
    *,
    name_key: str | None = None,
    registration_number: str | None = None,
    exclude_party_id: uuid.UUID | None = None,
) -> list[DuplicateWarning]:
    """Bounded advisory signals. Shared names are legitimate; NEVER blocks."""
    parties = PartyRepository(session)
    out: list[DuplicateWarning] = []
    seen: set[uuid.UUID] = set()
    if name_key is not None:
        for match in parties.find_by_normalized_name(org_id, name_key):
            if match.id != exclude_party_id and match.id not in seen:
                seen.add(match.id)
                out.append(DuplicateWarning(match.id, match.display_name, "display_name"))
    if registration_number is not None:
        for match in parties.find_by_registration(org_id, registration_number):
            if match.id != exclude_party_id and match.id not in seen:
                seen.add(match.id)
                out.append(DuplicateWarning(match.id, match.display_name, "registration_number"))
    return out[:MAX_WARNINGS]


def contact_duplicate_warnings(
    session: SASession,
    org_id: uuid.UUID,
    party_id: uuid.UUID,
    *,
    phone_normalized: str | None,
    email: str | None,
) -> list[DuplicateWarning]:
    """Shared channels are legitimate (family phones, shared office lines):
    advisory only, bounded, org-scoped, excludes the party itself."""
    repo = PartyContactRepository(session)
    parties = PartyRepository(session)
    signals: list[tuple[list[PartyContact], str]] = []
    if phone_normalized is not None:
        signals.append((repo.find_by_phone(org_id, phone_normalized), "phone"))
    if email is not None:
        signals.append((repo.find_by_email(org_id, email), "email"))
    out: list[DuplicateWarning] = []
    seen: set[uuid.UUID] = set()
    for matches, signal in signals:
        for contact in matches:
            if contact.party_id == party_id or contact.party_id in seen:
                continue
            owner = parties.get_in_org(contact.party_id, org_id)
            if owner is None:
                continue
            seen.add(contact.party_id)
            out.append(DuplicateWarning(owner.id, owner.display_name, signal))
    return out[:MAX_WARNINGS]
