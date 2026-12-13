"""P2.3 read services and view builders.

Application owns the infrastructure import so routes stay thin (P0.2 D6).
Conversion is a read-only computation: no commit, no audit per P1.4 read
policy. Every read is organization-bounded; a foreign resource is
indistinguishable from a missing one.
"""

from __future__ import annotations

import uuid
from decimal import Decimal

from sqlalchemy.orm import Session as SASession

from pyrb.modules.mdm.application.product_errors import ProductNotFoundError
from pyrb.modules.mdm.application.uom_catalogue import (
    CANONICAL_BY_DIMENSION,
    DIMENSION_CODES,
)
from pyrb.modules.mdm.application.uom_dto import (
    ConversionView,
    DimensionView,
    ProductConversionView,
    ProductUnitView,
    UnitView,
)
from pyrb.modules.mdm.application.uom_errors import (
    ConversionIncompatibleError,
    UnitInactiveError,
    UnitNotFoundError,
)
from pyrb.modules.mdm.application.uom_rules import (
    convert,
    require_dimension,
    validate_quantity,
)
from pyrb.modules.mdm.infrastructure.product_repositories import ProductRepository
from pyrb.modules.mdm.infrastructure.uom_models import UnitOfMeasure
from pyrb.modules.mdm.infrastructure.uom_repositories import (
    ProductConversionRepository,
    ProductUnitRepository,
    UnitRepository,
)


def unit_view(row: UnitOfMeasure) -> UnitView:
    return UnitView(
        id=row.id,
        code=row.code,
        name=row.name,
        symbol=row.symbol,
        dimension_code=row.dimension_code,
        factor_to_canonical=Decimal(row.factor_to_canonical),
        is_canonical=row.is_canonical,
        is_system_defined=row.is_system_defined,
        is_active=row.is_active,
        created_at=row.created_at,
        updated_at=row.updated_at,
        deactivated_at=row.deactivated_at,
    )


def list_dimensions() -> list[DimensionView]:
    return [
        DimensionView(code=code, canonical_unit_code=CANONICAL_BY_DIMENSION[code])
        for code in sorted(DIMENSION_CODES)
    ]


def get_unit(
    session: SASession,
    unit_id: uuid.UUID,
    org_id: uuid.UUID,
) -> UnitView | None:
    row = UnitRepository(session).get_in_org(unit_id, org_id)
    return None if row is None else unit_view(row)


def list_units(
    session: SASession,
    org_id: uuid.UUID,
    *,
    dimension_code: str | None = None,
    is_active: bool | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[UnitView]:
    if dimension_code is not None:
        require_dimension(dimension_code)
    rows = UnitRepository(session).list_in_org(
        org_id,
        dimension_code=dimension_code,
        is_active=is_active,
        limit=limit,
        offset=offset,
    )
    return [unit_view(row) for row in rows]


def _active_unit(
    session: SASession,
    unit_id: uuid.UUID,
    org_id: uuid.UUID,
) -> UnitOfMeasure:
    row = UnitRepository(session).get_in_org(unit_id, org_id)
    if row is None:
        raise UnitNotFoundError()
    if not row.is_active:
        raise UnitInactiveError()
    return row


def convert_quantity(
    session: SASession,
    org_id: uuid.UUID,
    *,
    source_unit_id: uuid.UUID,
    target_unit_id: uuid.UUID,
    quantity: Decimal | str | int,
) -> ConversionView:
    """Public deterministic conversion facade for later modules.

    Both units must be active and share a dimension. The service never trusts
    client-supplied factors for universal conversions: factors come from the
    organization's unit definitions.
    """
    q = validate_quantity(quantity)
    source = _active_unit(session, source_unit_id, org_id)
    target = _active_unit(session, target_unit_id, org_id)
    if source.dimension_code != target.dimension_code:
        raise ConversionIncompatibleError()

    outcome = convert(
        q,
        source.factor_to_canonical,
        target.factor_to_canonical,
    )
    return ConversionView(
        source_unit_id=source.id,
        source_unit_code=source.code,
        target_unit_id=target.id,
        target_unit_code=target.code,
        dimension_code=source.dimension_code,
        quantity=q,
        factor_source=Decimal(source.factor_to_canonical),
        factor_target=Decimal(target.factor_to_canonical),
        result=outcome.result,
        canonical_result=outcome.canonical_result,
        result_rounded=outcome.result_rounded,
        canonical_rounded=outcome.canonical_rounded,
        scale=outcome.scale,
        rounding_mode=outcome.rounding_mode,
    )


def _require_product(
    session: SASession,
    product_id: uuid.UUID,
    org_id: uuid.UUID,
) -> None:
    if ProductRepository(session).get_in_org(product_id, org_id) is None:
        raise ProductNotFoundError()


def list_product_units(
    session: SASession,
    org_id: uuid.UUID,
    product_id: uuid.UUID,
    *,
    limit: int,
    offset: int,
) -> list[ProductUnitView]:
    _require_product(session, product_id, org_id)
    rows = ProductUnitRepository(session).list_for_product(
        product_id,
        org_id,
        limit=limit,
        offset=offset,
    )
    units = {
        unit.id: unit for unit in UnitRepository(session).by_ids(org_id, [r.unit_id for r in rows])
    }
    out: list[ProductUnitView] = []
    for row in rows:
        unit = units.get(row.unit_id)
        if unit is None:
            continue
        out.append(
            ProductUnitView(
                id=row.id,
                product_id=row.product_id,
                unit_id=row.unit_id,
                unit_code=unit.code,
                unit_name=unit.name,
                dimension_code=unit.dimension_code,
                factor_to_canonical=Decimal(unit.factor_to_canonical),
                is_base=row.is_base,
                is_active=row.is_active,
                created_at=row.created_at,
                updated_at=row.updated_at,
            )
        )
    return out


def get_product_base_unit(
    session: SASession,
    org_id: uuid.UUID,
    product_id: uuid.UUID,
) -> ProductUnitView | None:
    """Facade for later modules: the product's active base unit, or None."""
    _require_product(session, product_id, org_id)
    row = ProductUnitRepository(session).active_base(product_id)
    if row is None:
        return None
    unit = UnitRepository(session).get_in_org(row.unit_id, org_id)
    if unit is None:
        return None
    return ProductUnitView(
        id=row.id,
        product_id=row.product_id,
        unit_id=row.unit_id,
        unit_code=unit.code,
        unit_name=unit.name,
        dimension_code=unit.dimension_code,
        factor_to_canonical=Decimal(unit.factor_to_canonical),
        is_base=row.is_base,
        is_active=row.is_active,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def list_product_conversions(
    session: SASession,
    org_id: uuid.UUID,
    product_id: uuid.UUID,
    *,
    limit: int,
    offset: int,
) -> list[ProductConversionView]:
    _require_product(session, product_id, org_id)
    rows = ProductConversionRepository(session).list_for_product(
        product_id,
        org_id,
        limit=limit,
        offset=offset,
    )
    ids = [r.from_unit_id for r in rows] + [r.to_unit_id for r in rows]
    units = {unit.id: unit for unit in UnitRepository(session).by_ids(org_id, ids)}
    out: list[ProductConversionView] = []
    for row in rows:
        source = units.get(row.from_unit_id)
        target = units.get(row.to_unit_id)
        if source is None or target is None:
            continue
        out.append(
            ProductConversionView(
                id=row.id,
                product_id=row.product_id,
                from_unit_id=row.from_unit_id,
                from_unit_code=source.code,
                to_unit_id=row.to_unit_id,
                to_unit_code=target.code,
                factor=Decimal(row.factor),
                is_active=row.is_active,
                created_at=row.created_at,
                updated_at=row.updated_at,
                deactivated_at=row.deactivated_at,
            )
        )
    return out


def get_product_unit_view(
    session: SASession,
    org_id: uuid.UUID,
    product_id: uuid.UUID,
    assignment_id: uuid.UUID,
) -> ProductUnitView | None:
    """Keyed read. Never scan a page to find one id (P22-13 class)."""
    _require_product(session, product_id, org_id)
    row = ProductUnitRepository(session).get_in_product(
        assignment_id,
        product_id,
        org_id,
    )
    if row is None:
        return None
    unit = UnitRepository(session).get_in_org(row.unit_id, org_id)
    if unit is None:
        return None
    return ProductUnitView(
        id=row.id,
        product_id=row.product_id,
        unit_id=row.unit_id,
        unit_code=unit.code,
        unit_name=unit.name,
        dimension_code=unit.dimension_code,
        factor_to_canonical=Decimal(unit.factor_to_canonical),
        is_base=row.is_base,
        is_active=row.is_active,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def get_product_conversion_view(
    session: SASession,
    org_id: uuid.UUID,
    product_id: uuid.UUID,
    conversion_id: uuid.UUID,
) -> ProductConversionView | None:
    """Keyed read. Never scan a page to find one id (P22-13 class)."""
    _require_product(session, product_id, org_id)
    row = ProductConversionRepository(session).get_in_product(
        conversion_id,
        product_id,
        org_id,
    )
    if row is None:
        return None
    source = UnitRepository(session).get_in_org(row.from_unit_id, org_id)
    target = UnitRepository(session).get_in_org(row.to_unit_id, org_id)
    if source is None or target is None:
        return None
    return ProductConversionView(
        id=row.id,
        product_id=row.product_id,
        from_unit_id=row.from_unit_id,
        from_unit_code=source.code,
        to_unit_id=row.to_unit_id,
        to_unit_code=target.code,
        factor=Decimal(row.factor),
        is_active=row.is_active,
        created_at=row.created_at,
        updated_at=row.updated_at,
        deactivated_at=row.deactivated_at,
    )
