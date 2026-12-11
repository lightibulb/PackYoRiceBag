"""Product commands. One transaction per handler (P0.1 rule 22).
AC-02 capability re-check; ADR-028 active-org policy (no mdm exemption).
Audit staged in the SAME transaction; recorder never flushes (P15-18).
Only known uniqueness constraints map to domain conflicts (P7).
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
from pyrb.modules.mdm.application import product_permissions as perms
from pyrb.modules.mdm.application import product_queries as queries
from pyrb.modules.mdm.application import product_rules as rules
from pyrb.modules.mdm.application import rules as text_rules
from pyrb.modules.mdm.application.product_dto import ProductDuplicateWarning
from pyrb.modules.mdm.application.product_errors import (
    CategoryInactiveError,
    CategoryNotFoundError,
    ProductConflictError,
    ProductInvalidError,
    ProductNotFoundError,
)
from pyrb.modules.mdm.infrastructure.product_models import Product
from pyrb.modules.mdm.infrastructure.product_repositories import (
    ProductCategoryRepository,
    ProductRepository,
)
from pyrb.platform.audit.catalogue import (
    CATEGORY_BUSINESS,
    MDM_PRODUCT_CREATED,
    MDM_PRODUCT_DEACTIVATED,
    MDM_PRODUCT_REACTIVATED,
    MDM_PRODUCT_UPDATED,
)
from pyrb.platform.audit.context import AuditResource
from pyrb.platform.audit.service import AuditRecorder, user_action_spec
from pyrb.platform.errors import integrity_constraint_name
from pyrb.platform.ids import uuid7

_PRODUCT_UQ = frozenset({"uq_product_org_code", "uq_product_org_external_ref"})
_UPDATABLE = frozenset(
    {"code", "name", "description", "category_id", "brand_name", "barcode", "external_ref"}
)


def _raise_for_integrity(exc: IntegrityError) -> None:
    if integrity_constraint_name(exc) in _PRODUCT_UQ:
        raise ProductConflictError() from exc
    raise exc


def _active_category(session: SASession, org_id: uuid.UUID, category_id: uuid.UUID) -> uuid.UUID:
    row = ProductCategoryRepository(session).get_in_org(category_id, org_id)
    if row is None:
        raise CategoryNotFoundError()
    if row.status != "active":
        raise CategoryInactiveError()
    return row.id


def handle_create_product(
    session: SASession,
    context: AuthorizationContext,
    *,
    code: str,
    name: str,
    product_type: str,
    description: str | None = None,
    category_id: uuid.UUID | None = None,
    brand_name: str | None = None,
    barcode: str | None = None,
    external_ref: str | None = None,
) -> tuple[Product, list[ProductDuplicateWarning]]:
    if not context.has(perms.PRODUCTS_CREATE):
        raise AuthorizationDeniedError()
    require_active_organization(session, context.org_id)
    cleaned_code = rules.normalize_code(
        code, field="code", max_length=40, error=ProductInvalidError
    )
    cleaned_name = rules.normalize_product_name(name)
    cleaned_type = rules.validate_product_type(product_type)
    cleaned_description = text_rules.normalize_optional_text(
        description, field="description", max_length=2000, error=ProductInvalidError
    )
    cleaned_brand = text_rules.normalize_optional_text(
        brand_name, field="brand_name", max_length=255, error=ProductInvalidError
    )
    cleaned_barcode = text_rules.normalize_optional_text(
        barcode, field="barcode", max_length=64, error=ProductInvalidError
    )
    cleaned_external = text_rules.normalize_optional_text(
        external_ref, field="external_ref", max_length=64, error=ProductInvalidError
    )
    resolved_category = (
        None if category_id is None else _active_category(session, context.org_id, category_id)
    )
    name_key = rules.normalized_name_key(cleaned_name)
    warnings = queries.duplicate_warnings(session, context.org_id, name_key=name_key)
    product = Product(
        id=uuid7(),
        organization_id=context.org_id,
        code=cleaned_code,
        name=cleaned_name,
        name_normalized=name_key,
        description=cleaned_description,
        product_type=cleaned_type,
        category_id=resolved_category,
        brand_name=cleaned_brand,
        barcode=cleaned_barcode,
        external_ref=cleaned_external,
        status="active",
        created_by_id=context.user_id,
        updated_by_id=context.user_id,
    )
    ProductRepository(session).add(product)
    AuditRecorder(session).record(
        user_action_spec(
            action=MDM_PRODUCT_CREATED,
            category=CATEGORY_BUSINESS,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=AuditResource(type="product", id=str(product.id)),
            metadata={"code": cleaned_code, "product_type": cleaned_type},
        )
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        _raise_for_integrity(exc)
    return product, warnings


def handle_update_product(
    session: SASession,
    context: AuthorizationContext,
    *,
    product_id: uuid.UUID,
    changes: dict[str, Any],
) -> Product:
    if not context.has(perms.PRODUCTS_UPDATE):
        raise AuthorizationDeniedError()
    require_active_organization(session, context.org_id)
    unknown = set(changes) - _UPDATABLE
    if unknown:
        raise ProductInvalidError(f"Fields not updatable: {sorted(unknown)}")
    product = ProductRepository(session).get_for_update(product_id, context.org_id)
    if product is None:
        raise ProductNotFoundError()
    changed: list[str] = []
    if "code" in changes:
        cleaned_code = rules.normalize_code(
            changes["code"], field="code", max_length=40, error=ProductInvalidError
        )
        if cleaned_code != product.code:
            product.code = cleaned_code
            changed.append("code")
    if "name" in changes:
        cleaned_name = rules.normalize_product_name(changes["name"])
        if cleaned_name != product.name:
            product.name = cleaned_name
            product.name_normalized = rules.normalized_name_key(cleaned_name)
            changed.append("name")
    for field, maximum in (
        ("description", 2000),
        ("brand_name", 255),
        ("barcode", 64),
        ("external_ref", 64),
    ):
        if field in changes:
            cleaned = text_rules.normalize_optional_text(
                changes[field], field=field, max_length=maximum, error=ProductInvalidError
            )
            if cleaned != getattr(product, field):
                setattr(product, field, cleaned)
                changed.append(field)
    if "category_id" in changes:
        raw = changes["category_id"]
        resolved = None if raw is None else _active_category(session, context.org_id, raw)
        if resolved != product.category_id:
            product.category_id = resolved
            changed.append("category_id")
    if not changed:
        return product
    product.updated_by_id = context.user_id
    AuditRecorder(session).record(
        user_action_spec(
            action=MDM_PRODUCT_UPDATED,
            category=CATEGORY_BUSINESS,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=AuditResource(type="product", id=str(product.id)),
            metadata={"changed_fields": sorted(changed)},
        )
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        _raise_for_integrity(exc)
    return product


def handle_set_product_active(
    session: SASession, context: AuthorizationContext, *, product_id: uuid.UUID, active: bool
) -> Product:
    required = perms.PRODUCTS_UPDATE if active else perms.PRODUCTS_DEACTIVATE
    if not context.has(required):
        raise AuthorizationDeniedError()
    require_active_organization(session, context.org_id)
    product = ProductRepository(session).get_for_update(product_id, context.org_id)
    if product is None:
        raise ProductNotFoundError()
    target = "active" if active else "inactive"
    if product.status == target:
        return product
    product.status = target
    product.updated_by_id = context.user_id
    if not active:
        # Most recent deactivation instant; PRESERVED on reactivation (history).
        # Variants are NOT cascaded: usability = product active AND variant active.
        product.deactivated_at = datetime.now(UTC)
    AuditRecorder(session).record(
        user_action_spec(
            action=MDM_PRODUCT_REACTIVATED if active else MDM_PRODUCT_DEACTIVATED,
            category=CATEGORY_BUSINESS,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=AuditResource(type="product", id=str(product.id)),
        )
    )
    session.commit()
    return product
