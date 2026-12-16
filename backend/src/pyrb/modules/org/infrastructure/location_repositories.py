"""P2.4 repositories. Org-scoped, NEVER committing (P0.1 rule 22).

Lock order: org.organization FOR SHARE (require_active_organization) ->
location-hierarchy advisory lock -> org.warehouse FOR SHARE -> parent read ->
org.storage_location FOR UPDATE (populate_existing=True, post-lock re-check).

Hierarchy-wide invariants (cycle, depth) cannot be protected by a single row
lock, so an organization-scoped advisory transaction lock serializes hierarchy
mutations (ADR-022 D5 precedent; the DB trigger is the backstop).
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import Select, select, text
from sqlalchemy.orm import Session as SASession

from pyrb.modules.org.infrastructure.location_models import StorageLocation
from pyrb.modules.org.infrastructure.models import Warehouse

LOCATION_SORT_COLUMNS = {
    "code": StorageLocation.code,
    "name": StorageLocation.name,
    "created_at": StorageLocation.created_at,
}


def escape_like(q: str) -> str:
    return q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def lock_location_hierarchy(session: SASession, org_id: uuid.UUID) -> None:
    """Transaction-scoped advisory lock; released at commit/rollback."""
    session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:lock_key)::bigint)"),
        {"lock_key": f"org.storage_location:{org_id}"},
    )


def get_warehouse_in_org(
    session: SASession, warehouse_id: uuid.UUID, org_id: uuid.UUID
) -> Warehouse | None:
    stmt = select(Warehouse).where(
        Warehouse.id == warehouse_id, Warehouse.organization_id == org_id
    )
    return session.execute(stmt).scalar_one_or_none()


def lock_warehouse_for_share(
    session: SASession, warehouse_id: uuid.UUID, org_id: uuid.UUID
) -> Warehouse | None:
    stmt = (
        select(Warehouse)
        .where(Warehouse.id == warehouse_id, Warehouse.organization_id == org_id)
        .with_for_update(read=True)
        .execution_options(populate_existing=True)
    )
    return session.execute(stmt).scalar_one_or_none()


class StorageLocationRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get_in_org(self, location_id: uuid.UUID, org_id: uuid.UUID) -> StorageLocation | None:
        stmt = select(StorageLocation).where(
            StorageLocation.id == location_id,
            StorageLocation.organization_id == org_id,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_for_update(self, location_id: uuid.UUID, org_id: uuid.UUID) -> StorageLocation | None:
        stmt = (
            select(StorageLocation)
            .where(
                StorageLocation.id == location_id,
                StorageLocation.organization_id == org_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def ancestor_ids(self, location_id: uuid.UUID, org_id: uuid.UUID) -> list[uuid.UUID]:
        """Bounded parent walk (caller holds the hierarchy advisory lock)."""
        out: list[uuid.UUID] = []
        current = self.get_in_org(location_id, org_id)
        while current is not None and current.parent_id is not None:
            if current.parent_id in out or current.parent_id == location_id:
                break
            out.append(current.parent_id)
            current = self.get_in_org(current.parent_id, org_id)
        return out

    def children_of(self, parent_ids: list[uuid.UUID], org_id: uuid.UUID) -> list[StorageLocation]:
        """One query per hierarchy level: no N+1, deterministic ordering."""
        if not parent_ids:
            return []
        stmt = (
            select(StorageLocation)
            .where(
                StorageLocation.organization_id == org_id,
                StorageLocation.parent_id.in_(parent_ids),
            )
            .order_by(StorageLocation.code, StorageLocation.id)
        )
        return list(self._session.execute(stmt).scalars().all())

    def has_children(self, location_id: uuid.UUID) -> bool:
        stmt = select(StorageLocation.id).where(StorageLocation.parent_id == location_id).limit(1)
        return self._session.execute(stmt).scalar_one_or_none() is not None

    def has_active_children(self, location_id: uuid.UUID) -> bool:
        stmt = (
            select(StorageLocation.id)
            .where(
                StorageLocation.parent_id == location_id,
                StorageLocation.status == "active",
            )
            .limit(1)
        )
        return self._session.execute(stmt).scalar_one_or_none() is not None

    def list_in_warehouse(
        self,
        org_id: uuid.UUID,
        warehouse_id: uuid.UUID,
        *,
        q: str | None,
        location_type: str | None,
        purpose: str | None,
        status: str | None,
        parent_id: uuid.UUID | None,
        roots_only: bool,
        sort_by: str,
        descending: bool,
        limit: int,
        offset: int,
    ) -> list[StorageLocation]:
        stmt: Select[Any] = select(StorageLocation).where(
            StorageLocation.organization_id == org_id,
            StorageLocation.warehouse_id == warehouse_id,
        )
        if q is not None:
            pattern = f"%{escape_like(q)}%"
            stmt = stmt.where(
                StorageLocation.code.ilike(pattern, escape="\\")
                | StorageLocation.name.ilike(pattern, escape="\\")
            )
        if location_type is not None:
            stmt = stmt.where(StorageLocation.location_type == location_type)
        if purpose is not None:
            stmt = stmt.where(StorageLocation.purpose == purpose)
        if status is not None:
            stmt = stmt.where(StorageLocation.status == status)
        if roots_only:
            stmt = stmt.where(StorageLocation.parent_id.is_(None))
        elif parent_id is not None:
            stmt = stmt.where(StorageLocation.parent_id == parent_id)
        column = LOCATION_SORT_COLUMNS[sort_by]
        ordering = column.desc() if descending else column.asc()
        stmt = stmt.order_by(ordering, StorageLocation.id).limit(limit).offset(offset)
        return list(self._session.execute(stmt).scalars().all())

    def add(self, location: StorageLocation) -> None:
        self._session.add(location)


def locations_by_ids(
    session: SASession, org_id: uuid.UUID, location_ids: list[uuid.UUID]
) -> list[StorageLocation]:
    """One bounded query per hierarchy level (P2R-F10). Never commits.

    Used for the upward ancestor closure so effective-status computation costs
    at most MAX_ANCESTORS queries per request, not one per returned row.
    """
    if not location_ids:
        return []
    stmt = select(StorageLocation).where(
        StorageLocation.organization_id == org_id,
        StorageLocation.id.in_(location_ids),
    )
    return list(session.execute(stmt).scalars().all())
