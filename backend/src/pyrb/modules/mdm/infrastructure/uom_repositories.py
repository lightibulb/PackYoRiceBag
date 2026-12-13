"""P2.3 repositories. Org-scoped, never committing. Lock order: org FOR SHARE
(require_active_organization) -> [provision advisory lock] -> unit row /
product row FOR UPDATE -> assignment/conversion row FOR UPDATE."""

from __future__ import annotations

import uuid

from sqlalchemy import select, text
from sqlalchemy.orm import Session as SASession

from pyrb.modules.mdm.infrastructure.uom_models import (
    ProductUnit,
    ProductUnitConversion,
    UnitOfMeasure,
)


def lock_uom_provisioning(session: SASession, org_id: uuid.UUID) -> None:
    session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:lock_key)::bigint)"),
        {"lock_key": f"mdm.uom_provision:{org_id}"},
    )


class UnitRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get_in_org(self, unit_id: uuid.UUID, org_id: uuid.UUID) -> UnitOfMeasure | None:
        stmt = select(UnitOfMeasure).where(
            UnitOfMeasure.id == unit_id, UnitOfMeasure.organization_id == org_id
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_for_update(self, unit_id: uuid.UUID, org_id: uuid.UUID) -> UnitOfMeasure | None:
        stmt = (
            select(UnitOfMeasure)
            .where(UnitOfMeasure.id == unit_id, UnitOfMeasure.organization_id == org_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def codes_in_org(self, org_id: uuid.UUID) -> set[str]:
        stmt = select(UnitOfMeasure.code).where(UnitOfMeasure.organization_id == org_id)
        return set(self._session.execute(stmt).scalars().all())

    def by_ids(self, org_id: uuid.UUID, unit_ids: list[uuid.UUID]) -> list[UnitOfMeasure]:
        if not unit_ids:
            return []
        stmt = select(UnitOfMeasure).where(
            UnitOfMeasure.organization_id == org_id, UnitOfMeasure.id.in_(unit_ids)
        )
        return list(self._session.execute(stmt).scalars().all())

    def list_in_org(
        self,
        org_id: uuid.UUID,
        *,
        dimension_code: str | None,
        is_active: bool | None,
        limit: int,
        offset: int,
    ) -> list[UnitOfMeasure]:
        stmt = select(UnitOfMeasure).where(UnitOfMeasure.organization_id == org_id)
        if dimension_code is not None:
            stmt = stmt.where(UnitOfMeasure.dimension_code == dimension_code)
        if is_active is not None:
            stmt = stmt.where(UnitOfMeasure.is_active.is_(is_active))
        stmt = stmt.order_by(UnitOfMeasure.code, UnitOfMeasure.id).limit(limit).offset(offset)
        return list(self._session.execute(stmt).scalars().all())

    def is_referenced(self, unit_id: uuid.UUID) -> bool:
        """True when an ACTIVE product assignment or packaging conversion uses it.

        F5: the previous version compared column.parent (a Mapper) to a Table,
        which is never equal, so it applied a product_unit_conversion filter to
        a product_unit query (cartesian product) and could report an in-use
        unit as free. Each table is now queried explicitly.
        """
        stmt = (
            select(ProductUnit.id)
            .where(ProductUnit.unit_id == unit_id, ProductUnit.is_active.is_(True))
            .limit(1)
        )
        if self._session.execute(stmt).scalar_one_or_none() is not None:
            return True
        for column in (
            ProductUnitConversion.from_unit_id,
            ProductUnitConversion.to_unit_id,
        ):
            stmt = (
                select(ProductUnitConversion.id)
                .where(column == unit_id, ProductUnitConversion.is_active.is_(True))
                .limit(1)
            )
            if self._session.execute(stmt).scalar_one_or_none() is not None:
                return True
        return False

    def add(self, unit: UnitOfMeasure) -> None:
        self._session.add(unit)


class ProductUnitRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get_in_product(
        self, assignment_id: uuid.UUID, product_id: uuid.UUID, org_id: uuid.UUID
    ) -> ProductUnit | None:
        stmt = select(ProductUnit).where(
            ProductUnit.id == assignment_id,
            ProductUnit.product_id == product_id,
            ProductUnit.organization_id == org_id,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_pair(self, product_id: uuid.UUID, unit_id: uuid.UUID) -> ProductUnit | None:
        stmt = select(ProductUnit).where(
            ProductUnit.product_id == product_id, ProductUnit.unit_id == unit_id
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_for_update(self, assignment_id: uuid.UUID) -> ProductUnit | None:
        stmt = (
            select(ProductUnit)
            .where(ProductUnit.id == assignment_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def active_base(self, product_id: uuid.UUID) -> ProductUnit | None:
        stmt = select(ProductUnit).where(
            ProductUnit.product_id == product_id,
            ProductUnit.is_base.is_(True),
            ProductUnit.is_active.is_(True),
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def active_base_for_update(self, product_id: uuid.UUID) -> ProductUnit | None:
        stmt = (
            select(ProductUnit)
            .where(
                ProductUnit.product_id == product_id,
                ProductUnit.is_base.is_(True),
                ProductUnit.is_active.is_(True),
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def has_active(self, product_id: uuid.UUID) -> bool:
        stmt = (
            select(ProductUnit.id)
            .where(ProductUnit.product_id == product_id, ProductUnit.is_active.is_(True))
            .limit(1)
        )
        return self._session.execute(stmt).scalar_one_or_none() is not None

    def list_for_product(
        self, product_id: uuid.UUID, org_id: uuid.UUID, *, limit: int, offset: int
    ) -> list[ProductUnit]:
        stmt = (
            select(ProductUnit)
            .where(ProductUnit.product_id == product_id, ProductUnit.organization_id == org_id)
            .order_by(ProductUnit.created_at, ProductUnit.id)
            .limit(limit)
            .offset(offset)
        )
        return list(self._session.execute(stmt).scalars().all())

    def add(self, row: ProductUnit) -> None:
        self._session.add(row)


class ProductConversionRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get_in_product(
        self, conversion_id: uuid.UUID, product_id: uuid.UUID, org_id: uuid.UUID
    ) -> ProductUnitConversion | None:
        stmt = select(ProductUnitConversion).where(
            ProductUnitConversion.id == conversion_id,
            ProductUnitConversion.product_id == product_id,
            ProductUnitConversion.organization_id == org_id,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_for_update(self, conversion_id: uuid.UUID) -> ProductUnitConversion | None:
        stmt = (
            select(ProductUnitConversion)
            .where(ProductUnitConversion.id == conversion_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def active_pair(
        self, product_id: uuid.UUID, from_unit_id: uuid.UUID, to_unit_id: uuid.UUID
    ) -> ProductUnitConversion | None:
        stmt = select(ProductUnitConversion).where(
            ProductUnitConversion.product_id == product_id,
            ProductUnitConversion.from_unit_id == from_unit_id,
            ProductUnitConversion.to_unit_id == to_unit_id,
            ProductUnitConversion.is_active.is_(True),
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def list_for_product(
        self, product_id: uuid.UUID, org_id: uuid.UUID, *, limit: int, offset: int
    ) -> list[ProductUnitConversion]:
        stmt = (
            select(ProductUnitConversion)
            .where(
                ProductUnitConversion.product_id == product_id,
                ProductUnitConversion.organization_id == org_id,
            )
            .order_by(ProductUnitConversion.created_at, ProductUnitConversion.id)
            .limit(limit)
            .offset(offset)
        )
        return list(self._session.execute(stmt).scalars().all())

    def add(self, row: ProductUnitConversion) -> None:
        self._session.add(row)
