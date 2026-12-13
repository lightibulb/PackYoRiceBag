"""Unit commands. Single-entity returns (no tuple traps). Every emission
point (flush/commit) sits INSIDE the IntegrityError boundary (P22-12)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam import (
    AuthorizationContext,
    AuthorizationDeniedError,
    require_active_organization,
)
from pyrb.modules.mdm.application import rules as text_rules
from pyrb.modules.mdm.application import uom_permissions as perms
from pyrb.modules.mdm.application import uom_rules as rules
from pyrb.modules.mdm.application.uom_catalogue import RESERVED_CODES, STANDARD_UNITS
from pyrb.modules.mdm.application.uom_errors import (
    UnitCanonicalError,
    UnitConflictError,
    UnitInUseError,
    UnitInvalidError,
    UnitNotFoundError,
)
from pyrb.modules.mdm.infrastructure.uom_models import UnitOfMeasure
from pyrb.modules.mdm.infrastructure.uom_repositories import UnitRepository, lock_uom_provisioning
from pyrb.platform.audit.catalogue import (
    CATEGORY_BUSINESS,
    MDM_UNIT_CREATED,
    MDM_UNIT_DEACTIVATED,
    MDM_UNIT_REACTIVATED,
    MDM_UNIT_UPDATED,
    MDM_UNITS_PROVISIONED,
)
from pyrb.platform.audit.context import AuditResource
from pyrb.platform.audit.service import AuditRecorder, user_action_spec
from pyrb.platform.errors import integrity_constraint_name
from pyrb.platform.ids import uuid7

_UNIT_UQ = frozenset({"uq_unit_org_code", "uq_unit_canonical_per_dimension"})
_UPDATABLE = frozenset({"name", "symbol"})


def _raise_for_integrity(exc: IntegrityError) -> None:
    if integrity_constraint_name(exc) in _UNIT_UQ:
        raise UnitConflictError() from exc
    raise exc


def handle_provision_standard_units(
    session: SASession, context: AuthorizationContext
) -> list[UnitOfMeasure]:
    if not context.has(perms.UNITS_MANAGE):
        raise AuthorizationDeniedError()
    require_active_organization(session, context.org_id)
    lock_uom_provisioning(session, context.org_id)
    repo = UnitRepository(session)
    existing = repo.codes_in_org(context.org_id)
    missing = [row for row in STANDARD_UNITS if row[0] not in existing]
    if not missing:
        return []
    created: list[UnitOfMeasure] = []
    for code, name, symbol, dimension, factor, is_canonical in missing:
        unit = UnitOfMeasure(
            id=uuid7(),
            organization_id=context.org_id,
            code=code,
            name=name,
            symbol=symbol,
            dimension_code=dimension,
            factor_to_canonical=Decimal(factor),
            is_canonical=is_canonical,
            is_system_defined=True,
            is_active=True,
            created_by_id=context.user_id,
            updated_by_id=context.user_id,
        )
        repo.add(unit)
        created.append(unit)
    AuditRecorder(session).record(
        user_action_spec(
            action=MDM_UNITS_PROVISIONED,
            category=CATEGORY_BUSINESS,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=AuditResource(type="unit_catalogue", id=str(context.org_id)),
            metadata={"count": len(created), "codes": [u.code for u in created]},
        )
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        _raise_for_integrity(exc)
    return created


def handle_create_unit(
    session: SASession,
    context: AuthorizationContext,
    *,
    code: str,
    name: str,
    dimension_code: str,
    factor_to_canonical: Any,
    symbol: str | None = None,
) -> UnitOfMeasure:
    if not context.has(perms.UNITS_MANAGE):
        raise AuthorizationDeniedError()
    require_active_organization(session, context.org_id)
    cleaned_code = rules.normalize_unit_code(code)
    if cleaned_code in RESERVED_CODES:
        raise UnitInvalidError("Code is reserved for the standard catalogue; provision it instead.")
    cleaned_name = text_rules.normalize_required_text(
        name, field="name", max_length=255, error=UnitInvalidError
    )
    cleaned_symbol = text_rules.normalize_optional_text(
        symbol, field="symbol", max_length=12, error=UnitInvalidError
    )
    dimension = rules.require_dimension(dimension_code)
    factor = rules.validate_factor(factor_to_canonical)
    unit = UnitOfMeasure(
        id=uuid7(),
        organization_id=context.org_id,
        code=cleaned_code,
        name=cleaned_name,
        symbol=cleaned_symbol,
        dimension_code=dimension,
        factor_to_canonical=factor,
        is_canonical=False,
        is_system_defined=False,
        is_active=True,
        created_by_id=context.user_id,
        updated_by_id=context.user_id,
    )
    UnitRepository(session).add(unit)
    AuditRecorder(session).record(
        user_action_spec(
            action=MDM_UNIT_CREATED,
            category=CATEGORY_BUSINESS,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=AuditResource(type="unit", id=str(unit.id)),
            metadata={
                "code": cleaned_code,
                "dimension_code": dimension,
                "factor_to_canonical": str(factor),
            },
        )
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        _raise_for_integrity(exc)
    return unit


def handle_update_unit(
    session: SASession,
    context: AuthorizationContext,
    *,
    unit_id: uuid.UUID,
    changes: dict[str, Any],
) -> UnitOfMeasure:
    if not context.has(perms.UNITS_MANAGE):
        raise AuthorizationDeniedError()
    require_active_organization(session, context.org_id)
    unknown = set(changes) - _UPDATABLE
    if unknown:
        raise UnitInvalidError(f"Fields not updatable: {sorted(unknown)}")
    unit = UnitRepository(session).get_for_update(unit_id, context.org_id)
    if unit is None:
        raise UnitNotFoundError()
    changed: list[str] = []
    if "name" in changes:
        cleaned_name = text_rules.normalize_required_text(
            changes["name"], field="name", max_length=255, error=UnitInvalidError
        )
        if cleaned_name != unit.name:
            unit.name = cleaned_name
            changed.append("name")
    if "symbol" in changes:
        cleaned_symbol = text_rules.normalize_optional_text(
            changes["symbol"], field="symbol", max_length=12, error=UnitInvalidError
        )
        if cleaned_symbol != unit.symbol:
            unit.symbol = cleaned_symbol
            changed.append("symbol")
    if not changed:
        return unit
    unit.updated_by_id = context.user_id
    AuditRecorder(session).record(
        user_action_spec(
            action=MDM_UNIT_UPDATED,
            category=CATEGORY_BUSINESS,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=AuditResource(type="unit", id=str(unit.id)),
            metadata={"changed_fields": sorted(changed)},
        )
    )
    session.commit()
    return unit


def handle_set_unit_active(
    session: SASession, context: AuthorizationContext, *, unit_id: uuid.UUID, active: bool
) -> UnitOfMeasure:
    if not context.has(perms.UNITS_MANAGE):
        raise AuthorizationDeniedError()
    require_active_organization(session, context.org_id)
    repo = UnitRepository(session)
    unit = repo.get_for_update(unit_id, context.org_id)
    if unit is None:
        raise UnitNotFoundError()
    if unit.is_active == active:
        return unit
    if not active:
        if unit.is_canonical:
            raise UnitCanonicalError()
        if repo.is_referenced(unit.id):
            raise UnitInUseError()
        unit.deactivated_at = datetime.now(UTC)
    unit.is_active = active
    unit.updated_by_id = context.user_id
    AuditRecorder(session).record(
        user_action_spec(
            action=MDM_UNIT_REACTIVATED if active else MDM_UNIT_DEACTIVATED,
            category=CATEGORY_BUSINESS,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=AuditResource(type="unit", id=str(unit.id)),
        )
    )
    session.commit()
    return unit
