"""Category commands. Hierarchy mutations serialize on an organization-scoped
advisory lock (ADR-022 D5 precedent) BEFORE row locks, so the cycle/depth walk
and the DB trigger observe a stable chain. No delete path; RESTRICT everywhere.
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
from pyrb.modules.mdm.application.product_errors import (
    CategoryConflictError,
    CategoryCycleError,
    CategoryDepthError,
    CategoryHasActiveChildrenError,
    CategoryInactiveError,
    CategoryInvalidError,
    CategoryNotFoundError,
)
from pyrb.modules.mdm.infrastructure.product_models import ProductCategory
from pyrb.modules.mdm.infrastructure.product_repositories import (
    ProductCategoryRepository,
    lock_category_hierarchy,
)
from pyrb.platform.audit.catalogue import (
    CATEGORY_BUSINESS,
    MDM_PRODUCT_CATEGORY_CREATED,
    MDM_PRODUCT_CATEGORY_DEACTIVATED,
    MDM_PRODUCT_CATEGORY_REACTIVATED,
    MDM_PRODUCT_CATEGORY_REPARENTED,
    MDM_PRODUCT_CATEGORY_UPDATED,
)
from pyrb.platform.audit.context import AuditResource
from pyrb.platform.audit.service import AuditRecorder, user_action_spec
from pyrb.platform.errors import integrity_constraint_name
from pyrb.platform.ids import uuid7

_UPDATABLE = frozenset({"code", "name", "parent_id"})


def _raise_for_integrity(exc: IntegrityError) -> None:
    name = integrity_constraint_name(exc)
    if name == "uq_product_category_org_code":
        raise CategoryConflictError() from exc
    raise exc


def _resolve_parent(
    repo: ProductCategoryRepository,
    org_id: uuid.UUID,
    parent_id: uuid.UUID | None,
    *,
    self_id: uuid.UUID | None,
    require_active: bool,
) -> uuid.UUID | None:
    if parent_id is None:
        return None
    if self_id is not None and parent_id == self_id:
        raise CategoryCycleError()
    parent = repo.get_in_org(parent_id, org_id)
    if parent is None:
        raise CategoryNotFoundError()
    if require_active and parent.status != "active":
        raise CategoryInactiveError()
    ancestors = repo.ancestor_ids(parent_id, org_id)
    if self_id is not None and (self_id in ancestors or parent_id == self_id):
        raise CategoryCycleError()
    if len(ancestors) + 1 > rules.MAX_CATEGORY_ANCESTORS:
        raise CategoryDepthError()
    return parent.id


def handle_create_category(
    session: SASession,
    context: AuthorizationContext,
    *,
    code: str,
    name: str,
    parent_id: uuid.UUID | None = None,
) -> ProductCategory:
    if not context.has(perms.PRODUCT_CATEGORIES_MANAGE):
        raise AuthorizationDeniedError()
    require_active_organization(session, context.org_id)
    lock_category_hierarchy(session, context.org_id)
    cleaned_code = rules.normalize_code(
        code, field="code", max_length=40, error=CategoryInvalidError
    )
    cleaned_name = rules.normalize_category_name(name)
    repo = ProductCategoryRepository(session)
    resolved_parent = _resolve_parent(
        repo, context.org_id, parent_id, self_id=None, require_active=True
    )
    category = ProductCategory(
        id=uuid7(),
        organization_id=context.org_id,
        code=cleaned_code,
        name=cleaned_name,
        parent_id=resolved_parent,
        status="active",
        created_by_id=context.user_id,
        updated_by_id=context.user_id,
    )
    repo.add(category)
    AuditRecorder(session).record(
        user_action_spec(
            action=MDM_PRODUCT_CATEGORY_CREATED,
            category=CATEGORY_BUSINESS,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=AuditResource(type="product_category", id=str(category.id)),
            metadata={
                "code": cleaned_code,
                "parent_id": None if resolved_parent is None else str(resolved_parent),
            },
        )
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        _raise_for_integrity(exc)
    return category


def handle_update_category(
    session: SASession,
    context: AuthorizationContext,
    *,
    category_id: uuid.UUID,
    changes: dict[str, Any],
) -> ProductCategory:
    if not context.has(perms.PRODUCT_CATEGORIES_MANAGE):
        raise AuthorizationDeniedError()
    require_active_organization(session, context.org_id)
    lock_category_hierarchy(session, context.org_id)
    unknown = set(changes) - _UPDATABLE
    if unknown:
        raise CategoryInvalidError(f"Fields not updatable: {sorted(unknown)}")
    repo = ProductCategoryRepository(session)
    category = repo.get_for_update(category_id, context.org_id)
    if category is None:
        raise CategoryNotFoundError()
    changed: list[str] = []
    previous_parent = category.parent_id
    reparented = False
    if "code" in changes:
        cleaned_code = rules.normalize_code(
            changes["code"], field="code", max_length=40, error=CategoryInvalidError
        )
        if cleaned_code != category.code:
            category.code = cleaned_code
            changed.append("code")
    if "name" in changes:
        cleaned_name = rules.normalize_category_name(changes["name"])
        if cleaned_name != category.name:
            category.name = cleaned_name
            changed.append("name")
    if "parent_id" in changes:
        resolved = _resolve_parent(
            repo,
            context.org_id,
            changes["parent_id"],
            self_id=category.id,
            require_active=True,
        )
        if resolved != category.parent_id:
            category.parent_id = resolved
            changed.append("parent_id")
            reparented = True
    if not changed:
        return category
    category.updated_by_id = context.user_id
    recorder = AuditRecorder(session)
    recorder.record(
        user_action_spec(
            action=MDM_PRODUCT_CATEGORY_UPDATED,
            category=CATEGORY_BUSINESS,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=AuditResource(type="product_category", id=str(category.id)),
            metadata={"changed_fields": sorted(changed)},
        )
    )
    if reparented:
        recorder.record(
            user_action_spec(
                action=MDM_PRODUCT_CATEGORY_REPARENTED,
                category=CATEGORY_BUSINESS,
                user_id=context.user_id,
                org_id=context.org_id,
                resource=AuditResource(type="product_category", id=str(category.id)),
                metadata={
                    "previous_parent_id": (
                        None if previous_parent is None else str(previous_parent)
                    ),
                    "parent_id": (None if category.parent_id is None else str(category.parent_id)),
                },
            )
        )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        _raise_for_integrity(exc)
    return category


def handle_set_category_active(
    session: SASession, context: AuthorizationContext, *, category_id: uuid.UUID, active: bool
) -> ProductCategory:
    if not context.has(perms.PRODUCT_CATEGORIES_MANAGE):
        raise AuthorizationDeniedError()
    require_active_organization(session, context.org_id)
    lock_category_hierarchy(session, context.org_id)
    repo = ProductCategoryRepository(session)
    category = repo.get_for_update(category_id, context.org_id)
    if category is None:
        raise CategoryNotFoundError()
    target = "active" if active else "inactive"
    if category.status == target:
        return category
    if active:
        _resolve_parent(
            repo,
            context.org_id,
            category.parent_id,
            self_id=category.id,
            require_active=True,
        )
    elif repo.has_active_children(category.id):
        raise CategoryHasActiveChildrenError()
    category.status = target
    category.updated_by_id = context.user_id
    if not active:
        category.deactivated_at = datetime.now(UTC)
    AuditRecorder(session).record(
        user_action_spec(
            action=(
                MDM_PRODUCT_CATEGORY_REACTIVATED if active else MDM_PRODUCT_CATEGORY_DEACTIVATED
            ),
            category=CATEGORY_BUSINESS,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=AuditResource(type="product_category", id=str(category.id)),
        )
    )
    session.commit()
    return category
