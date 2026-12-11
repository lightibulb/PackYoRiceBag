"""Attribute-definition commands. code / value_type / is_variant_defining are
immutable (DB trigger) because variant combination keys and persisted values
depend on them. Enum options are APPEND-ONLY (DB trigger).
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
    AttributeConflictError,
    AttributeInvalidError,
    AttributeNotFoundError,
)
from pyrb.modules.mdm.infrastructure.product_models import ProductAttribute
from pyrb.modules.mdm.infrastructure.product_repositories import ProductAttributeRepository
from pyrb.platform.audit.catalogue import (
    CATEGORY_BUSINESS,
    MDM_PRODUCT_ATTRIBUTE_CREATED,
    MDM_PRODUCT_ATTRIBUTE_DEACTIVATED,
    MDM_PRODUCT_ATTRIBUTE_REACTIVATED,
    MDM_PRODUCT_ATTRIBUTE_UPDATED,
)
from pyrb.platform.audit.context import AuditResource
from pyrb.platform.audit.service import AuditRecorder, user_action_spec
from pyrb.platform.errors import integrity_constraint_name
from pyrb.platform.ids import uuid7

_UPDATABLE = frozenset({"name", "options", "min_value", "max_value"})


def _raise_for_integrity(exc: IntegrityError) -> None:
    if integrity_constraint_name(exc) == "uq_product_attribute_org_code":
        raise AttributeConflictError() from exc
    raise exc


def handle_create_attribute(
    session: SASession,
    context: AuthorizationContext,
    *,
    code: str,
    name: str,
    value_type: str,
    is_variant_defining: bool = False,
    options: Any = None,
    min_value: Any = None,
    max_value: Any = None,
) -> ProductAttribute:
    if not context.has(perms.PRODUCT_ATTRIBUTES_MANAGE):
        raise AuthorizationDeniedError()
    require_active_organization(session, context.org_id)
    cleaned_code = rules.normalize_identifier(code, field="code")
    cleaned_name = text_rules.normalize_required_text(
        name, field="name", max_length=255, error=AttributeInvalidError
    )
    cleaned_type = rules.validate_value_type(value_type)
    cleaned_options = rules.normalize_options(cleaned_type, options)
    lo, hi = rules.validate_range(cleaned_type, min_value, max_value)
    attribute = ProductAttribute(
        id=uuid7(),
        organization_id=context.org_id,
        code=cleaned_code,
        name=cleaned_name,
        value_type=cleaned_type,
        is_variant_defining=bool(is_variant_defining),
        options=cleaned_options,
        min_value=lo,
        max_value=hi,
        is_active=True,
        created_by_id=context.user_id,
        updated_by_id=context.user_id,
    )
    ProductAttributeRepository(session).add(attribute)
    AuditRecorder(session).record(
        user_action_spec(
            action=MDM_PRODUCT_ATTRIBUTE_CREATED,
            category=CATEGORY_BUSINESS,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=AuditResource(type="product_attribute", id=str(attribute.id)),
            metadata={
                "code": cleaned_code,
                "value_type": cleaned_type,
                "is_variant_defining": bool(is_variant_defining),
            },
        )
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        _raise_for_integrity(exc)
    return attribute


def handle_update_attribute(
    session: SASession,
    context: AuthorizationContext,
    *,
    attribute_id: uuid.UUID,
    changes: dict[str, Any],
) -> ProductAttribute:
    if not context.has(perms.PRODUCT_ATTRIBUTES_MANAGE):
        raise AuthorizationDeniedError()
    require_active_organization(session, context.org_id)
    unknown = set(changes) - _UPDATABLE
    if unknown:
        raise AttributeInvalidError(f"Fields not updatable: {sorted(unknown)}")
    repo = ProductAttributeRepository(session)
    attribute = repo.get_for_update(attribute_id, context.org_id)
    if attribute is None:
        raise AttributeNotFoundError()
    changed: list[str] = []
    if "name" in changes:
        cleaned_name = text_rules.normalize_required_text(
            changes["name"], field="name", max_length=255, error=AttributeInvalidError
        )
        if cleaned_name != attribute.name:
            attribute.name = cleaned_name
            changed.append("name")
    if "options" in changes:
        if attribute.value_type != rules.VALUE_TYPE_ENUM:
            raise AttributeInvalidError("options are only valid for enum attributes.")
        merged = rules.merge_options(attribute.options or [], changes["options"])
        if merged != (attribute.options or []):
            attribute.options = merged
            changed.append("options")
    lo = attribute.min_value
    hi = attribute.max_value
    range_touched = False
    if "min_value" in changes:
        lo, _ = rules.validate_range(attribute.value_type, changes["min_value"], None)
        range_touched = True
    if "max_value" in changes:
        _, hi = rules.validate_range(attribute.value_type, None, changes["max_value"])
        range_touched = True
    if range_touched:
        lo, hi = rules.validate_range(attribute.value_type, lo, hi)
        if lo != attribute.min_value:
            attribute.min_value = lo
            changed.append("min_value")
        if hi != attribute.max_value:
            attribute.max_value = hi
            changed.append("max_value")
    if not changed:
        return attribute
    attribute.updated_by_id = context.user_id
    AuditRecorder(session).record(
        user_action_spec(
            action=MDM_PRODUCT_ATTRIBUTE_UPDATED,
            category=CATEGORY_BUSINESS,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=AuditResource(type="product_attribute", id=str(attribute.id)),
            metadata={"changed_fields": sorted(changed)},
        )
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        _raise_for_integrity(exc)
    return attribute


def handle_set_attribute_active(
    session: SASession, context: AuthorizationContext, *, attribute_id: uuid.UUID, active: bool
) -> ProductAttribute:
    if not context.has(perms.PRODUCT_ATTRIBUTES_MANAGE):
        raise AuthorizationDeniedError()
    require_active_organization(session, context.org_id)
    attribute = ProductAttributeRepository(session).get_for_update(attribute_id, context.org_id)
    if attribute is None:
        raise AttributeNotFoundError()
    if attribute.is_active == active:
        return attribute
    attribute.is_active = active
    attribute.updated_by_id = context.user_id
    if not active:
        # Existing variant values are PRESERVED; only new assignments are refused.
        attribute.deactivated_at = datetime.now(UTC)
    AuditRecorder(session).record(
        user_action_spec(
            action=(
                MDM_PRODUCT_ATTRIBUTE_REACTIVATED if active else MDM_PRODUCT_ATTRIBUTE_DEACTIVATED
            ),
            category=CATEGORY_BUSINESS,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=AuditResource(type="product_attribute", id=str(attribute.id)),
        )
    )
    session.commit()
    return attribute
