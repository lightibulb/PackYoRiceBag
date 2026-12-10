"""Config HTTP edge. Thin: parse, delegate, return views.

No route commits (P0.1 rule 22). No route imports infrastructure (P0.2 D6).
Domain errors subclass AppError and reach the central RFC 9457 handler; routes do not
convert them to HTTPException.

Branch-in-organization integrity is enforced by the composite foreign key, surfaced as
config.branch_not_in_organization. Routes perform no cross-module table reads.
"""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session as SASession

from pyrb.modules.config.api import schemas
from pyrb.modules.config.application import permissions as perms
from pyrb.modules.config.application import queries
from pyrb.modules.config.application.authorization import (
    ORG_READ_CAPABILITIES,
    ORG_WRITE_CAPABILITIES,
)
from pyrb.modules.config.application.commands import settings as config_commands
from pyrb.modules.config.application.dto import SettingValueView
from pyrb.modules.config.application.registry import SCOPE_BRANCH, SCOPE_SYSTEM, definitions
from pyrb.modules.iam import AuthorizationContext, PlatformContext, Principal
from pyrb.modules.iam.api import (
    require_any_permission,
    require_authenticated,
    require_platform_permission,
)
from pyrb.platform.db import session_dependency
from pyrb.platform.errors import ValidationFailure

router = APIRouter(prefix="/api/v1/config", tags=["config"])

SessionDep = Annotated[SASession, Depends(session_dependency)]


def _value_response(view: SettingValueView) -> schemas.SettingValueResponse:
    return schemas.SettingValueResponse(
        key=view.key,
        scope=view.scope,
        organization_id=view.organization_id,
        branch_id=view.branch_id,
        value=view.value,
        version=view.version,
        updated_at=view.updated_at,
        updated_by_id=view.updated_by_id,
    )


def _require_branch_id(scope: str, branch_id: uuid.UUID | None) -> uuid.UUID | None:
    if scope == SCOPE_BRANCH:
        if branch_id is None:
            raise ValidationFailure("branch_id is required when scope is 'branch'")
        return branch_id
    return None


@router.get("/keys", response_model=list[str])
def list_keys(
    principal: Annotated[Principal, Depends(require_authenticated)],
) -> list[str]:
    """Authenticated catalogue of registered key NAMES (never values).

    P1R-2 8.4: anonymous exposure removed; no functional loss for clients.
    """
    return [d.key for d in definitions()]


@router.get("/resolve", response_model=schemas.ResolvedResponse)
def resolve_value(
    session: SessionDep,
    org_ctx: Annotated[
        AuthorizationContext, Depends(require_any_permission(*ORG_READ_CAPABILITIES))
    ],
    key: Annotated[str, Query(min_length=1, max_length=120)],
    branch_id: uuid.UUID | None = None,
) -> schemas.ResolvedResponse:
    row = queries.resolve_effective(session, org_ctx, key=key, branch_id=branch_id)
    return schemas.ResolvedResponse(**row)


@router.get("/effective", response_model=list[schemas.ResolvedResponse])
def list_effective_values(
    session: SessionDep,
    org_ctx: Annotated[
        AuthorizationContext, Depends(require_any_permission(*ORG_READ_CAPABILITIES))
    ],
    branch_id: uuid.UUID | None = None,
) -> list[schemas.ResolvedResponse]:
    rows = queries.list_effective_authorized(session, org_ctx, branch_id=branch_id)
    return [schemas.ResolvedResponse(**row) for row in rows]


@router.get("/values", response_model=list[schemas.SettingValueResponse])
def list_values(
    session: SessionDep,
    org_ctx: Annotated[
        AuthorizationContext, Depends(require_any_permission(*ORG_READ_CAPABILITIES))
    ],
    scope: Annotated[schemas.Scope, Query()] = "organization",
    branch_id: uuid.UUID | None = None,
) -> list[schemas.SettingValueResponse]:
    if scope == SCOPE_SYSTEM:
        raise ValidationFailure("use /api/v1/config/system/values for system scope")
    views = queries.list_stored_authorized(
        session,
        org_ctx,
        scope=scope,
        branch_id=_require_branch_id(scope, branch_id),
    )
    return [_value_response(v) for v in views]


@router.put("/values", response_model=schemas.SettingValueResponse)
def set_value(
    body: schemas.SetValueRequest,
    session: SessionDep,
    org_ctx: Annotated[
        AuthorizationContext, Depends(require_any_permission(*ORG_WRITE_CAPABILITIES))
    ],
) -> schemas.SettingValueResponse:
    if body.scope == SCOPE_SYSTEM:
        raise ValidationFailure("use /api/v1/config/system/values for system scope")
    row = config_commands.handle_set_value(
        session,
        org_ctx,
        key=body.key,
        value=body.value,
        scope=body.scope,
        org_id=org_ctx.org_id,
        branch_id=_require_branch_id(body.scope, body.branch_id),
        expected_version=body.expected_version,
        reason=body.reason,
    )
    return _value_response(queries.value_view(row, redact_sensitive=True))


@router.delete("/values", status_code=status.HTTP_204_NO_CONTENT)
def reset_value(
    body: schemas.ResetValueRequest,
    session: SessionDep,
    org_ctx: Annotated[
        AuthorizationContext, Depends(require_any_permission(*ORG_WRITE_CAPABILITIES))
    ],
) -> None:
    if body.scope == SCOPE_SYSTEM:
        raise ValidationFailure("use /api/v1/config/system/values for system scope")
    config_commands.handle_reset_value(
        session,
        org_ctx,
        key=body.key,
        scope=body.scope,
        org_id=org_ctx.org_id,
        branch_id=_require_branch_id(body.scope, body.branch_id),
        expected_version=body.expected_version,
        reason=body.reason,
    )


@router.get("/system/values", response_model=list[schemas.SettingValueResponse])
def list_system_values(
    session: SessionDep,
    platform: Annotated[
        PlatformContext, Depends(require_platform_permission(perms.PLATFORM_SYSTEM_CONFIG_READ))
    ],
) -> list[schemas.SettingValueResponse]:
    views = queries.list_stored_values(
        session,
        scope=SCOPE_SYSTEM,
        org_id=None,
        branch_id=None,
        redact_sensitive=True,
    )
    return [_value_response(v) for v in views]


@router.put("/system/values", response_model=schemas.SettingValueResponse)
def set_system_value(
    body: schemas.SystemSetValueRequest,
    session: SessionDep,
    platform: Annotated[
        PlatformContext,
        Depends(require_platform_permission(perms.PLATFORM_SYSTEM_CONFIG_UPDATE)),
    ],
) -> schemas.SettingValueResponse:
    row = config_commands.handle_set_system_value(
        session,
        platform,
        key=body.key,
        value=body.value,
        expected_version=body.expected_version,
        reason=body.reason,
    )
    return _value_response(queries.value_view(row, redact_sensitive=True))
