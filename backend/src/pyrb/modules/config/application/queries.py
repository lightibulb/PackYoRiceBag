"""Config read services and view builders.

Application owns the infrastructure import so routes stay thin (P0.2 D6).
Only ConfigKeyUnsetError is tolerated when listing effective values; every other
failure propagates. No broad exception swallowing.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.orm import Session as SASession

from pyrb.modules.config.application.authorization import (
    assert_read,
    authorize_branch_read,
)
from pyrb.modules.config.application.dto import ResolvedValue, SettingValueView
from pyrb.modules.config.application.registry import (
    SCOPE_BRANCH,
    SCOPE_ORGANIZATION,
    SCOPE_SYSTEM,
    ConfigKeyUnsetError,
    definitions,
    get,
)
from pyrb.modules.config.application.resolver import resolve
from pyrb.modules.config.infrastructure.models import SettingValue
from pyrb.modules.config.infrastructure.repositories import ConfigValueRepository
from pyrb.modules.iam import AuthorizationContext

_REDACTED = "[REDACTED]"


def value_view(row: SettingValue, *, redact_sensitive: bool) -> SettingValueView:
    defn = get(row.key)
    stored: Any = row.value
    if redact_sensitive and defn is not None and defn.sensitive:
        stored = _REDACTED
    return SettingValueView(
        key=row.key,
        scope=row.scope,
        organization_id=row.organization_id,
        branch_id=row.branch_id,
        value=stored,
        version=row.version,
        updated_at=row.updated_at,
        updated_by_id=row.updated_by_id,
    )


def resolved_view(resolved: ResolvedValue, *, redact_sensitive: bool) -> dict[str, Any]:
    value: Any = resolved.value
    if redact_sensitive and resolved.sensitive:
        value = _REDACTED
    return {
        "key": resolved.key,
        "value": value,
        "source": resolved.source,
        "version": resolved.version,
        "sensitive": resolved.sensitive,
    }


def list_stored_values(
    session: SASession,
    *,
    scope: str,
    org_id: uuid.UUID | None,
    branch_id: uuid.UUID | None,
    redact_sensitive: bool,
) -> list[SettingValueView]:
    if scope == SCOPE_SYSTEM and (org_id is not None or branch_id is not None):
        return []
    if scope == SCOPE_ORGANIZATION and org_id is None:
        return []
    if scope == SCOPE_BRANCH and (org_id is None or branch_id is None):
        return []

    rows = ConfigValueRepository(session).list_for_scope(scope, org_id=org_id, branch_id=branch_id)
    return [value_view(row, redact_sensitive=redact_sensitive) for row in rows]


def list_effective(
    session: SASession,
    *,
    org_id: uuid.UUID,
    branch_id: uuid.UUID | None,
    redact_sensitive: bool,
) -> list[dict[str, Any]]:
    """Every registered key with its resolved value. Keys that are unset and have no
    default are omitted; any other resolution failure propagates to the caller."""
    out: list[dict[str, Any]] = []
    for defn in definitions():
        try:
            resolved = resolve(session, key=defn.key, org_id=org_id, branch_id=branch_id)
        except ConfigKeyUnsetError:
            continue
        out.append(resolved_view(resolved, redact_sensitive=redact_sensitive))
    return out


def resolve_effective(
    session: SASession,
    context: AuthorizationContext,
    *,
    key: str,
    branch_id: uuid.UUID | None,
) -> dict[str, Any]:
    """Authorized single-key resolution (Batch F2, D12 B3).

    A branch-scoped read requires a verified BranchContext; the resolver is
    always called with the context's verified branch_id, never a caller value.
    """
    if branch_id is None:
        assert_read(context, SCOPE_ORGANIZATION)
        verified_org_id = context.org_id
        verified_branch_id = None
    else:
        branch_ctx = authorize_branch_read(session, context, branch_id)
        verified_org_id = branch_ctx.org_id
        verified_branch_id = branch_ctx.branch_id
    resolved = resolve(
        session,
        key=key,
        org_id=verified_org_id,
        branch_id=verified_branch_id,
    )
    return resolved_view(resolved, redact_sensitive=True)


def list_effective_authorized(
    session: SASession,
    context: AuthorizationContext,
    *,
    branch_id: uuid.UUID | None,
) -> list[dict[str, Any]]:
    """Authorized effective catalogue (Batch F2, D12 B3)."""
    if branch_id is None:
        assert_read(context, SCOPE_ORGANIZATION)
        verified_org_id = context.org_id
        verified_branch_id = None
    else:
        branch_ctx = authorize_branch_read(session, context, branch_id)
        verified_org_id = branch_ctx.org_id
        verified_branch_id = branch_ctx.branch_id
    return list_effective(
        session,
        org_id=verified_org_id,
        branch_id=verified_branch_id,
        redact_sensitive=True,
    )


def list_stored_authorized(
    session: SASession,
    context: AuthorizationContext,
    *,
    scope: str,
    branch_id: uuid.UUID | None,
) -> list[SettingValueView]:
    """Authorized stored-value listing (Batch F2, D12 B3).

    Branch scope requires a verified BranchContext and queries only the
    context's verified (org_id, branch_id) pair.
    """
    if scope == SCOPE_BRANCH:
        branch_ctx = authorize_branch_read(session, context, branch_id)
        return list_stored_values(
            session,
            scope=SCOPE_BRANCH,
            org_id=branch_ctx.org_id,
            branch_id=branch_ctx.branch_id,
            redact_sensitive=True,
        )
    assert_read(context, scope)
    return list_stored_values(
        session,
        scope=scope,
        org_id=context.org_id,
        branch_id=None,
        redact_sensitive=True,
    )
