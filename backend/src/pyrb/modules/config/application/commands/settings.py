"""Configuration command handlers. One transaction per handler (P0.1 rule 22).

Writes are atomic with their audit event: if the audit insert fails, the value change
rolls back (P1.4 same-transaction policy for critical mutations).

Optimistic concurrency: the caller supplies the expected version. A missing row expects
None; an existing row expects its current version. Mismatches fail closed.

Branch-in-organization integrity is enforced by the composite foreign key
fk_config_setting_value_branch_org, not by an application pre-check. That specific
violation is translated into its own domain error so it is never reported as a
version conflict.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as SASession

from pyrb.modules.config.application import permissions as perms
from pyrb.modules.config.application.authorization import assert_write, authorize_branch_write
from pyrb.modules.config.application.branch_scope import assert_branch_usable
from pyrb.modules.config.application.registry import (
    SCOPE_BRANCH,
    SCOPE_SYSTEM,
    ConfigKeyUnknownError,
    ConfigScopeNotAllowedError,
    SettingDefinition,
    get,
)
from pyrb.modules.config.infrastructure.models import SettingValue
from pyrb.modules.config.infrastructure.repositories import ConfigValueRepository
from pyrb.modules.iam import (
    AuthorizationContext,
    AuthorizationDeniedError,
    PlatformContext,
    assert_platform_capability,
    require_active_organization,
)
from pyrb.platform.audit.catalogue import (
    CATEGORY_SYSTEM_CONFIG,
    CONFIG_VALUE_RESET,
    CONFIG_VALUE_UPDATED,
)
from pyrb.platform.audit.context import AuditResource
from pyrb.platform.audit.service import AuditRecorder, user_action_spec
from pyrb.platform.errors import AppError, integrity_constraint_name
from pyrb.platform.ids import uuid7

ACTION_UPDATED = CONFIG_VALUE_UPDATED
ACTION_RESET = CONFIG_VALUE_RESET

_BRANCH_FK = "fk_config_setting_value_branch_org"


class ConfigVersionConflictError(AppError):
    status_code = 409
    code = "config.version_conflict"
    title = "Configuration Version Conflict"
    safe_detail = "The value was modified concurrently; refresh and retry."


class ConfigBranchNotInOrganizationError(AppError):
    status_code = 422
    code = "config.branch_not_in_organization"
    title = "Branch Not In Organization"
    safe_detail = "The branch does not belong to the supplied organization."


def _translate_integrity_error(exc: IntegrityError) -> AppError:
    """Only the branch composite FK maps to a domain error (G4).

    Any other integrity failure is re-raised so it remains observable rather than
    being disguised as a version conflict.
    """
    if integrity_constraint_name(exc) == _BRANCH_FK:
        return ConfigBranchNotInOrganizationError()
    raise exc


def _authorize_write(
    session: SASession,
    context: AuthorizationContext,
    *,
    scope: str,
    org_id: uuid.UUID | None,
    branch_id: uuid.UUID | None,
) -> tuple[uuid.UUID, uuid.UUID | None]:
    """Authorize one configuration write and return its verified scope keys.

    Organization scope uses the organization context's config:organization.update
    capability and never carries a branch_id. Branch scope requires a verified
    BranchContext (active membership + active branch assignment + branch-scoped
    config:branch.update grant); organization permissions never satisfy it. The
    returned identifiers come from the verified context, never from the caller.
    """
    if scope == SCOPE_BRANCH:
        branch_ctx = authorize_branch_write(session, context, branch_id)
        if org_id != branch_ctx.org_id:
            raise AuthorizationDeniedError()
        require_active_organization(session, branch_ctx.org_id)
        assert_branch_usable(session, branch_ctx.org_id, branch_ctx.branch_id, require_active=True)
        return branch_ctx.org_id, branch_ctx.branch_id

    assert_write(context, scope)
    # The row must land in the AUTHENTICATED organization. A caller-supplied
    # org_id that differs from the verified context is a cross-tenant write.
    if org_id != context.org_id or branch_id is not None:
        raise AuthorizationDeniedError()
    require_active_organization(session, context.org_id)
    return context.org_id, None


def _serialize(value: Any, defn: SettingDefinition) -> Any:
    if defn.value_type == "decimal":
        return str(value)
    if defn.value_type == "date" and isinstance(value, date):
        return value.isoformat()
    return value


def _redact_for_audit(value: Any, defn: SettingDefinition) -> Any:
    return "[REDACTED]" if defn.sensitive else value


def _definition_for_scope(key: str, scope: str) -> SettingDefinition:
    defn = get(key)
    if defn is None:
        raise ConfigKeyUnknownError()
    if not defn.accepts_scope(scope):
        raise ConfigScopeNotAllowedError()
    return defn


def _audit_metadata(
    *,
    key: str,
    scope: str,
    defn: SettingDefinition,
    new_value: Any,
    previous_value: Any,
    version: int,
    reason: str | None,
) -> dict[str, Any]:
    return {
        "setting_key": key,
        "scope": scope,
        "new_value": _redact_for_audit(new_value, defn),
        "previous_value": (
            _redact_for_audit(previous_value, defn) if previous_value is not None else None
        ),
        "version": version,
        "reason": reason,
    }


def handle_set_value(
    session: SASession,
    context: AuthorizationContext,
    *,
    key: str,
    value: Any,
    scope: str,
    org_id: uuid.UUID | None,
    branch_id: uuid.UUID | None,
    expected_version: int | None,
    reason: str | None = None,
) -> SettingValue:
    if scope == SCOPE_SYSTEM:
        raise ConfigScopeNotAllowedError()
    defn = _definition_for_scope(key, scope)
    verified_org_id, verified_branch_id = _authorize_write(
        session,
        context,
        scope=scope,
        org_id=org_id,
        branch_id=branch_id,
    )

    serialized = _serialize(defn.validate(value), defn)
    repo = ConfigValueRepository(session)
    existing = repo.get_for_update(key, scope, verified_org_id, verified_branch_id)

    previous_value = existing.value if existing is not None else None
    if existing is None:
        if expected_version is not None:
            raise ConfigVersionConflictError()
        row = SettingValue(
            id=uuid7(),
            key=key,
            scope=scope,
            organization_id=verified_org_id,
            branch_id=verified_branch_id,
            value=serialized,
            version=1,
            updated_by_id=context.user_id,
            updated_at=datetime.now(UTC),
        )
        repo.add(row)
        new_version = 1
    else:
        if expected_version is None or expected_version != existing.version:
            raise ConfigVersionConflictError()
        existing.value = serialized
        existing.version += 1
        existing.updated_by_id = context.user_id
        existing.updated_at = datetime.now(UTC)
        row = existing
        new_version = existing.version

    AuditRecorder(session).record(
        user_action_spec(
            action=ACTION_UPDATED,
            category=CATEGORY_SYSTEM_CONFIG,
            user_id=context.user_id,
            org_id=verified_org_id,
            resource=AuditResource(type="config_value", id=key),
            metadata=_audit_metadata(
                key=key,
                scope=scope,
                defn=defn,
                new_value=serialized,
                previous_value=previous_value,
                version=new_version,
                reason=reason,
            ),
        )
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise _translate_integrity_error(exc) from exc
    return row


def handle_reset_value(
    session: SASession,
    context: AuthorizationContext,
    *,
    key: str,
    scope: str,
    org_id: uuid.UUID | None,
    branch_id: uuid.UUID | None,
    expected_version: int,
    reason: str | None = None,
) -> None:
    if scope == SCOPE_SYSTEM:
        raise ConfigScopeNotAllowedError()
    defn = _definition_for_scope(key, scope)
    verified_org_id, verified_branch_id = _authorize_write(
        session,
        context,
        scope=scope,
        org_id=org_id,
        branch_id=branch_id,
    )

    repo = ConfigValueRepository(session)
    existing = repo.get_for_update(key, scope, verified_org_id, verified_branch_id)
    if existing is None:
        raise ConfigKeyUnknownError()
    if existing.version != expected_version:
        raise ConfigVersionConflictError()

    previous_value = existing.value
    repo.delete(existing)

    AuditRecorder(session).record(
        user_action_spec(
            action=ACTION_RESET,
            category=CATEGORY_SYSTEM_CONFIG,
            user_id=context.user_id,
            org_id=verified_org_id,
            resource=AuditResource(type="config_value", id=key),
            metadata={
                "setting_key": key,
                "scope": scope,
                "previous_value": _redact_for_audit(previous_value, defn),
                "version": expected_version,
                "reason": reason,
            },
        )
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise _translate_integrity_error(exc) from exc


def handle_set_system_value(
    session: SASession,
    context: PlatformContext,
    *,
    key: str,
    value: Any,
    expected_version: int | None,
    reason: str | None = None,
) -> SettingValue:
    """Platform-scope write. Owns its transaction; the route never commits."""
    assert_platform_capability(context, perms.PLATFORM_SYSTEM_CONFIG_UPDATE)
    defn = _definition_for_scope(key, SCOPE_SYSTEM)

    serialized = _serialize(defn.validate(value), defn)
    repo = ConfigValueRepository(session)
    existing = repo.get_for_update(key, SCOPE_SYSTEM, None, None)

    previous_value = existing.value if existing is not None else None
    if existing is None:
        if expected_version is not None:
            raise ConfigVersionConflictError()
        row = SettingValue(
            id=uuid7(),
            key=key,
            scope=SCOPE_SYSTEM,
            organization_id=None,
            branch_id=None,
            value=serialized,
            version=1,
            updated_by_id=context.user_id,
            updated_at=datetime.now(UTC),
        )
        repo.add(row)
        new_version = 1
    else:
        if expected_version is None or expected_version != existing.version:
            raise ConfigVersionConflictError()
        existing.value = serialized
        existing.version += 1
        existing.updated_by_id = context.user_id
        existing.updated_at = datetime.now(UTC)
        row = existing
        new_version = existing.version

    AuditRecorder(session).record(
        user_action_spec(
            action=ACTION_UPDATED,
            category=CATEGORY_SYSTEM_CONFIG,
            user_id=context.user_id,
            resource=AuditResource(type="config_value", id=key),
            metadata=_audit_metadata(
                key=key,
                scope=SCOPE_SYSTEM,
                defn=defn,
                new_value=serialized,
                previous_value=previous_value,
                version=new_version,
                reason=reason,
            ),
        )
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise _translate_integrity_error(exc) from exc
    return row
