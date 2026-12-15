"""P2.5 read-only governance lookups. Org-scoped, never committing.

Code lookups are the ONLY way an import resolves a reference, so a file can
never name another tenant's UUID.

F3: reference resolution uses the active_* lookups; the status-agnostic lookups
are IDENTITY probes for already_exists classification. Collapsing them would
make preview report 'new' while execution reported 'already exists'.

P2R-14: export_rows gives each branch its OWN statement variable. The SQLAlchemy
mypy plugin types Select over the selected column types, so a single annotated
shared variable cannot hold different arities. No Any escape hatch is used.
"""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session as SASession
from sqlalchemy.orm import aliased

from pyrb.modules.mdm.infrastructure.models import Party, PartyRole
from pyrb.modules.mdm.infrastructure.product_models import (
    Product,
    ProductAttribute,
    ProductCategory,
)
from pyrb.modules.mdm.infrastructure.uom_models import (
    ProductUnit,
    ProductUnitConversion,
    UnitOfMeasure,
)


class GovernanceRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def category_id_by_code(self, org_id: uuid.UUID, code: str) -> uuid.UUID | None:
        stmt = select(ProductCategory.id).where(
            ProductCategory.organization_id == org_id,
            ProductCategory.code == code.strip().upper(),
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def product_id_by_code(self, org_id: uuid.UUID, code: str) -> uuid.UUID | None:
        stmt = select(Product.id).where(
            Product.organization_id == org_id, Product.code == code.strip().upper()
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def unit_id_by_code(self, org_id: uuid.UUID, code: str) -> uuid.UUID | None:
        stmt = select(UnitOfMeasure.id).where(
            UnitOfMeasure.organization_id == org_id,
            UnitOfMeasure.code == code.strip().upper(),
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def active_category_id_by_code(self, org_id: uuid.UUID, code: str) -> uuid.UUID | None:
        """Reference resolution: ACTIVE categories only (F3)."""
        stmt = select(ProductCategory.id).where(
            ProductCategory.organization_id == org_id,
            ProductCategory.code == code.strip().upper(),
            ProductCategory.status == "active",
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def active_product_id_by_code(self, org_id: uuid.UUID, code: str) -> uuid.UUID | None:
        """Reference resolution: ACTIVE products only (F3)."""
        stmt = select(Product.id).where(
            Product.organization_id == org_id,
            Product.code == code.strip().upper(),
            Product.status == "active",
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def active_unit_id_by_code(self, org_id: uuid.UUID, code: str) -> uuid.UUID | None:
        """Reference resolution: ACTIVE units only (F3)."""
        stmt = select(UnitOfMeasure.id).where(
            UnitOfMeasure.organization_id == org_id,
            UnitOfMeasure.code == code.strip().upper(),
            UnitOfMeasure.is_active.is_(True),
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def attribute_id_by_code(self, org_id: uuid.UUID, code: str) -> uuid.UUID | None:
        stmt = select(ProductAttribute.id).where(
            ProductAttribute.organization_id == org_id,
            ProductAttribute.code == code.strip().lower(),
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def party_id_by_external_ref(self, org_id: uuid.UUID, ref: str) -> uuid.UUID | None:
        stmt = select(Party.id).where(
            Party.organization_id == org_id, Party.external_ref == ref.strip()
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def product_unit_pair(
        self, org_id: uuid.UUID, product_id: uuid.UUID, unit_id: uuid.UUID
    ) -> uuid.UUID | None:
        stmt = select(ProductUnit.id).where(
            ProductUnit.organization_id == org_id,
            ProductUnit.product_id == product_id,
            ProductUnit.unit_id == unit_id,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def active_conversion_pair(
        self,
        org_id: uuid.UUID,
        product_id: uuid.UUID,
        from_unit_id: uuid.UUID,
        to_unit_id: uuid.UUID,
    ) -> uuid.UUID | None:
        stmt = select(ProductUnitConversion.id).where(
            ProductUnitConversion.organization_id == org_id,
            ProductUnitConversion.product_id == product_id,
            ProductUnitConversion.from_unit_id == from_unit_id,
            ProductUnitConversion.to_unit_id == to_unit_id,
            ProductUnitConversion.is_active.is_(True),
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def duplicate_party_names(self, org_id: uuid.UUID, limit: int) -> list[Party]:
        grouped = (
            select(Party.display_name_normalized)
            .where(Party.organization_id == org_id)
            .group_by(Party.display_name_normalized)
            .having(func.count(Party.id) > 1)
            .limit(limit)
            .subquery()
        )
        stmt = (
            select(Party)
            .join(
                grouped,
                Party.display_name_normalized == grouped.c.display_name_normalized,
            )
            .where(Party.organization_id == org_id)
            .order_by(Party.display_name_normalized, Party.id)
            .limit(limit)
        )
        return list(self._session.execute(stmt).scalars().all())

    def duplicate_product_names(self, org_id: uuid.UUID, limit: int) -> list[Product]:
        grouped = (
            select(Product.name_normalized)
            .where(Product.organization_id == org_id)
            .group_by(Product.name_normalized)
            .having(func.count(Product.id) > 1)
            .limit(limit)
            .subquery()
        )
        stmt = (
            select(Product)
            .join(grouped, Product.name_normalized == grouped.c.name_normalized)
            .where(Product.organization_id == org_id)
            .order_by(Product.name_normalized, Product.id)
            .limit(limit)
        )
        return list(self._session.execute(stmt).scalars().all())

    def products_on_inactive_category(
        self, org_id: uuid.UUID, limit: int
    ) -> list[tuple[Product, ProductCategory]]:
        stmt = (
            select(Product, ProductCategory)
            .join(ProductCategory, ProductCategory.id == Product.category_id)
            .where(
                Product.organization_id == org_id,
                Product.status == "active",
                ProductCategory.status != "active",
            )
            .order_by(Product.code, Product.id)
            .limit(limit)
        )
        return [(p, c) for p, c in self._session.execute(stmt).all()]

    def assignments_on_inactive_unit(
        self, org_id: uuid.UUID, limit: int
    ) -> list[tuple[ProductUnit, UnitOfMeasure]]:
        stmt = (
            select(ProductUnit, UnitOfMeasure)
            .join(UnitOfMeasure, UnitOfMeasure.id == ProductUnit.unit_id)
            .where(
                ProductUnit.organization_id == org_id,
                ProductUnit.is_active.is_(True),
                UnitOfMeasure.is_active.is_(False),
            )
            .order_by(ProductUnit.id)
            .limit(limit)
        )
        return [(row, unit) for row, unit in self._session.execute(stmt).all()]

    def active_products_without_unit(self, org_id: uuid.UUID, limit: int) -> list[Product]:
        stmt = (
            select(Product)
            .outerjoin(
                ProductUnit,
                (ProductUnit.product_id == Product.id) & ProductUnit.is_active.is_(True),
            )
            .where(Product.organization_id == org_id, Product.status == "active")
            .group_by(Product.id)
            .having(func.count(ProductUnit.id) == 0)
            .order_by(Product.code, Product.id)
            .limit(limit)
        )
        return list(self._session.execute(stmt).scalars().all())

    def active_parties_without_role(self, org_id: uuid.UUID, limit: int) -> list[Party]:
        stmt = (
            select(Party)
            .outerjoin(
                PartyRole,
                (PartyRole.party_id == Party.id) & PartyRole.is_active.is_(True),
            )
            .where(Party.organization_id == org_id, Party.status == "active")
            .group_by(Party.id)
            .having(func.count(PartyRole.id) == 0)
            .order_by(Party.display_name, Party.id)
            .limit(limit)
        )
        return list(self._session.execute(stmt).scalars().all())

    def export_rows(
        self, org_id: uuid.UUID, entity_type: str, limit: int, offset: int
    ) -> list[tuple[object, ...]]:
        """Emits the SAME columns, in the SAME order, as the import template.

        Each branch owns its statement variable (P2R-14): the mypy plugin types
        Select over the selected column types, so arities differ per branch.
        """
        if entity_type == "party":
            party_stmt = (
                select(
                    Party.party_type,
                    Party.display_name,
                    Party.external_ref,
                    Party.legal_name,
                    Party.trading_name,
                    Party.registration_number,
                )
                .where(Party.organization_id == org_id, Party.external_ref.is_not(None))
                .order_by(Party.external_ref, Party.id)
                .limit(limit)
                .offset(offset)
            )
            return [tuple(row) for row in self._session.execute(party_stmt).all()]

        if entity_type == "product_category":
            parent = aliased(ProductCategory)
            parent_code = (
                select(parent.code).where(parent.id == ProductCategory.parent_id).scalar_subquery()
            )
            category_stmt = (
                select(ProductCategory.code, ProductCategory.name, parent_code)
                .where(ProductCategory.organization_id == org_id)
                .order_by(ProductCategory.code, ProductCategory.id)
                .limit(limit)
                .offset(offset)
            )
            return [tuple(row) for row in self._session.execute(category_stmt).all()]

        if entity_type == "product_attribute":
            attribute_stmt = (
                select(
                    ProductAttribute.code,
                    ProductAttribute.name,
                    ProductAttribute.value_type,
                    ProductAttribute.is_variant_defining,
                    ProductAttribute.options,
                    ProductAttribute.min_value,
                    ProductAttribute.max_value,
                )
                .where(ProductAttribute.organization_id == org_id)
                .order_by(ProductAttribute.code, ProductAttribute.id)
                .limit(limit)
                .offset(offset)
            )
            return [tuple(row) for row in self._session.execute(attribute_stmt).all()]

        if entity_type == "unit":
            unit_stmt = (
                select(
                    UnitOfMeasure.code,
                    UnitOfMeasure.name,
                    UnitOfMeasure.dimension_code,
                    UnitOfMeasure.factor_to_canonical,
                    UnitOfMeasure.symbol,
                )
                .where(
                    UnitOfMeasure.organization_id == org_id,
                    UnitOfMeasure.is_system_defined.is_(False),
                )
                .order_by(UnitOfMeasure.code, UnitOfMeasure.id)
                .limit(limit)
                .offset(offset)
            )
            return [tuple(row) for row in self._session.execute(unit_stmt).all()]

        if entity_type == "product":
            category = aliased(ProductCategory)
            category_code = (
                select(category.code).where(category.id == Product.category_id).scalar_subquery()
            )
            product_stmt = (
                select(
                    Product.code,
                    Product.name,
                    Product.product_type,
                    Product.description,
                    category_code,
                    Product.brand_name,
                    Product.barcode,
                    Product.external_ref,
                )
                .where(Product.organization_id == org_id)
                .order_by(Product.code, Product.id)
                .limit(limit)
                .offset(offset)
            )
            return [tuple(row) for row in self._session.execute(product_stmt).all()]

        if entity_type == "product_unit":
            assignment_stmt = (
                select(Product.code, UnitOfMeasure.code)
                .join(ProductUnit, ProductUnit.product_id == Product.id)
                .join(UnitOfMeasure, UnitOfMeasure.id == ProductUnit.unit_id)
                .where(ProductUnit.organization_id == org_id)
                .order_by(Product.code, UnitOfMeasure.code, ProductUnit.id)
                .limit(limit)
                .offset(offset)
            )
            return [tuple(row) for row in self._session.execute(assignment_stmt).all()]

        source_unit = aliased(UnitOfMeasure)
        target_unit = aliased(UnitOfMeasure)
        conversion_stmt = (
            select(
                Product.code,
                source_unit.code,
                target_unit.code,
                ProductUnitConversion.factor,
            )
            .join(Product, Product.id == ProductUnitConversion.product_id)
            .join(source_unit, source_unit.id == ProductUnitConversion.from_unit_id)
            .join(target_unit, target_unit.id == ProductUnitConversion.to_unit_id)
            .where(ProductUnitConversion.organization_id == org_id)
            .order_by(
                Product.code,
                source_unit.code,
                target_unit.code,
                ProductUnitConversion.id,
            )
            .limit(limit)
            .offset(offset)
        )
        return [tuple(row) for row in self._session.execute(conversion_stmt).all()]
