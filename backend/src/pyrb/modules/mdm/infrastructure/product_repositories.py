"""P2.2 repositories. Named-intent, org-scoped, NEVER committing (P0.1 rule 22).

Locking (ADR-009): single-table key FOR UPDATE with populate_existing=True.
Canonical order: org.organization FOR SHARE (require_active_organization) ->
[category advisory lock] -> product/category/attribute/variant row -> value row.

Category hierarchy mutations take an ORGANIZATION-scoped advisory transaction
lock because cycle/depth is a hierarchy-wide invariant, not a single-row one
(ADR-022 D5 precedent; recorded as P22-02).
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import Select, select, text
from sqlalchemy.orm import Session as SASession

from pyrb.modules.mdm.infrastructure.product_models import (
    Product,
    ProductAttribute,
    ProductCategory,
    ProductVariant,
    ProductVariantAttribute,
)
from pyrb.modules.mdm.infrastructure.repositories import escape_like

PRODUCT_SORT_COLUMNS = {
    "code": Product.code,
    "name": Product.name,
    "created_at": Product.created_at,
}


def lock_category_hierarchy(session: SASession, org_id: uuid.UUID) -> None:
    """Transaction-scoped advisory lock; released at commit/rollback."""
    session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:lock_key)::bigint)"),
        {"lock_key": f"mdm.product_category:{org_id}"},
    )


class ProductCategoryRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get_in_org(self, category_id: uuid.UUID, org_id: uuid.UUID) -> ProductCategory | None:
        stmt = select(ProductCategory).where(
            ProductCategory.id == category_id, ProductCategory.organization_id == org_id
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_for_update(self, category_id: uuid.UUID, org_id: uuid.UUID) -> ProductCategory | None:
        stmt = (
            select(ProductCategory)
            .where(ProductCategory.id == category_id, ProductCategory.organization_id == org_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def ancestor_ids(self, category_id: uuid.UUID, org_id: uuid.UUID) -> list[uuid.UUID]:
        """Walk parents. Caller holds the hierarchy advisory lock."""
        out: list[uuid.UUID] = []
        current = self.get_in_org(category_id, org_id)
        while current is not None and current.parent_id is not None:
            if current.parent_id in out or current.parent_id == category_id:
                break
            out.append(current.parent_id)
            current = self.get_in_org(current.parent_id, org_id)
        return out

    def has_active_children(self, category_id: uuid.UUID) -> bool:
        stmt = (
            select(ProductCategory.id)
            .where(
                ProductCategory.parent_id == category_id,
                ProductCategory.status == "active",
            )
            .limit(1)
        )
        return self._session.execute(stmt).scalar_one_or_none() is not None

    def list_in_org(
        self, org_id: uuid.UUID, *, status: str | None, limit: int, offset: int
    ) -> list[ProductCategory]:
        stmt = select(ProductCategory).where(ProductCategory.organization_id == org_id)
        if status is not None:
            stmt = stmt.where(ProductCategory.status == status)
        stmt = stmt.order_by(ProductCategory.code, ProductCategory.id).limit(limit).offset(offset)
        return list(self._session.execute(stmt).scalars().all())

    def add(self, category: ProductCategory) -> None:
        self._session.add(category)


class ProductRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get_in_org(self, product_id: uuid.UUID, org_id: uuid.UUID) -> Product | None:
        stmt = select(Product).where(Product.id == product_id, Product.organization_id == org_id)
        return self._session.execute(stmt).scalar_one_or_none()

    def get_for_update(self, product_id: uuid.UUID, org_id: uuid.UUID) -> Product | None:
        stmt = (
            select(Product)
            .where(Product.id == product_id, Product.organization_id == org_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def find_by_normalized_name(
        self, org_id: uuid.UUID, name_key: str, *, limit: int = 5
    ) -> list[Product]:
        stmt = (
            select(Product)
            .where(Product.organization_id == org_id, Product.name_normalized == name_key)
            .order_by(Product.id)
            .limit(limit)
        )
        return list(self._session.execute(stmt).scalars().all())

    def list_in_org(
        self,
        org_id: uuid.UUID,
        *,
        q: str | None,
        product_type: str | None,
        category_id: uuid.UUID | None,
        status: str | None,
        sort_by: str,
        descending: bool,
        limit: int,
        offset: int,
    ) -> list[Product]:
        stmt: Select[Any] = select(Product).where(Product.organization_id == org_id)
        if q is not None:
            pattern = f"%{escape_like(q)}%"
            stmt = stmt.where(
                Product.name.ilike(pattern, escape="\\") | Product.code.ilike(pattern, escape="\\")
            )
        if product_type is not None:
            stmt = stmt.where(Product.product_type == product_type)
        if category_id is not None:
            stmt = stmt.where(Product.category_id == category_id)
        if status is not None:
            stmt = stmt.where(Product.status == status)
        column = PRODUCT_SORT_COLUMNS[sort_by]
        ordering = column.desc() if descending else column.asc()
        stmt = stmt.order_by(ordering, Product.id).limit(limit).offset(offset)
        return list(self._session.execute(stmt).scalars().all())

    def add(self, product: Product) -> None:
        self._session.add(product)


class ProductAttributeRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get_in_org(self, attribute_id: uuid.UUID, org_id: uuid.UUID) -> ProductAttribute | None:
        stmt = select(ProductAttribute).where(
            ProductAttribute.id == attribute_id, ProductAttribute.organization_id == org_id
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_for_update(self, attribute_id: uuid.UUID, org_id: uuid.UUID) -> ProductAttribute | None:
        stmt = (
            select(ProductAttribute)
            .where(ProductAttribute.id == attribute_id, ProductAttribute.organization_id == org_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def by_ids(self, org_id: uuid.UUID, attribute_ids: list[uuid.UUID]) -> list[ProductAttribute]:
        if not attribute_ids:
            return []
        stmt = select(ProductAttribute).where(
            ProductAttribute.organization_id == org_id,
            ProductAttribute.id.in_(attribute_ids),
        )
        return list(self._session.execute(stmt).scalars().all())

    def list_in_org(
        self, org_id: uuid.UUID, *, is_active: bool | None, limit: int, offset: int
    ) -> list[ProductAttribute]:
        stmt = select(ProductAttribute).where(ProductAttribute.organization_id == org_id)
        if is_active is not None:
            stmt = stmt.where(ProductAttribute.is_active.is_(is_active))
        stmt = stmt.order_by(ProductAttribute.code, ProductAttribute.id).limit(limit).offset(offset)
        return list(self._session.execute(stmt).scalars().all())

    def add(self, attribute: ProductAttribute) -> None:
        self._session.add(attribute)


class ProductVariantRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get_in_product(
        self, variant_id: uuid.UUID, product_id: uuid.UUID, org_id: uuid.UUID
    ) -> ProductVariant | None:
        stmt = select(ProductVariant).where(
            ProductVariant.id == variant_id,
            ProductVariant.product_id == product_id,
            ProductVariant.organization_id == org_id,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_for_update(self, variant_id: uuid.UUID) -> ProductVariant | None:
        stmt = (
            select(ProductVariant)
            .where(ProductVariant.id == variant_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def list_for_product(
        self, product_id: uuid.UUID, org_id: uuid.UUID, *, limit: int, offset: int
    ) -> list[ProductVariant]:
        stmt = (
            select(ProductVariant)
            .where(
                ProductVariant.product_id == product_id,
                ProductVariant.organization_id == org_id,
            )
            .order_by(ProductVariant.code, ProductVariant.id)
            .limit(limit)
            .offset(offset)
        )
        return list(self._session.execute(stmt).scalars().all())

    def add(self, variant: ProductVariant) -> None:
        self._session.add(variant)


class ProductVariantAttributeRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def list_for_variant(self, variant_id: uuid.UUID) -> list[ProductVariantAttribute]:
        stmt = (
            select(ProductVariantAttribute)
            .where(ProductVariantAttribute.variant_id == variant_id)
            .order_by(ProductVariantAttribute.attribute_id)
        )
        return list(self._session.execute(stmt).scalars().all())

    def get_for_update(
        self, variant_id: uuid.UUID, attribute_id: uuid.UUID
    ) -> ProductVariantAttribute | None:
        stmt = (
            select(ProductVariantAttribute)
            .where(
                ProductVariantAttribute.variant_id == variant_id,
                ProductVariantAttribute.attribute_id == attribute_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def add(self, row: ProductVariantAttribute) -> None:
        self._session.add(row)
