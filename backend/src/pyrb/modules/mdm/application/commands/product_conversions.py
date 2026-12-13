"""Product-specific packaging conversions. Product-scoped bridges (may cross
dimensions); NEVER universal factors. Factor immutable (trigger); history via
soft-deactivation + partial unique active pair."""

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
from pyrb.modules.mdm.application import uom_permissions as perms
from pyrb.modules.mdm.application import uom_rules as rules
from pyrb.modules.mdm.application.product_errors import ProductInactiveError, ProductNotFoundError
from pyrb.modules.mdm.application.uom_errors import (
    ProductConversionConflictError,
    ProductConversionInvalidError,
    ProductConversionNotFoundError,
    UnitInactiveError,
    UnitNotFoundError,
)
from pyrb.modules.mdm.infrastructure.product_models import Product
from pyrb.modules.mdm.infrastructure.product_repositories import ProductRepository
from pyrb.modules.mdm.infrastructure.uom_models import ProductUnitConversion, UnitOfMeasure
from pyrb.modules.mdm.infrastructure.uom_repositories import (
    ProductConversionRepository,
    UnitRepository,
)
from pyrb.platform.audit.catalogue import (
    CATEGORY_BUSINESS,
    MDM_PRODUCT_CONVERSION_CREATED,
    MDM_PRODUCT_CONVERSION_DEACTIVATED,
    MDM_PRODUCT_CONVERSION_REACTIVATED,
)
from pyrb.platform.audit.context import AuditResource
from pyrb.platform.audit.service import AuditRecorder, user_action_spec
from pyrb.platform.errors import integrity_constraint_name
from pyrb.platform.ids import uuid7

_ACTIVE_PAIR_UQ = "uq_product_unit_conversion_active_pair"


def _raise_for_integrity(exc: IntegrityError) -> None:
    if integrity_constraint_name(exc) == _ACTIVE_PAIR_UQ:
        raise ProductConversionConflictError() from exc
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


def handle_create_product_conversion(
    session: SASession,
    context: AuthorizationContext,
    *,
    product_id: uuid.UUID,
    from_unit_id: uuid.UUID,
    to_unit_id: uuid.UUID,
    factor: Any,
) -> ProductUnitConversion:
    if not context.has(perms.PRODUCT_CONVERSIONS_MANAGE):
        raise AuthorizationDeniedError()
    require_active_organization(session, context.org_id)
    product = _locked_active_product(session, context, product_id)
    if from_unit_id == to_unit_id:
        raise ProductConversionInvalidError("Source and target units must differ.")
    source = _active_unit(session, from_unit_id, context.org_id)
    target = _active_unit(session, to_unit_id, context.org_id)
    cleaned_factor = rules.validate_factor(factor)
    repo = ProductConversionRepository(session)
    if repo.active_pair(product.id, source.id, target.id) is not None:
        raise ProductConversionConflictError()
    row = ProductUnitConversion(
        id=uuid7(),
        organization_id=context.org_id,
        product_id=product.id,
        from_unit_id=source.id,
        to_unit_id=target.id,
        factor=cleaned_factor,
        is_active=True,
        created_by_id=context.user_id,
        updated_by_id=context.user_id,
    )
    repo.add(row)
    AuditRecorder(session).record(
        user_action_spec(
            action=MDM_PRODUCT_CONVERSION_CREATED,
            category=CATEGORY_BUSINESS,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=AuditResource(type="product_unit_conversion", id=str(row.id)),
            metadata={
                "product_id": str(product.id),
                "from_unit_code": source.code,
                "to_unit_code": target.code,
                "factor": str(cleaned_factor),
            },
        )
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        _raise_for_integrity(exc)
    return row


def handle_set_product_conversion_active(
    session: SASession,
    context: AuthorizationContext,
    *,
    product_id: uuid.UUID,
    conversion_id: uuid.UUID,
    active: bool,
) -> ProductUnitConversion:
    if not context.has(perms.PRODUCT_CONVERSIONS_MANAGE):
        raise AuthorizationDeniedError()
    require_active_organization(session, context.org_id)
    product = _locked_active_product(session, context, product_id)
    repo = ProductConversionRepository(session)
    if repo.get_in_product(conversion_id, product.id, context.org_id) is None:
        raise ProductConversionNotFoundError()
    row = repo.get_for_update(conversion_id)
    if row is None:
        raise ProductConversionNotFoundError()
    if row.is_active == active:
        return row
    if active:
        _active_unit(session, row.from_unit_id, context.org_id)
        _active_unit(session, row.to_unit_id, context.org_id)
    row.is_active = active
    row.updated_by_id = context.user_id
    if not active:
        row.deactivated_at = datetime.now(UTC)
    AuditRecorder(session).record(
        user_action_spec(
            action=(
                MDM_PRODUCT_CONVERSION_REACTIVATED if active else MDM_PRODUCT_CONVERSION_DEACTIVATED
            ),
            category=CATEGORY_BUSINESS,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=AuditResource(type="product_unit_conversion", id=str(row.id)),
            metadata={"product_id": str(product.id)},
        )
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        _raise_for_integrity(exc)
    return row
