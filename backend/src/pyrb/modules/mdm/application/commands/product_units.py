"""Product-unit assignment commands. Product row lock serializes assignments;
partial unique base index is the backstop. Base switch: demote -> FLUSH ->
promote, ALL inside the IntegrityError boundary (F1 + P22-12)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam import (
    AuthorizationContext,
    AuthorizationDeniedError,
    require_active_organization,
)
from pyrb.modules.mdm.application import uom_permissions as perms
from pyrb.modules.mdm.application.product_errors import ProductInactiveError, ProductNotFoundError
from pyrb.modules.mdm.application.uom_errors import (
    ProductUnitConflictError,
    ProductUnitInvalidError,
    ProductUnitNotFoundError,
    UnitInactiveError,
    UnitNotFoundError,
)
from pyrb.modules.mdm.infrastructure.product_models import Product
from pyrb.modules.mdm.infrastructure.product_repositories import ProductRepository
from pyrb.modules.mdm.infrastructure.uom_models import ProductUnit, UnitOfMeasure
from pyrb.modules.mdm.infrastructure.uom_repositories import ProductUnitRepository, UnitRepository
from pyrb.platform.audit.catalogue import (
    CATEGORY_BUSINESS,
    MDM_PRODUCT_UNIT_ASSIGNED,
    MDM_PRODUCT_UNIT_BASE_CHANGED,
    MDM_PRODUCT_UNIT_DEACTIVATED,
    MDM_PRODUCT_UNIT_REACTIVATED,
)
from pyrb.platform.audit.context import AuditResource
from pyrb.platform.audit.service import AuditRecorder, user_action_spec
from pyrb.platform.errors import integrity_constraint_name
from pyrb.platform.ids import uuid7

_PAIR_UQ = frozenset({"uq_product_unit_pair", "uq_product_unit_active_base"})


def _raise_for_integrity(exc: IntegrityError) -> None:
    if integrity_constraint_name(exc) in _PAIR_UQ:
        raise ProductUnitConflictError() from exc
    raise exc


def _locked_active_product(
    session: SASession, context: AuthorizationContext, product_id: uuid.UUID
) -> Product:
    product = ProductRepository(session).get_for_update(product_id, context.org_id)
    if product is None:
        raise ProductNotFoundError()
    if product.status != "active":
        raise ProductInactiveError()
    return product


def _active_unit(session: SASession, unit_id: uuid.UUID, org_id: uuid.UUID) -> UnitOfMeasure:
    unit = UnitRepository(session).get_in_org(unit_id, org_id)
    if unit is None:
        raise UnitNotFoundError()
    if not unit.is_active:
        raise UnitInactiveError()
    return unit


def _base_dimension(
    session: SASession, repo: ProductUnitRepository, product_id: uuid.UUID, org_id: uuid.UUID
) -> str | None:
    base = repo.active_base(product_id)
    if base is None:
        return None
    unit = UnitRepository(session).get_in_org(base.unit_id, org_id)
    return None if unit is None else unit.dimension_code


def handle_assign_product_unit(
    session: SASession,
    context: AuthorizationContext,
    *,
    product_id: uuid.UUID,
    unit_id: uuid.UUID,
) -> ProductUnit:
    if not context.has(perms.PRODUCT_UNITS_MANAGE):
        raise AuthorizationDeniedError()
    require_active_organization(session, context.org_id)
    product = _locked_active_product(session, context, product_id)
    unit = _active_unit(session, unit_id, context.org_id)
    repo = ProductUnitRepository(session)
    existing = repo.get_pair(product.id, unit.id)
    if existing is not None and existing.is_active:
        return existing
    base_dim = _base_dimension(session, repo, product.id, context.org_id)
    if base_dim is not None and unit.dimension_code != base_dim:
        raise ProductUnitInvalidError("Unit dimension differs from the product base dimension.")
    recorder = AuditRecorder(session)
    if existing is not None:
        existing.is_active = True
        existing.updated_by_id = context.user_id
        recorder.record(
            user_action_spec(
                action=MDM_PRODUCT_UNIT_REACTIVATED,
                category=CATEGORY_BUSINESS,
                user_id=context.user_id,
                org_id=context.org_id,
                resource=AuditResource(type="product_unit", id=str(existing.id)),
                metadata={"product_id": str(product.id), "unit_code": unit.code},
            )
        )
        try:
            session.commit()
        except IntegrityError as exc:
            session.rollback()
            _raise_for_integrity(exc)
        return existing
    is_base = not repo.has_active(product.id)
    row = ProductUnit(
        id=uuid7(),
        organization_id=context.org_id,
        product_id=product.id,
        unit_id=unit.id,
        is_base=is_base,
        is_active=True,
        created_by_id=context.user_id,
        updated_by_id=context.user_id,
    )
    repo.add(row)
    recorder.record(
        user_action_spec(
            action=MDM_PRODUCT_UNIT_ASSIGNED,
            category=CATEGORY_BUSINESS,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=AuditResource(type="product_unit", id=str(row.id)),
            metadata={
                "product_id": str(product.id),
                "unit_code": unit.code,
                "is_base": is_base,
            },
        )
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        _raise_for_integrity(exc)
    return row


def handle_set_base_unit(
    session: SASession,
    context: AuthorizationContext,
    *,
    product_id: uuid.UUID,
    assignment_id: uuid.UUID,
) -> ProductUnit:
    """Switch the base unit: demote -> FLUSH -> promote, one transaction.

    F6 (F1 defect class): SQLAlchemy emits same-mapper UPDATEs in primary-key
    order, so staging both flags and flushing once can promote BEFORE demoting
    and violate uq_product_unit_active_base. The demotion must be emitted first.
    Every emission point stays inside the IntegrityError boundary (P22-12).
    """
    if not context.has(perms.PRODUCT_UNITS_MANAGE):
        raise AuthorizationDeniedError()
    require_active_organization(session, context.org_id)
    product = _locked_active_product(session, context, product_id)
    repo = ProductUnitRepository(session)
    if repo.get_in_product(assignment_id, product.id, context.org_id) is None:
        raise ProductUnitNotFoundError()
    target = repo.get_for_update(assignment_id)
    if target is None:
        raise ProductUnitNotFoundError()
    if not target.is_active:
        raise ProductUnitInvalidError("An inactive assignment cannot become base.")
    if target.is_base:
        return target
    try:
        previous = repo.active_base_for_update(product.id)
        previous_id = None if previous is None else previous.id
        if previous is not None:
            previous.is_base = False
            previous.updated_by_id = context.user_id
            session.flush()
        target.is_base = True
        target.updated_by_id = context.user_id
        AuditRecorder(session).record(
            user_action_spec(
                action=MDM_PRODUCT_UNIT_BASE_CHANGED,
                category=CATEGORY_BUSINESS,
                user_id=context.user_id,
                org_id=context.org_id,
                resource=AuditResource(type="product_unit", id=str(target.id)),
                metadata={
                    "product_id": str(product.id),
                    "previous_assignment_id": (None if previous_id is None else str(previous_id)),
                },
            )
        )
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        _raise_for_integrity(exc)
    return target


def handle_set_product_unit_active(
    session: SASession,
    context: AuthorizationContext,
    *,
    product_id: uuid.UUID,
    assignment_id: uuid.UUID,
    active: bool,
) -> ProductUnit:
    if not context.has(perms.PRODUCT_UNITS_MANAGE):
        raise AuthorizationDeniedError()
    require_active_organization(session, context.org_id)
    product = _locked_active_product(session, context, product_id)
    repo = ProductUnitRepository(session)
    if repo.get_in_product(assignment_id, product.id, context.org_id) is None:
        raise ProductUnitNotFoundError()
    row = repo.get_for_update(assignment_id)
    if row is None:
        raise ProductUnitNotFoundError()
    if row.is_active == active:
        return row
    if not active and row.is_base:
        raise ProductUnitInvalidError("Switch the base unit before deactivating this assignment.")
    if active:
        unit = _active_unit(session, row.unit_id, context.org_id)
        base_dim = _base_dimension(session, repo, product.id, context.org_id)
        if base_dim is not None and unit.dimension_code != base_dim:
            raise ProductUnitInvalidError("Unit dimension differs from the product base dimension.")
    row.is_active = active
    row.updated_by_id = context.user_id
    if not active:
        row.deactivated_at = datetime.now(UTC)
    AuditRecorder(session).record(
        user_action_spec(
            action=MDM_PRODUCT_UNIT_REACTIVATED if active else MDM_PRODUCT_UNIT_DEACTIVATED,
            category=CATEGORY_BUSINESS,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=AuditResource(type="product_unit", id=str(row.id)),
            metadata={"product_id": str(product.id)},
        )
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        _raise_for_integrity(exc)
    return row
