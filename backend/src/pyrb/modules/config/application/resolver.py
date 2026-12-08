"""Configuration resolver.

Precedence: branch -> organization -> system -> code default, restricted by the key's
allowed_scopes. Returns provenance so callers can distinguish an override from a default.

A branch_id belonging to another organization simply matches no branch-scope row, so
resolution falls through to the organization/system/default. That is correct isolation,
not a silent fallback: no foreign value is ever read.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.orm import Session as SASession

from pyrb.modules.config.application.branch_scope import assert_branch_usable
from pyrb.modules.config.application.dto import ResolvedValue
from pyrb.modules.config.application.registry import (
    SCOPE_BRANCH,
    SCOPE_ORGANIZATION,
    SCOPE_SYSTEM,
    ConfigKeyUnknownError,
    ConfigKeyUnsetError,
    SettingDefinition,
    ValueType,
    get,
)
from pyrb.modules.config.infrastructure.repositories import ConfigValueRepository


def _deserialize(stored_value: Any, defn: SettingDefinition) -> ValueType:
    """JSONB already holds the serialized form the validator accepts."""
    return defn.validate(stored_value)


def resolve(
    session: SASession,
    *,
    key: str,
    org_id: uuid.UUID,
    branch_id: uuid.UUID | None = None,
) -> ResolvedValue:
    defn = get(key)
    if defn is None:
        raise ConfigKeyUnknownError()

    if branch_id is not None:
        # F4: an invalid or foreign branch must not widen into org/system/default.
        assert_branch_usable(session, org_id, branch_id, require_active=False)
    repo = ConfigValueRepository(session)

    if branch_id is not None and defn.accepts_scope(SCOPE_BRANCH):
        row = repo.get(key, SCOPE_BRANCH, org_id, branch_id)
        if row is not None:
            return ResolvedValue(
                key=key,
                value=_deserialize(row.value, defn),
                source=SCOPE_BRANCH,
                version=row.version,
                sensitive=defn.sensitive,
            )

    if defn.accepts_scope(SCOPE_ORGANIZATION):
        row = repo.get(key, SCOPE_ORGANIZATION, org_id, None)
        if row is not None:
            return ResolvedValue(
                key=key,
                value=_deserialize(row.value, defn),
                source=SCOPE_ORGANIZATION,
                version=row.version,
                sensitive=defn.sensitive,
            )

    if defn.accepts_scope(SCOPE_SYSTEM):
        row = repo.get(key, SCOPE_SYSTEM, None, None)
        if row is not None:
            return ResolvedValue(
                key=key,
                value=_deserialize(row.value, defn),
                source=SCOPE_SYSTEM,
                version=row.version,
                sensitive=defn.sensitive,
            )

    if defn.default is not None:
        return ResolvedValue(
            key=key,
            value=defn.default,
            source="default",
            version=None,
            sensitive=defn.sensitive,
        )

    raise ConfigKeyUnsetError()
