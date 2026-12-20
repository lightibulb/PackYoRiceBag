"""Config value repositories. Never commits. FOR UPDATE locking for update paths
so optimistic-version re-check sees the post-lock row, not an identity-map copy.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session as SASession

from pyrb.modules.config.infrastructure.models import SettingValue


def _valid_scope_ids(scope: str, org_id: uuid.UUID | None, branch_id: uuid.UUID | None) -> bool:
    """Scope shape guard mirroring the database CHECK constraint (D12 B3).

    Branch-scoped access always requires an explicit organization AND branch
    identifier, so no branch query can silently widen to an organization-wide
    or NULL-branch predicate.
    """
    if scope == "system":
        return org_id is None and branch_id is None
    if scope == "organization":
        return org_id is not None and branch_id is None
    if scope == "branch":
        return org_id is not None and branch_id is not None
    return False


class ConfigValueRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get(
        self,
        key: str,
        scope: str,
        org_id: uuid.UUID | None,
        branch_id: uuid.UUID | None,
    ) -> SettingValue | None:
        if not _valid_scope_ids(scope, org_id, branch_id):
            return None
        stmt = select(SettingValue).where(
            SettingValue.key == key,
            SettingValue.scope == scope,
            SettingValue.organization_id == (org_id if org_id is not None else None),
            SettingValue.branch_id == (branch_id if branch_id is not None else None),
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_for_update(
        self,
        key: str,
        scope: str,
        org_id: uuid.UUID | None,
        branch_id: uuid.UUID | None,
    ) -> SettingValue | None:
        if not _valid_scope_ids(scope, org_id, branch_id):
            return None
        stmt = (
            select(SettingValue)
            .where(
                SettingValue.key == key,
                SettingValue.scope == scope,
                SettingValue.organization_id == (org_id if org_id is not None else None),
                SettingValue.branch_id == (branch_id if branch_id is not None else None),
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def add(self, row: SettingValue) -> None:
        self._session.add(row)

    def delete(self, row: SettingValue) -> None:
        self._session.delete(row)

    def list_for_scope(
        self,
        scope: str,
        *,
        org_id: uuid.UUID | None,
        branch_id: uuid.UUID | None,
    ) -> list[SettingValue]:
        if not _valid_scope_ids(scope, org_id, branch_id):
            return []
        stmt = select(SettingValue).where(SettingValue.scope == scope)
        if scope == "organization":
            stmt = stmt.where(SettingValue.organization_id == org_id)
        if scope == "branch":
            stmt = stmt.where(
                SettingValue.organization_id == org_id,
                SettingValue.branch_id == branch_id,
            )
        if scope == "system":
            stmt = stmt.where(
                SettingValue.organization_id.is_(None),
                SettingValue.branch_id.is_(None),
            )
        return list(self._session.execute(stmt.order_by(SettingValue.key)).scalars().all())
