"""Storage-location commands (P2.4). One transaction per handler (P0.1 rule 22).

AC-02: every command re-checks its capability; the route guard is defense in
depth. ADR-028: all writes require an active organization. Lock order:
organization FOR SHARE -> hierarchy advisory lock -> warehouse FOR SHARE ->
parent read -> location FOR UPDATE. Every emission point (flush/commit) sits
INSIDE the IntegrityError boundary (P22-12). Single-entity returns (no tuples).

Only known constraint names and known trigger messages map to domain errors;
anything else propagates so unexpected failures stay observable (P7).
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
from pyrb.modules.org.application import location_permissions as perms
from pyrb.modules.org.application import location_rules as rules
from pyrb.modules.org.application.errors import (
    LocationConflictError,
    LocationCycleError,
    LocationDepthError,
    LocationHasActiveChildrenError,
    LocationHasChildrenError,
    LocationInactiveError,
    LocationInvalidError,
    LocationLeafParentError,
    LocationNotFoundError,
    LocationParentInactiveError,
    LocationWarehouseInactiveError,
    WarehouseNotFoundError,
)
from pyrb.modules.org.infrastructure.location_models import StorageLocation
from pyrb.modules.org.infrastructure.location_repositories import (
    StorageLocationRepository,
    lock_location_hierarchy,
    lock_warehouse_for_share,
)
from pyrb.platform.audit.catalogue import (
    CATEGORY_ORGANIZATIONAL,
    ORG_STORAGE_LOCATION_CREATED,
    ORG_STORAGE_LOCATION_DEACTIVATED,
    ORG_STORAGE_LOCATION_REACTIVATED,
    ORG_STORAGE_LOCATION_REPARENTED,
    ORG_STORAGE_LOCATION_UPDATED,
)
from pyrb.platform.audit.context import AuditResource
from pyrb.platform.audit.service import AuditRecorder, user_action_spec
from pyrb.platform.errors import integrity_constraint_name
from pyrb.platform.ids import uuid7

_CODE_UQ = "uq_storage_location_warehouse_code"
_UPDATABLE = frozenset({"code", "name", "purpose", "floor_level"})
_TRIGGER_ERRORS: tuple[tuple[str, type[Exception]], ...] = (
    ("org.storage_location_cycle", LocationCycleError),
    ("org.storage_location_depth_exceeded", LocationDepthError),
    ("org.storage_location_leaf_parent", LocationLeafParentError),
    ("org.storage_location_parent_inactive", LocationParentInactiveError),
    ("org.storage_location_warehouse_inactive", LocationWarehouseInactiveError),
    ("org.storage_location_scope_immutable", LocationInvalidError),
    ("org.storage_location_type_immutable", LocationInvalidError),
)


def _raise_for_integrity(exc: IntegrityError) -> None:
    if integrity_constraint_name(exc) == _CODE_UQ:
        raise LocationConflictError() from exc
    message = str(exc.orig)
    for token, error in _TRIGGER_ERRORS:
        if token in message:
            raise error() from exc
    raise exc


def _resource(location_id: uuid.UUID) -> AuditResource:
    return AuditResource(type="storage_location", id=str(location_id))


def _active_warehouse(
    session: SASession, context: AuthorizationContext, warehouse_id: uuid.UUID
) -> uuid.UUID:
    warehouse = lock_warehouse_for_share(session, warehouse_id, context.org_id)
    if warehouse is None:
        raise WarehouseNotFoundError()
    if warehouse.status != rules.STATUS_ACTIVE:
        raise LocationWarehouseInactiveError()
    return warehouse.id


def _resolve_parent(
    repo: StorageLocationRepository,
    org_id: uuid.UUID,
    warehouse_id: uuid.UUID,
    parent_id: uuid.UUID | None,
    *,
    self_id: uuid.UUID | None,
) -> uuid.UUID | None:
    if parent_id is None:
        return None
    if self_id is not None and parent_id == self_id:
        raise LocationCycleError()
    parent = repo.get_in_org(parent_id, org_id)
    if parent is None:
        raise LocationNotFoundError("The parent location does not exist here.")
    if parent.warehouse_id != warehouse_id:
        raise LocationInvalidError("The parent belongs to a different warehouse.")
    rules.require_parent_type_allowed(parent.location_type)
    if parent.status != rules.STATUS_ACTIVE:
        raise LocationParentInactiveError()
    ancestors = repo.ancestor_ids(parent_id, org_id)
    if self_id is not None and self_id in ancestors:
        raise LocationCycleError()
    if len(ancestors) + 1 > rules.MAX_ANCESTORS:
        raise LocationDepthError()
    return parent.id


def handle_create_location(
    session: SASession,
    context: AuthorizationContext,
    *,
    warehouse_id: uuid.UUID,
    code: str,
    name: str,
    location_type: str,
    purpose: str,
    parent_id: uuid.UUID | None = None,
    floor_level: int | None = None,
) -> StorageLocation:
    if not context.has(perms.LOCATIONS_CREATE):
        raise AuthorizationDeniedError()
    require_active_organization(session, context.org_id)
    lock_location_hierarchy(session, context.org_id)
    resolved_warehouse = _active_warehouse(session, context, warehouse_id)
    cleaned_code = rules.normalize_code(code)
    cleaned_name = rules.normalize_name(name)
    cleaned_type = rules.require_location_type(location_type)
    cleaned_purpose = rules.require_location_purpose(purpose)
    cleaned_floor = rules.validate_floor_level(floor_level)
    repo = StorageLocationRepository(session)
    resolved_parent = _resolve_parent(
        repo, context.org_id, resolved_warehouse, parent_id, self_id=None
    )
    location = StorageLocation(
        id=uuid7(),
        organization_id=context.org_id,
        warehouse_id=resolved_warehouse,
        parent_id=resolved_parent,
        code=cleaned_code,
        name=cleaned_name,
        location_type=cleaned_type,
        purpose=cleaned_purpose,
        floor_level=cleaned_floor,
        status=rules.STATUS_ACTIVE,
        created_by_id=context.user_id,
        updated_by_id=context.user_id,
    )
    repo.add(location)
    AuditRecorder(session).record(
        user_action_spec(
            action=ORG_STORAGE_LOCATION_CREATED,
            category=CATEGORY_ORGANIZATIONAL,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=_resource(location.id),
            metadata={
                "warehouse_id": str(resolved_warehouse),
                "code": cleaned_code,
                "location_type": cleaned_type,
                "purpose": cleaned_purpose,
                "parent_id": (None if resolved_parent is None else str(resolved_parent)),
            },
        )
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        _raise_for_integrity(exc)
    return location


def handle_update_location(
    session: SASession,
    context: AuthorizationContext,
    *,
    location_id: uuid.UUID,
    changes: dict[str, Any],
) -> StorageLocation:
    if not context.has(perms.LOCATIONS_UPDATE):
        raise AuthorizationDeniedError()
    require_active_organization(session, context.org_id)
    lock_location_hierarchy(session, context.org_id)
    unknown = set(changes) - _UPDATABLE
    if unknown:
        raise LocationInvalidError(f"Fields not updatable: {sorted(unknown)}")
    repo = StorageLocationRepository(session)
    location = repo.get_for_update(location_id, context.org_id)
    if location is None:
        raise LocationNotFoundError()
    changed: list[str] = []
    if "code" in changes:
        cleaned_code = rules.normalize_code(changes["code"])
        if cleaned_code != location.code:
            location.code = cleaned_code
            changed.append("code")
    if "name" in changes:
        cleaned_name = rules.normalize_name(changes["name"])
        if cleaned_name != location.name:
            location.name = cleaned_name
            changed.append("name")
    if "purpose" in changes:
        cleaned_purpose = rules.require_location_purpose(changes["purpose"])
        if cleaned_purpose != location.purpose:
            location.purpose = cleaned_purpose
            changed.append("purpose")
    if "floor_level" in changes:
        cleaned_floor = rules.validate_floor_level(changes["floor_level"])
        if cleaned_floor != location.floor_level:
            location.floor_level = cleaned_floor
            changed.append("floor_level")
    if not changed:
        return location  # idempotent no-op: no audit event
    location.updated_by_id = context.user_id
    AuditRecorder(session).record(
        user_action_spec(
            action=ORG_STORAGE_LOCATION_UPDATED,
            category=CATEGORY_ORGANIZATIONAL,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=_resource(location.id),
            metadata={"changed_fields": sorted(changed)},
        )
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        _raise_for_integrity(exc)
    return location


def handle_reparent_location(
    session: SASession,
    context: AuthorizationContext,
    *,
    location_id: uuid.UUID,
    parent_id: uuid.UUID | None,
) -> StorageLocation:
    """Move a CHILDLESS location. Subtree moves are deferred (P24-05) so depth
    validation stays complete without recursive re-height computation."""
    if not context.has(perms.LOCATIONS_REPARENT):
        raise AuthorizationDeniedError()
    require_active_organization(session, context.org_id)
    lock_location_hierarchy(session, context.org_id)
    repo = StorageLocationRepository(session)
    location = repo.get_for_update(location_id, context.org_id)
    if location is None:
        raise LocationNotFoundError()
    if location.status != rules.STATUS_ACTIVE:
        raise LocationInactiveError()
    if repo.has_children(location.id):
        raise LocationHasChildrenError()
    resolved = _resolve_parent(
        repo,
        context.org_id,
        location.warehouse_id,
        parent_id,
        self_id=location.id,
    )
    if resolved == location.parent_id:
        return location  # idempotent no-op
    previous_parent = location.parent_id
    location.parent_id = resolved
    location.updated_by_id = context.user_id
    AuditRecorder(session).record(
        user_action_spec(
            action=ORG_STORAGE_LOCATION_REPARENTED,
            category=CATEGORY_ORGANIZATIONAL,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=_resource(location.id),
            metadata={
                "warehouse_id": str(location.warehouse_id),
                "previous_parent_id": (None if previous_parent is None else str(previous_parent)),
                "parent_id": None if resolved is None else str(resolved),
            },
        )
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        _raise_for_integrity(exc)
    return location


def handle_set_location_active(
    session: SASession,
    context: AuthorizationContext,
    *,
    location_id: uuid.UUID,
    active: bool,
) -> StorageLocation:
    required = perms.LOCATIONS_UPDATE if active else perms.LOCATIONS_DEACTIVATE
    if not context.has(required):
        raise AuthorizationDeniedError()
    require_active_organization(session, context.org_id)
    lock_location_hierarchy(session, context.org_id)
    repo = StorageLocationRepository(session)
    location = repo.get_for_update(location_id, context.org_id)
    if location is None:
        raise LocationNotFoundError()
    target = rules.STATUS_ACTIVE if active else rules.STATUS_INACTIVE
    if location.status == target:
        return location  # idempotent no-op
    if active:
        _active_warehouse(session, context, location.warehouse_id)
        _resolve_parent(
            repo,
            context.org_id,
            location.warehouse_id,
            location.parent_id,
            self_id=location.id,
        )
    elif repo.has_active_children(location.id):
        raise LocationHasActiveChildrenError()
    location.status = target
    location.updated_by_id = context.user_id
    if not active:
        # Most recent deactivation instant; PRESERVED on reactivation (history).
        # Children are NOT cascaded: effective usability = warehouse active AND
        # every ancestor active AND this location active.
        location.deactivated_at = datetime.now(UTC)
    AuditRecorder(session).record(
        user_action_spec(
            action=(
                ORG_STORAGE_LOCATION_REACTIVATED if active else ORG_STORAGE_LOCATION_DEACTIVATED
            ),
            category=CATEGORY_ORGANIZATIONAL,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=_resource(location.id),
            metadata={"warehouse_id": str(location.warehouse_id)},
        )
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        _raise_for_integrity(exc)
    return location
