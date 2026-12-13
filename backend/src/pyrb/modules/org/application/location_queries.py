"""P2.4 read services and view builders. Application owns the infrastructure
import so routes stay thin (P0.2 D6). Every read is organization-bounded; a
foreign resource is indistinguishable from a missing one.

Traversal is depth-bounded (MAX_ANCESTORS) and node-bounded (MAX_SUBTREE_NODES)
with one query per level, so there are no recursive CTEs and no N+1 patterns.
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
    require_location_purpose,
    require_location_type,
)
from pyrb.modules.org.infrastructure.location_models import StorageLocation
from pyrb.modules.org.infrastructure.location_repositories import (
    LOCATION_SORT_COLUMNS,
    StorageLocationRepository,
    get_warehouse_in_org,
)


def location_view(row: StorageLocation) -> LocationView:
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
        created_at=row.created_at,
        updated_at=row.updated_at,
        deactivated_at=row.deactivated_at,
    )


def get_location(
    session: SASession, location_id: uuid.UUID, org_id: uuid.UUID
) -> LocationView | None:
    """Public read facade for later modules (inventory). DTO only."""
    row = StorageLocationRepository(session).get_in_org(location_id, org_id)
    return None if row is None else location_view(row)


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
    if get_warehouse_in_org(session, warehouse_id, org_id) is None:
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
    return [location_view(row) for row in rows]


def get_ancestors(
    session: SASession, org_id: uuid.UUID, location_id: uuid.UUID
) -> list[LocationView]:
    """Nearest parent first, root last. Bounded by MAX_ANCESTORS."""
    repo = StorageLocationRepository(session)
    if repo.get_in_org(location_id, org_id) is None:
        raise LocationNotFoundError()
    out: list[LocationView] = []
    for ancestor_id in repo.ancestor_ids(location_id, org_id)[:MAX_ANCESTORS]:
        row = repo.get_in_org(ancestor_id, org_id)
        if row is not None:
            out.append(location_view(row))
    return out


def get_subtree(
    session: SASession, org_id: uuid.UUID, location_id: uuid.UUID
) -> list[LocationNodeView]:
    """Root first (depth 0), then breadth-first by code order.

    Explicitly refuses oversized trees rather than silently truncating, so a
    caller can never mistake a partial tree for a complete one.
    """
    repo = StorageLocationRepository(session)
    root = repo.get_in_org(location_id, org_id)
    if root is None:
        raise LocationNotFoundError()
    out: list[LocationNodeView] = [LocationNodeView(location_view(root), 0)]
    level = [root.id]
    depth = 0
    while level and depth < MAX_ANCESTORS:
        children = repo.children_of(level, org_id)
        if not children:
            break
        depth += 1
        if len(out) + len(children) > MAX_SUBTREE_NODES:
            raise LocationSubtreeTooLargeError()
        out.extend(LocationNodeView(location_view(child), depth) for child in children)
        level = [child.id for child in children]
    return out
