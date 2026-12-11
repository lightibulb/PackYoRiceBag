"""Contact commands. Primary invariant: at most one primary ACTIVE contact
per party (partial unique index + CHECK).

F1 ORDERING GUARANTEE: SQLAlchemy's unit of work emits INSERTs before UPDATEs
within a mapper, so staging demotion + promotion together would violate the
partial unique index. Demotions are therefore FLUSHED before the promoted row
is inserted/updated. Everything runs under the party FOR UPDATE lock inside
one commit; a failure rolls back demotions too.

Audit metadata carries field NAMES + ids + structural flags only — never
phone/email/contact-name values (P0.2 D10; platform redaction is backstop).
"""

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
from pyrb.modules.mdm.application import queries, rules
from pyrb.modules.mdm.application.dto import DuplicateWarning
from pyrb.modules.mdm.application.errors import (
    ContactInvalidError,
    PartyContactNotFoundError,
    PartyInactiveError,
    PartyNotFoundError,
)
from pyrb.modules.mdm.infrastructure.models import Party, PartyContact
from pyrb.modules.mdm.infrastructure.repositories import (
    PartyContactRepository,
    PartyRepository,
)
from pyrb.platform.audit.catalogue import (
    CATEGORY_BUSINESS,
    MDM_PARTY_CONTACT_CREATED,
    MDM_PARTY_CONTACT_DEACTIVATED,
    MDM_PARTY_CONTACT_REACTIVATED,
    MDM_PARTY_CONTACT_UPDATED,
)
from pyrb.platform.audit.context import AuditResource
from pyrb.platform.audit.service import AuditRecorder, user_action_spec
from pyrb.platform.ids import uuid7

_UPDATABLE = frozenset({"contact_name", "phone", "email", "purpose", "is_primary"})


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
    repo: PartyContactRepository, party_id: uuid.UUID, keep_id: uuid.UUID | None
) -> list[uuid.UUID]:
    demoted: list[uuid.UUID] = []
    for primary in repo.active_primaries_for_update(party_id):
        if primary.id != keep_id:
            primary.is_primary = False
            demoted.append(primary.id)
    return demoted


def _contact_resource(contact_id: uuid.UUID) -> AuditResource:
    return AuditResource(type="party_contact", id=str(contact_id))


def handle_create_contact(
    session: SASession,
    context: AuthorizationContext,
    *,
    party_id: uuid.UUID,
    purpose: str,
    contact_name: str | None = None,
    phone: str | None = None,
    email: str | None = None,
    is_primary: bool = False,
) -> tuple[PartyContact, list[DuplicateWarning]]:
    if not context.has(perms.PARTY_CONTACTS_MANAGE):
        raise AuthorizationDeniedError()
    require_active_organization(session, context.org_id)
    party = _locked_active_party(session, context, party_id)
    cleaned_purpose = rules.require_contact_purpose(purpose)
    cleaned_name = rules.normalize_optional_text(
        contact_name, field="contact_name", max_length=255, error=ContactInvalidError
    )
    cleaned_phone = rules.normalize_phone(phone) if phone is not None else None
    cleaned_email = rules.normalize_email(email) if email is not None else None
    rules.validate_contact_channels(cleaned_phone, cleaned_email)
    repo = PartyContactRepository(session)
    # First ACTIVE contact becomes primary automatically (documented rule).
    primary = is_primary or not repo.has_active(party.id)
    warnings = queries.contact_duplicate_warnings(
        session,
        context.org_id,
        party.id,
        phone_normalized=cleaned_phone,
        email=cleaned_email,
    )
    demoted: list[uuid.UUID] = []
    if primary:
        demoted = _demote_other_primaries(repo, party.id, None)
        session.flush()  # F1: demotions must land BEFORE the promoted INSERT
    contact = PartyContact(
        id=uuid7(),
        organization_id=context.org_id,
        party_id=party.id,
        purpose=cleaned_purpose,
        contact_name=cleaned_name,
        phone=cleaned_phone,
        phone_normalized=cleaned_phone,
        email=cleaned_email,
        is_primary=primary,
        is_active=True,
        created_by_id=context.user_id,
        updated_by_id=context.user_id,
    )
    repo.add(contact)
    metadata: dict[str, Any] = {
        "party_id": str(party.id),
        "purpose": cleaned_purpose,
        "is_primary": primary,
    }
    if demoted:
        metadata["demoted_contact_ids"] = [str(i) for i in demoted]
    AuditRecorder(session).record(
        user_action_spec(
            action=MDM_PARTY_CONTACT_CREATED,
            category=CATEGORY_BUSINESS,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=_contact_resource(contact.id),
            metadata=metadata,
        )
    )
    session.commit()
    return contact, warnings


def handle_update_contact(
    session: SASession,
    context: AuthorizationContext,
    *,
    party_id: uuid.UUID,
    contact_id: uuid.UUID,
    changes: dict[str, Any],
) -> PartyContact:
    if not context.has(perms.PARTY_CONTACTS_MANAGE):
        raise AuthorizationDeniedError()
    require_active_organization(session, context.org_id)
    party = _locked_active_party(session, context, party_id)
    unknown = set(changes) - _UPDATABLE
    if unknown:
        raise ContactInvalidError(f"Fields not updatable: {sorted(unknown)}")
    repo = PartyContactRepository(session)
    if repo.get_in_party(contact_id, party.id, context.org_id) is None:
        raise PartyContactNotFoundError()
    contact = repo.get_for_update(contact_id)
    if contact is None:
        raise PartyContactNotFoundError()
    changed: list[str] = []
    demoted: list[uuid.UUID] = []
    if "contact_name" in changes:
        cleaned_name = rules.normalize_optional_text(
            changes["contact_name"],
            field="contact_name",
            max_length=255,
            error=ContactInvalidError,
        )
        if cleaned_name != contact.contact_name:
            contact.contact_name = cleaned_name
            changed.append("contact_name")
    if "phone" in changes:
        cleaned_phone = (
            rules.normalize_phone(changes["phone"]) if changes["phone"] is not None else None
        )
        if cleaned_phone != contact.phone:
            contact.phone = cleaned_phone
            contact.phone_normalized = cleaned_phone
            changed.append("phone")
    if "email" in changes:
        cleaned_email = (
            rules.normalize_email(changes["email"]) if changes["email"] is not None else None
        )
        if cleaned_email != contact.email:
            contact.email = cleaned_email
            changed.append("email")
    rules.validate_contact_channels(contact.phone, contact.email)
    if "purpose" in changes:
        cleaned_purpose = rules.require_contact_purpose(changes["purpose"])
        if cleaned_purpose != contact.purpose:
            contact.purpose = cleaned_purpose
            changed.append("purpose")
    if "is_primary" in changes:
        requested = bool(changes["is_primary"])
        if requested and not contact.is_active:
            raise ContactInvalidError("An inactive contact cannot be primary.")
        if requested and not contact.is_primary:
            demoted = _demote_other_primaries(repo, party.id, contact.id)
            session.flush()  # F1: demotions land BEFORE the promotion UPDATE
            contact.is_primary = True
            changed.append("is_primary")
        elif not requested and contact.is_primary:
            contact.is_primary = False
            changed.append("is_primary")
    if not changed:
        return contact
    contact.updated_by_id = context.user_id
    metadata: dict[str, Any] = {
        "party_id": str(party.id),
        "changed_fields": sorted(changed),
    }
    if demoted:
        metadata["demoted_contact_ids"] = [str(i) for i in demoted]
    AuditRecorder(session).record(
        user_action_spec(
            action=MDM_PARTY_CONTACT_UPDATED,
            category=CATEGORY_BUSINESS,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=_contact_resource(contact.id),
            # Field NAMES only. Values (phone/email/name) deliberately excluded.
            metadata=metadata,
        )
    )
    session.commit()
    return contact


def handle_set_contact_active(
    session: SASession,
    context: AuthorizationContext,
    *,
    party_id: uuid.UUID,
    contact_id: uuid.UUID,
    active: bool,
) -> PartyContact:
    if not context.has(perms.PARTY_CONTACTS_MANAGE):
        raise AuthorizationDeniedError()
    require_active_organization(session, context.org_id)
    party = _locked_active_party(session, context, party_id)
    repo = PartyContactRepository(session)
    if repo.get_in_party(contact_id, party.id, context.org_id) is None:
        raise PartyContactNotFoundError()
    contact = repo.get_for_update(contact_id)
    if contact is None:
        raise PartyContactNotFoundError()
    if contact.is_active == active:
        return contact
    contact.is_active = active
    if not active:
        # CHECK ck_party_contact_primary_active: a deactivated primary must
        # clear the flag in the SAME update. No auto-promotion (deterministic).
        contact.is_primary = False
    contact.updated_by_id = context.user_id
    AuditRecorder(session).record(
        user_action_spec(
            action=(MDM_PARTY_CONTACT_REACTIVATED if active else MDM_PARTY_CONTACT_DEACTIVATED),
            category=CATEGORY_BUSINESS,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=_contact_resource(contact.id),
            metadata={"party_id": str(party.id)},
        )
    )
    session.commit()
    return contact
