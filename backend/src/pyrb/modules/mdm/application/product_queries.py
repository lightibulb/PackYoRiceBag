"""P2.2 read services and view builders. Application owns the infrastructure
import so routes stay thin (P0.2 D6). Every read is org-bounded; a foreign
resource is indistinguishable from a missing one. Duplicate detection is
ADVISORY. Variant lists omit attribute values to avoid N+1; detail includes them
via two bounded queries.
"""

from __future__ import annotations

import uuid
from decimal import Decimal

from sqlalchemy.orm import Session as SASession

from pyrb.modules.mdm.application.product_dto import (
    ProductAttributeView,
    ProductCategoryView,
    ProductDuplicateWarning,
    ProductVariantView,
    ProductView,
    VariantAttributeView,
)
from pyrb.modules.mdm.application.product_errors import (
    CategoryNotFoundError,
    ProductInvalidError,
    ProductNotFoundError,
    VariantNotFoundError,
)
from pyrb.modules.mdm.infrastructure.product_models import (
    Product,
    ProductAttribute,
    ProductCategory,
    ProductVariant,
)
from pyrb.modules.mdm.infrastructure.product_repositories import (
    PRODUCT_SORT_COLUMNS,
    ProductAttributeRepository,
    ProductCategoryRepository,
    ProductRepository,
    ProductVariantAttributeRepository,
    ProductVariantRepository,
)

MAX_WARNINGS = 5


def category_view(row: ProductCategory) -> ProductCategoryView:
    return ProductCategoryView(
        id=row.id,
        code=row.code,
        name=row.name,
        parent_id=row.parent_id,
        status=row.status,
        created_at=row.created_at,
        updated_at=row.updated_at,
        deactivated_at=row.deactivated_at,
    )


def product_view(row: Product) -> ProductView:
    return ProductView(
        id=row.id,
        code=row.code,
        name=row.name,
        description=row.description,
        product_type=row.product_type,
        category_id=row.category_id,
        brand_name=row.brand_name,
        barcode=row.barcode,
        external_ref=row.external_ref,
        status=row.status,
        created_at=row.created_at,
        updated_at=row.updated_at,
        deactivated_at=row.deactivated_at,
    )


def attribute_view(row: ProductAttribute) -> ProductAttributeView:
    options = None if row.options is None else tuple(dict(o) for o in row.options)
    return ProductAttributeView(
        id=row.id,
        code=row.code,
        name=row.name,
        value_type=row.value_type,
        is_variant_defining=row.is_variant_defining,
        options=options,
        min_value=None if row.min_value is None else Decimal(row.min_value),
        max_value=None if row.max_value is None else Decimal(row.max_value),
        is_active=row.is_active,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def variant_view(row: ProductVariant) -> ProductVariantView:
    return ProductVariantView(
        id=row.id,
        product_id=row.product_id,
        code=row.code,
        name=row.name,
        combination_key=row.combination_key,
        is_active=row.is_active,
        created_at=row.created_at,
        updated_at=row.updated_at,
        deactivated_at=row.deactivated_at,
    )


def get_product(session: SASession, product_id: uuid.UUID, org_id: uuid.UUID) -> ProductView | None:
    row = ProductRepository(session).get_in_org(product_id, org_id)
    return None if row is None else product_view(row)


def list_products(
    session: SASession,
    org_id: uuid.UUID,
    *,
    q: str | None = None,
    product_type: str | None = None,
    category_id: uuid.UUID | None = None,
    status: str | None = None,
    sort_by: str = "code",
    descending: bool = False,
    limit: int = 50,
    offset: int = 0,
) -> list[ProductView]:
    if sort_by not in PRODUCT_SORT_COLUMNS:
        raise ProductInvalidError("sort_by is not a whitelisted column.")
    rows = ProductRepository(session).list_in_org(
        org_id,
        q=q,
        product_type=product_type,
        category_id=category_id,
        status=status,
        sort_by=sort_by,
        descending=descending,
        limit=limit,
        offset=offset,
    )
    return [product_view(r) for r in rows]


def list_categories(
    session: SASession, org_id: uuid.UUID, *, status: str | None, limit: int, offset: int
) -> list[ProductCategoryView]:
    rows = ProductCategoryRepository(session).list_in_org(
        org_id, status=status, limit=limit, offset=offset
    )
    return [category_view(r) for r in rows]


def get_category(
    session: SASession, category_id: uuid.UUID, org_id: uuid.UUID
) -> ProductCategoryView | None:
    row = ProductCategoryRepository(session).get_in_org(category_id, org_id)
    return None if row is None else category_view(row)


def category_ancestors(
    session: SASession, category_id: uuid.UUID, org_id: uuid.UUID
) -> list[ProductCategoryView]:
    repo = ProductCategoryRepository(session)
    if repo.get_in_org(category_id, org_id) is None:
        raise CategoryNotFoundError()
    out: list[ProductCategoryView] = []
    for ancestor_id in repo.ancestor_ids(category_id, org_id):
        row = repo.get_in_org(ancestor_id, org_id)
        if row is not None:
            out.append(category_view(row))
    return out


def list_attributes(
    session: SASession, org_id: uuid.UUID, *, is_active: bool | None, limit: int, offset: int
) -> list[ProductAttributeView]:
    rows = ProductAttributeRepository(session).list_in_org(
        org_id, is_active=is_active, limit=limit, offset=offset
    )
    return [attribute_view(r) for r in rows]


def get_attribute(
    session: SASession, attribute_id: uuid.UUID, org_id: uuid.UUID
) -> ProductAttributeView | None:
    row = ProductAttributeRepository(session).get_in_org(attribute_id, org_id)
    return None if row is None else attribute_view(row)


def list_variants(
    session: SASession, org_id: uuid.UUID, product_id: uuid.UUID, *, limit: int, offset: int
) -> list[ProductVariantView]:
    if ProductRepository(session).get_in_org(product_id, org_id) is None:
        raise ProductNotFoundError()
    rows = ProductVariantRepository(session).list_for_product(
        product_id, org_id, limit=limit, offset=offset
    )
    return [variant_view(r) for r in rows]


def get_variant(
    session: SASession,
    org_id: uuid.UUID,
    product_id: uuid.UUID,
    variant_id: uuid.UUID,
) -> ProductVariantView | None:
    """Direct keyed variant read. Never scans a page of variants to find one id."""
    if ProductRepository(session).get_in_org(product_id, org_id) is None:
        raise ProductNotFoundError()
    row = ProductVariantRepository(session).get_in_product(variant_id, product_id, org_id)
    return None if row is None else variant_view(row)


def variant_attributes(
    session: SASession, org_id: uuid.UUID, product_id: uuid.UUID, variant_id: uuid.UUID
) -> list[VariantAttributeView]:
    if ProductRepository(session).get_in_org(product_id, org_id) is None:
        raise ProductNotFoundError()
    if ProductVariantRepository(session).get_in_product(variant_id, product_id, org_id) is None:
        raise VariantNotFoundError()
    rows = ProductVariantAttributeRepository(session).list_for_variant(variant_id)
    definitions = {
        d.id: d
        for d in ProductAttributeRepository(session).by_ids(org_id, [r.attribute_id for r in rows])
    }
    out: list[VariantAttributeView] = []
    for row in rows:
        definition = definitions.get(row.attribute_id)
        if definition is None:
            continue
        out.append(
            VariantAttributeView(
                attribute_id=definition.id,
                attribute_code=definition.code,
                attribute_name=definition.name,
                value_type=definition.value_type,
                is_variant_defining=definition.is_variant_defining,
                value_text=row.value_text,
                value_decimal=None if row.value_decimal is None else Decimal(row.value_decimal),
                value_integer=row.value_integer,
                value_boolean=row.value_boolean,
                value_enum=row.value_enum,
            )
        )
    return sorted(out, key=lambda v: v.attribute_code)


def duplicate_warnings(
    session: SASession,
    org_id: uuid.UUID,
    *,
    name_key: str,
    exclude_product_id: uuid.UUID | None = None,
) -> list[ProductDuplicateWarning]:
    out: list[ProductDuplicateWarning] = []
    for match in ProductRepository(session).find_by_normalized_name(org_id, name_key):
        if match.id != exclude_product_id:
            out.append(ProductDuplicateWarning(match.id, match.name, "name"))
    return out[:MAX_WARNINGS]
