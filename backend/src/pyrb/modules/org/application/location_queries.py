"""P2.4 read services and view builders.

Every read is organization-bounded; a foreign resource is indistinguishable from
a missing one. Traversal is depth-bounded (MAX_ANCESTORS) and node-bounded
(MAX_SUBTREE_NODES), one query per level: no recursive CTE, no N+1.

P2R-F10 (Option B): `effective_status` is DERIVED, never stored and never
mutated. A location is usable only when it is active AND its warehouse is active
AND every ancestor is active. Application paths already prevent an active child
under an inactive parent (deactivation is refused with active children, and
reactivation requires an active parent), but the ancestor walk is performed
anyway so a direct-SQL tampering cannot make a location look usable. An
unresolvable ancestor FAILS CLOSED.
"""

from __future__ import annotations

import uuid

from sqlalchemy.orm import Session as SASession

from pyrb.modules.org.application.errors import (
    LocationInvalidError,
    LocationNotFoundError,
    LocationSubtreeTooLargeError,
    WarehouseNotFoundError,
)
from pyrb.modules.org.application.location_dto import LocationNodeView, LocationView
from pyrb.modules.org.application.location_rules import (
    MAX_ANCESTORS,
    MAX_SUBTREE_NODES,
    STATUS_ACTIVE,
    STATUS_INACTIVE,
    require_location_purpose,
    require_location_type,
)
from pyrb.modules.org.infrastructure.location_models import StorageLocation
from pyrb.modules.org.infrastructure.location_repositories import (
    LOCATION_SORT_COLUMNS,
    StorageLocationRepository,
    get_warehouse_in_org,
    locations_by_ids,
)


def location_view(row: StorageLocation, *, effective_status: str) -> LocationView:
    """Pure mapper. effective_status is supplied by the read services."""
    return LocationView(
        id=row.id,
        warehouse_id=row.warehouse_id,
        parent_id=row.parent_id,
        code=row.code,
        name=row.name,
        location_type=row.location_type,
        purpose=row.purpose,
        floor_level=row.floor_level,
        status=row.status,
        effective_status=effective_status,
        created_at=row.created_at,
        updated_at=row.updated_at,
        deactivated_at=row.deactivated_at,
    )


def _warehouse_status(session: SASession, org_id: uuid.UUID, warehouse_id: uuid.UUID) -> str:
    warehouse = get_warehouse_in_org(session, warehouse_id, org_id)
    # A missing warehouse cannot make a location usable: fail closed.
    return "" if warehouse is None else warehouse.status


def _effective_map(
    session: SASession,
    org_id: uuid.UUID,
    warehouse_status: str,
    rows: list[StorageLocation],
) -> dict[uuid.UUID, str]:
    """Bounded upward closure, then a per-row ancestor walk."""
    nodes: dict[uuid.UUID, StorageLocation] = {row.id: row for row in rows}
    pending = {
        row.parent_id for row in rows if row.parent_id is not None and row.parent_id not in nodes
    }
    depth = 0
    while pending and depth < MAX_ANCESTORS:
        fetched = locations_by_ids(session, org_id, sorted(pending))
        for node in fetched:
            nodes[node.id] = node
        pending = {
            node.parent_id
            for node in fetched
            if node.parent_id is not None and node.parent_id not in nodes
        }
        depth += 1

    out: dict[uuid.UUID, str] = {}
    for row in rows:
        usable = row.status == STATUS_ACTIVE and warehouse_status == STATUS_ACTIVE
        cursor = row.parent_id
        seen: set[uuid.UUID] = set()
        while usable and cursor is not None and cursor not in seen:
            seen.add(cursor)
            parent = nodes.get(cursor)
            if parent is None:
                usable = False  # unresolvable ancestor: fail closed
                break
            if parent.status != STATUS_ACTIVE:
                usable = False
                break
            cursor = parent.parent_id
        out[row.id] = STATUS_ACTIVE if usable else STATUS_INACTIVE
    return out


def _views(
    session: SASession,
    org_id: uuid.UUID,
    warehouse_status: str,
    rows: list[StorageLocation],
) -> list[LocationView]:
    effective = _effective_map(session, org_id, warehouse_status, rows)
    return [location_view(row, effective_status=effective[row.id]) for row in rows]


def get_location(
    session: SASession, location_id: uuid.UUID, org_id: uuid.UUID
) -> LocationView | None:
    """Public read facade for later modules (inventory). DTO only."""
    row = StorageLocationRepository(session).get_in_org(location_id, org_id)
    if row is None:
        return None
    status = _warehouse_status(session, org_id, row.warehouse_id)
    return _views(session, org_id, status, [row])[0]


def list_locations(
    session: SASession,
    org_id: uuid.UUID,
    warehouse_id: uuid.UUID,
    *,
    q: str | None = None,
    location_type: str | None = None,
    purpose: str | None = None,
    status: str | None = None,
    parent_id: uuid.UUID | None = None,
    roots_only: bool = False,
    sort_by: str = "code",
    descending: bool = False,
    limit: int = 50,
    offset: int = 0,
) -> list[LocationView]:
    if sort_by not in LOCATION_SORT_COLUMNS:
        raise LocationInvalidError("sort_by is not a whitelisted column.")
    if location_type is not None:
        require_location_type(location_type)
    if purpose is not None:
        require_location_purpose(purpose)
    warehouse = get_warehouse_in_org(session, warehouse_id, org_id)
    if warehouse is None:
        raise WarehouseNotFoundError()
    rows = StorageLocationRepository(session).list_in_warehouse(
        org_id,
        warehouse_id,
        q=q,
        location_type=location_type,
        purpose=purpose,
        status=status,
        parent_id=parent_id,
        roots_only=roots_only,
        sort_by=sort_by,
        descending=descending,
        limit=limit,
        offset=offset,
    )
    return _views(session, org_id, warehouse.status, rows)


def get_ancestors(
    session: SASession, org_id: uuid.UUID, location_id: uuid.UUID
) -> list[LocationView]:
    """Nearest parent first, root last. Bounded by MAX_ANCESTORS."""
    repo = StorageLocationRepository(session)
    root = repo.get_in_org(location_id, org_id)
    if root is None:
        raise LocationNotFoundError()
    rows: list[StorageLocation] = []
    for ancestor_id in repo.ancestor_ids(location_id, org_id)[:MAX_ANCESTORS]:
        node = repo.get_in_org(ancestor_id, org_id)
        if node is not None:
            rows.append(node)
    status = _warehouse_status(session, org_id, root.warehouse_id)
    return _views(session, org_id, status, rows)


def get_subtree(
    session: SASession, org_id: uuid.UUID, location_id: uuid.UUID
) -> list[LocationNodeView]:
    """Root first (depth 0), then breadth-first by code order.

    Refuses oversized trees rather than silently truncating, so a caller can
    never mistake a partial tree for a complete one.
    """
    repo = StorageLocationRepository(session)
    root = repo.get_in_org(location_id, org_id)
    if root is None:
        raise LocationNotFoundError()
    collected: list[tuple[StorageLocation, int]] = [(root, 0)]
    level = [root.id]
    depth = 0
    while level and depth < MAX_ANCESTORS:
        children = repo.children_of(level, org_id)
        if not children:
            break
        depth += 1
        if len(collected) + len(children) > MAX_SUBTREE_NODES:
            raise LocationSubtreeTooLargeError()
        collected.extend((child, depth) for child in children)
        level = [child.id for child in children]
    status = _warehouse_status(session, org_id, root.warehouse_id)
    views = _views(session, org_id, status, [row for row, _ in collected])
    by_id = {view.id: view for view in views}
    return [
        LocationNodeView(location=by_id[row.id], depth=node_depth) for row, node_depth in collected
    ]
