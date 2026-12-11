"""Party command handlers. One transaction per handler (P0.1 rule 22).

AC-02: every command enforces its own capability; the route guard is defense
in depth. ADR-028: ALL mdm writes require an active organization (no exemption
invented for master data). Lock order: org.organization FOR SHARE (via
require_active_organization) -> mdm.party FOR UPDATE. Audit staged in the SAME
transaction; the recorder never flushes (P15-18). Only the known external-ref
uniqueness maps to a domain conflict; anything else stays observable (P7).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.exc import IntegrityError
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
    PartyConflictError,
    PartyInvalidError,
    PartyNotFoundError,
)
from pyrb.modules.mdm.infrastructure.models import Party
from pyrb.modules.mdm.infrastructure.repositories import PartyRepository
from pyrb.platform.audit.catalogue import (
    CATEGORY_BUSINESS,
    MDM_PARTY_CREATED,
    MDM_PARTY_DEACTIVATED,
    MDM_PARTY_REACTIVATED,
    MDM_PARTY_UPDATED,
)
from pyrb.platform.audit.context import AuditResource
from pyrb.platform.audit.service import AuditRecorder, user_action_spec
from pyrb.platform.errors import integrity_constraint_name
from pyrb.platform.ids import uuid7

_EXTERNAL_REF_UQ = "uq_party_org_external_ref"
_UPDATABLE = frozenset(
    {"display_name", "legal_name", "trading_name", "registration_number", "external_ref"}
)


def _raise_for_integrity(exc: IntegrityError) -> None:
    if integrity_constraint_name(exc) == _EXTERNAL_REF_UQ:
        raise PartyConflictError() from exc
    raise exc


def _party_resource(party_id: uuid.UUID) -> AuditResource:
    return AuditResource(type="party", id=str(party_id))


def handle_create_party(
    session: SASession,
    context: AuthorizationContext,
    *,
    party_type: str,
    display_name: str,
    legal_name: str | None = None,
    trading_name: str | None = None,
    registration_number: str | None = None,
    external_ref: str | None = None,
) -> tuple[Party, list[DuplicateWarning]]:
    if not context.has(perms.PARTIES_CREATE):
        raise AuthorizationDeniedError()
    require_active_organization(session, context.org_id)
    cleaned_type = rules.validate_party_type(party_type)
    cleaned_name = rules.normalize_required_text(display_name, field="display_name", max_length=255)
    cleaned_legal = rules.normalize_optional_text(legal_name, field="legal_name", max_length=255)
    cleaned_trading = rules.normalize_optional_text(
        trading_name, field="trading_name", max_length=255
    )
    cleaned_registration = rules.normalize_optional_text(
        registration_number, field="registration_number", max_length=64
    )
    cleaned_external = rules.normalize_optional_text(
        external_ref, field="external_ref", max_length=64
    )
    rules.validate_registration_for_type(cleaned_type, cleaned_registration)
    name_key = rules.normalized_name_key(cleaned_name)
    warnings = queries.duplicate_warnings(
        session,
        context.org_id,
        name_key=name_key,
        registration_number=cleaned_registration,
    )
    party = Party(
        id=uuid7(),
        organization_id=context.org_id,
        party_type=cleaned_type,
        display_name=cleaned_name,
        display_name_normalized=name_key,
        legal_name=cleaned_legal,
        trading_name=cleaned_trading,
        registration_number=cleaned_registration,
        external_ref=cleaned_external,
        status=rules.STATUS_ACTIVE,
        created_by_id=context.user_id,
        updated_by_id=context.user_id,
    )
    PartyRepository(session).add(party)
    AuditRecorder(session).record(
        user_action_spec(
            action=MDM_PARTY_CREATED,
            category=CATEGORY_BUSINESS,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=_party_resource(party.id),
            metadata={"party_type": cleaned_type, "display_name": cleaned_name},
        )
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        _raise_for_integrity(exc)
    return party, warnings


def _locked_party(session: SASession, context: AuthorizationContext, party_id: uuid.UUID) -> Party:
    party = PartyRepository(session).get_for_update(party_id, context.org_id)
    if party is None:
        raise PartyNotFoundError()
    return party


def handle_update_party(
    session: SASession,
    context: AuthorizationContext,
    *,
    party_id: uuid.UUID,
    changes: dict[str, Any],
) -> Party:
    if not context.has(perms.PARTIES_UPDATE):
        raise AuthorizationDeniedError()
    require_active_organization(session, context.org_id)
    unknown = set(changes) - _UPDATABLE
    if unknown:
        # Mass-assignment guard at the command layer, not only the schema.
        raise PartyInvalidError(f"Fields not updatable: {sorted(unknown)}")
    party = _locked_party(session, context, party_id)
    changed: list[str] = []
    if "display_name" in changes:
        cleaned = rules.normalize_required_text(
            changes["display_name"], field="display_name", max_length=255
        )
        if cleaned != party.display_name:
            party.display_name = cleaned
            party.display_name_normalized = rules.normalized_name_key(cleaned)
            changed.append("display_name")
    for field, maximum in (
        ("legal_name", 255),
        ("trading_name", 255),
        ("registration_number", 64),
        ("external_ref", 64),
    ):
        if field in changes:
            cleaned_optional = rules.normalize_optional_text(
                changes[field], field=field, max_length=maximum
            )
            if cleaned_optional != getattr(party, field):
                setattr(party, field, cleaned_optional)
                changed.append(field)
    rules.validate_registration_for_type(party.party_type, party.registration_number)
    if not changed:
        return party  # idempotent no-op: no audit event (established convention)
    party.updated_by_id = context.user_id
    AuditRecorder(session).record(
        user_action_spec(
            action=MDM_PARTY_UPDATED,
            category=CATEGORY_BUSINESS,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=_party_resource(party.id),
            metadata={
                "changed_fields": sorted(changed),
                "display_name": party.display_name,
            },
        )
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        _raise_for_integrity(exc)
    return party


def handle_set_party_active(
    session: SASession,
    context: AuthorizationContext,
    *,
    party_id: uuid.UUID,
    active: bool,
) -> Party:
    required = perms.PARTIES_UPDATE if active else perms.PARTIES_DEACTIVATE
    if not context.has(required):
        raise AuthorizationDeniedError()
    require_active_organization(session, context.org_id)
    party = _locked_party(session, context, party_id)
    target = rules.STATUS_ACTIVE if active else rules.STATUS_INACTIVE
    if party.status == target:
        return party  # idempotent no-op, no duplicate audit
    party.status = target
    party.updated_by_id = context.user_id
    if not active:
        # Most recent deactivation instant; PRESERVED on reactivation (history,
        # fiscal-reopen precedent). Children are NOT cascaded: effective
        # usability = party active AND child active.
        party.deactivated_at = datetime.now(UTC)
    AuditRecorder(session).record(
        user_action_spec(
            action=MDM_PARTY_REACTIVATED if active else MDM_PARTY_DEACTIVATED,
            category=CATEGORY_BUSINESS,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=_party_resource(party.id),
        )
    )
    session.commit()
    return party
