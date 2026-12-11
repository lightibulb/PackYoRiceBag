"""Variant commands. The product row lock serializes variant creation, so the
combination key is computed against a stable product; uq_product_variant_combination
is the DB backstop for the concurrent-create race.

Defining attribute values are IMMUTABLE (DB trigger): changing a combination
creates a NEW variant, never silently re-identifies an existing one.

Insert ordering: variant is flushed BEFORE its attribute rows so the FK parent
exists and every constraint decision lands inside this command's error boundary.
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
from pyrb.modules.mdm.application import product_rules as rules
from pyrb.modules.mdm.application import rules as text_rules
from pyrb.modules.mdm.application.product_errors import (
    AttributeInactiveError,
    AttributeNotFoundError,
    ProductInactiveError,
    ProductNotFoundError,
    VariantConflictError,
    VariantInvalidError,
    VariantNotFoundError,
)
from pyrb.modules.mdm.infrastructure.product_models import (
    Product,
    ProductAttribute,
    ProductVariant,
    ProductVariantAttribute,
)
from pyrb.modules.mdm.infrastructure.product_repositories import (
    ProductAttributeRepository,
    ProductRepository,
    ProductVariantAttributeRepository,
    ProductVariantRepository,
)
from pyrb.platform.audit.catalogue import (
    CATEGORY_BUSINESS,
    MDM_PRODUCT_VARIANT_CREATED,
    MDM_PRODUCT_VARIANT_DEACTIVATED,
    MDM_PRODUCT_VARIANT_REACTIVATED,
    MDM_PRODUCT_VARIANT_UPDATED,
)
from pyrb.platform.audit.context import AuditResource
from pyrb.platform.audit.service import AuditRecorder, user_action_spec
from pyrb.platform.errors import integrity_constraint_name
from pyrb.platform.ids import uuid7

_VARIANT_UQ = frozenset(
    {
        "uq_product_variant_org_code",
        "uq_product_variant_combination",
        "uq_product_variant_attribute",
    }
)


def _raise_for_integrity(exc: IntegrityError) -> None:
    if integrity_constraint_name(exc) in _VARIANT_UQ:
        raise VariantConflictError() from exc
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


def _definitions(
    session: SASession, org_id: uuid.UUID, assignments: list[dict[str, Any]]
) -> dict[uuid.UUID, ProductAttribute]:
    ids: list[uuid.UUID] = []
    for item in assignments:
        raw = item.get("attribute_id")
        if not isinstance(raw, uuid.UUID):
            raise VariantInvalidError("Each assignment requires an attribute_id UUID.")
        if "value" not in item:
            raise VariantInvalidError("Each assignment requires a value.")
        ids.append(raw)
    if len(ids) != len(set(ids)):
        raise VariantInvalidError("Duplicate attribute in the assignment list.")
    rows = ProductAttributeRepository(session).by_ids(org_id, ids)
    found = {r.id: r for r in rows}
    if len(found) != len(ids):
        raise AttributeNotFoundError()
    for row in found.values():
        if not row.is_active:
            raise AttributeInactiveError()
    return found


def _value_for(definition: ProductAttribute, raw: Any) -> rules.AttributeValue:
    codes = [o["code"] for o in (definition.options or [])]
    return rules.normalize_attribute_value(
        value_type=definition.value_type,
        raw=raw,
        option_codes=codes,
        min_value=definition.min_value,
        max_value=definition.max_value,
    )


def handle_create_variant(
    session: SASession,
    context: AuthorizationContext,
    *,
    product_id: uuid.UUID,
    code: str,
    name: str | None = None,
    attributes: list[dict[str, Any]],
) -> ProductVariant:
    if not context.has(perms.PRODUCT_VARIANTS_MANAGE):
        raise AuthorizationDeniedError()
    require_active_organization(session, context.org_id)
    product = _locked_active_product(session, context, product_id)
    cleaned_code = rules.normalize_code(
        code, field="code", max_length=64, error=VariantInvalidError
    )
    cleaned_name = text_rules.normalize_optional_text(
        name, field="name", max_length=255, error=VariantInvalidError
    )
    definitions = _definitions(session, context.org_id, attributes)
    tokens: list[tuple[str, str]] = []
    values: dict[uuid.UUID, rules.AttributeValue] = {}
    for item in attributes:
        definition = definitions[item["attribute_id"]]
        value = _value_for(definition, item["value"])
        values[definition.id] = value
        if definition.is_variant_defining:
            tokens.append((definition.code, value.token))
    key = rules.combination_key(tokens)
    variant = ProductVariant(
        id=uuid7(),
        organization_id=context.org_id,
        product_id=product.id,
        code=cleaned_code,
        name=cleaned_name,
        combination_key=key,
        is_active=True,
        created_by_id=context.user_id,
        updated_by_id=context.user_id,
    )
    values_repo = ProductVariantAttributeRepository(session)
    # P22-12: session.flush() is an EMISSION POINT. The variant INSERT carries
    # uq_product_variant_org_code AND uq_product_variant_combination, so the
    # flush must sit inside the SAME IntegrityError boundary as commit, or a
    # duplicate escapes as a raw IntegrityError (P15-18 defect class).
    # The flush itself is still required: value rows need the parent to exist.
    try:
        ProductVariantRepository(session).add(variant)
        session.flush()
        for attribute_id, value in values.items():
            values_repo.add(
                ProductVariantAttribute(
                    id=uuid7(),
                    organization_id=context.org_id,
                    variant_id=variant.id,
                    attribute_id=attribute_id,
                    value_text=value.value_text,
                    value_decimal=value.value_decimal,
                    value_integer=value.value_integer,
                    value_boolean=value.value_boolean,
                    value_enum=value.value_enum,
                    created_by_id=context.user_id,
                    updated_by_id=context.user_id,
                )
            )
        AuditRecorder(session).record(
            user_action_spec(
                action=MDM_PRODUCT_VARIANT_CREATED,
                category=CATEGORY_BUSINESS,
                user_id=context.user_id,
                org_id=context.org_id,
                resource=AuditResource(type="product_variant", id=str(variant.id)),
                metadata={
                    "product_id": str(product.id),
                    "code": cleaned_code,
                    "combination_key": key,
                },
            )
        )
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        _raise_for_integrity(exc)
    return variant


def handle_update_variant(
    session: SASession,
    context: AuthorizationContext,
    *,
    product_id: uuid.UUID,
    variant_id: uuid.UUID,
    changes: dict[str, Any],
) -> ProductVariant:
    if not context.has(perms.PRODUCT_VARIANTS_MANAGE):
        raise AuthorizationDeniedError()
    require_active_organization(session, context.org_id)
    product = _locked_active_product(session, context, product_id)
    unknown = set(changes) - {"code", "name", "attributes"}
    if unknown:
        raise VariantInvalidError(f"Fields not updatable: {sorted(unknown)}")
    variants = ProductVariantRepository(session)
    if variants.get_in_product(variant_id, product.id, context.org_id) is None:
        raise VariantNotFoundError()
    variant = variants.get_for_update(variant_id)
    if variant is None:
        raise VariantNotFoundError()
    changed: list[str] = []
    if "code" in changes:
        cleaned_code = rules.normalize_code(
            changes["code"], field="code", max_length=64, error=VariantInvalidError
        )
        if cleaned_code != variant.code:
            variant.code = cleaned_code
            changed.append("code")
    if "name" in changes:
        cleaned_name = text_rules.normalize_optional_text(
            changes["name"], field="name", max_length=255, error=VariantInvalidError
        )
        if cleaned_name != variant.name:
            variant.name = cleaned_name
            changed.append("name")
    if "attributes" in changes:
        assignments = changes["attributes"]
        definitions = _definitions(session, context.org_id, assignments)
        values_repo = ProductVariantAttributeRepository(session)
        for item in assignments:
            definition = definitions[item["attribute_id"]]
            if definition.is_variant_defining:
                raise VariantInvalidError(
                    "Variant-defining attributes are immutable; create a new variant."
                )
            value = _value_for(definition, item["value"])
            row = values_repo.get_for_update(variant.id, definition.id)
            if row is None:
                values_repo.add(
                    ProductVariantAttribute(
                        id=uuid7(),
                        organization_id=context.org_id,
                        variant_id=variant.id,
                        attribute_id=definition.id,
                        value_text=value.value_text,
                        value_decimal=value.value_decimal,
                        value_integer=value.value_integer,
                        value_boolean=value.value_boolean,
                        value_enum=value.value_enum,
                        created_by_id=context.user_id,
                        updated_by_id=context.user_id,
                    )
                )
                changed.append("attributes")
            elif (
                row.value_text != value.value_text
                or row.value_decimal != value.value_decimal
                or row.value_integer != value.value_integer
                or row.value_boolean != value.value_boolean
                or row.value_enum != value.value_enum
            ):
                row.value_text = value.value_text
                row.value_decimal = value.value_decimal
                row.value_integer = value.value_integer
                row.value_boolean = value.value_boolean
                row.value_enum = value.value_enum
                row.updated_by_id = context.user_id
                changed.append("attributes")
    if not changed:
        return variant
    variant.updated_by_id = context.user_id
    AuditRecorder(session).record(
        user_action_spec(
            action=MDM_PRODUCT_VARIANT_UPDATED,
            category=CATEGORY_BUSINESS,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=AuditResource(type="product_variant", id=str(variant.id)),
            metadata={"product_id": str(product.id), "changed_fields": sorted(set(changed))},
        )
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        _raise_for_integrity(exc)
    return variant


def handle_set_variant_active(
    session: SASession,
    context: AuthorizationContext,
    *,
    product_id: uuid.UUID,
    variant_id: uuid.UUID,
    active: bool,
) -> ProductVariant:
    if not context.has(perms.PRODUCT_VARIANTS_MANAGE):
        raise AuthorizationDeniedError()
    require_active_organization(session, context.org_id)
    product = _locked_active_product(session, context, product_id)
    variants = ProductVariantRepository(session)
    if variants.get_in_product(variant_id, product.id, context.org_id) is None:
        raise VariantNotFoundError()
    variant = variants.get_for_update(variant_id)
    if variant is None:
        raise VariantNotFoundError()
    if variant.is_active == active:
        return variant
    variant.is_active = active
    variant.updated_by_id = context.user_id
    if not active:
        variant.deactivated_at = datetime.now(UTC)
    AuditRecorder(session).record(
        user_action_spec(
            action=(MDM_PRODUCT_VARIANT_REACTIVATED if active else MDM_PRODUCT_VARIANT_DEACTIVATED),
            category=CATEGORY_BUSINESS,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=AuditResource(type="product_variant", id=str(variant.id)),
            metadata={"product_id": str(product.id)},
        )
    )
    session.commit()
    return variant
