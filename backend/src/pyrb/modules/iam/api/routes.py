"""IAM HTTP edge. Thin routes: parse, delegate, return.

No route commits a transaction and no route imports infrastructure (P0.2 D6).
Every administrative route is protected by require_permission (ADR-010, ADR-019).
"""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, Header, Request, Response
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam.api import schemas
from pyrb.modules.iam.api.dependencies import (
    SESSION_COOKIE_NAME,
    require_any_permission,
    require_authenticated,
    require_login_rate_limit,
    require_permission,
    require_platform_permission,
)
from pyrb.modules.iam.application import permissions as catalogue
from pyrb.modules.iam.application import queries
from pyrb.modules.iam.application.authorization import (
    AuthorizationContext,
    PlatformContext,
    resolve_permissions,
)
from pyrb.modules.iam.application.commands import auth, grants, platform_users, roles, users
from pyrb.modules.iam.application.dto import RoleView, UserView
from pyrb.modules.iam.application.principal import Principal
from pyrb.platform.db import session_dependency

router = APIRouter(tags=["iam"])

SessionDep = Annotated[SASession, Depends(session_dependency)]


def _disable_auth_response_caching(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"


def _role_response(view: RoleView) -> schemas.RoleResponse:
    return schemas.RoleResponse(
        role_id=view.role_id,
        org_id=view.org_id,
        name=view.name,
        description=view.description,
        is_system=view.is_system,
        is_active=view.is_active,
    )


def _user_response(view: UserView) -> schemas.UserResponse:
    return schemas.UserResponse(
        user_id=view.user_id,
        login_identity=view.login_identity,
        display_name=view.display_name,
        is_active=view.is_active,
    )


@router.post(
    "/api/v1/auth/login",
    response_model=schemas.LoginResponse,
    dependencies=[Depends(require_login_rate_limit)],
)
def login(
    body: schemas.LoginRequest,
    request: Request,
    response: Response,
    session: SessionDep,
) -> schemas.LoginResponse:
    _disable_auth_response_caching(response)
    security = request.app.state.settings.security
    session_token, csrf_token, principal = auth.handle_login(
        session,
        security,
        login_identity=body.login_identity,
        password=body.password,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )

    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=session_token,
        httponly=True,
        secure=security.cookie_secure,
        samesite="lax",
    )

    return schemas.LoginResponse(
        csrf_token=csrf_token,
        user_id=principal.user_id,
        display_name=principal.display_name,
    )


@router.post("/api/v1/auth/logout", status_code=204)
def logout(
    request: Request,
    response: Response,
    session: SessionDep,
    session_token: Annotated[str | None, Cookie(alias=SESSION_COOKIE_NAME)] = None,
    x_csrf_token: Annotated[str | None, Header(alias="x-csrf-token")] = None,
) -> None:
    _disable_auth_response_caching(response)
    if session_token is not None:
        auth.handle_logout(
            session,
            request.app.state.settings.security,
            session_token=session_token,
            csrf_token=x_csrf_token,
        )

    response.delete_cookie(SESSION_COOKIE_NAME)


@router.get("/api/v1/auth/session", response_model=schemas.SessionResponse)
def get_session(
    response: Response,
    principal: Annotated[Principal, Depends(require_authenticated)],
) -> schemas.SessionResponse:
    _disable_auth_response_caching(response)
    return schemas.SessionResponse(
        user_id=principal.user_id,
        display_name=principal.display_name,
        is_active=principal.is_active,
    )


@router.get(
    "/api/v1/iam/permissions",
    response_model=list[schemas.PermissionResponse],
)
def list_permissions(
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(catalogue.PERMISSIONS_READ)),
    ],
) -> list[schemas.PermissionResponse]:
    return [
        schemas.PermissionResponse(
            code=view.code,
            module=view.module,
            description=view.description,
        )
        for view in queries.list_permissions(session)
    ]


@router.get("/api/v1/iam/roles", response_model=list[schemas.RoleResponse])
def list_roles(
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(catalogue.ROLES_READ)),
    ],
) -> list[schemas.RoleResponse]:
    return [_role_response(view) for view in queries.list_roles(session, context.org_id)]


@router.get("/api/v1/iam/users", response_model=list[schemas.UserResponse])
def list_users(
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(catalogue.USERS_READ)),
    ],
) -> list[schemas.UserResponse]:
    return [_user_response(view) for view in queries.list_org_users(session, context.org_id)]


@router.post(
    "/api/v1/iam/roles",
    response_model=schemas.RoleResponse,
    status_code=201,
)
def create_role(
    body: schemas.RoleCreateRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(catalogue.ROLES_CREATE)),
    ],
) -> schemas.RoleResponse:
    role = roles.handle_create_role(
        session,
        context,
        name=body.name,
        description=body.description,
        permission_codes=frozenset(body.permission_codes),
    )
    return _role_response(queries.role_view(role))


@router.patch(
    "/api/v1/iam/roles/{role_id}",
    response_model=schemas.RoleResponse,
)
def update_role(
    role_id: uuid.UUID,
    body: schemas.RoleUpdateRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(catalogue.ROLES_UPDATE)),
    ],
) -> schemas.RoleResponse:
    role = roles.handle_update_role(
        session,
        context,
        role_id=role_id,
        name=body.name,
        description=body.description,
    )
    return _role_response(queries.role_view(role))


@router.post(
    "/api/v1/iam/roles/{role_id}/deactivate",
    response_model=schemas.RoleResponse,
)
def deactivate_role(
    role_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(catalogue.ROLES_DEACTIVATE)),
    ],
) -> schemas.RoleResponse:
    role = roles.handle_deactivate_role(session, context, role_id=role_id)
    return _role_response(queries.role_view(role))


@router.put(
    "/api/v1/iam/roles/{role_id}/permissions",
    response_model=list[str],
)
def replace_role_permissions(
    role_id: uuid.UUID,
    body: schemas.RolePermissionsRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(
            require_any_permission(
                catalogue.ROLE_PERMISSIONS_ASSIGN, catalogue.ROLE_PERMISSIONS_REVOKE
            )
        ),
    ],
) -> list[str]:
    codes = roles.handle_replace_role_permissions(
        session,
        context,
        role_id=role_id,
        permission_codes=frozenset(body.permission_codes),
    )
    return sorted(codes)


@router.post(
    "/api/v1/iam/users",
    response_model=schemas.UserResponse,
    status_code=201,
)
def create_user(
    body: schemas.UserCreateRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(catalogue.USERS_CREATE)),
    ],
) -> schemas.UserResponse:
    user = users.handle_create_user(
        session,
        context,
        login_identity=body.login_identity,
        password=body.password,
        display_name=body.display_name,
    )
    return _user_response(queries.user_view(user))


@router.post("/api/v1/iam/memberships", status_code=204)
def grant_membership(
    body: schemas.MembershipRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(catalogue.MEMBERSHIPS_GRANT)),
    ],
) -> None:
    grants.handle_grant_membership(session, context, user_id=body.user_id)


@router.delete("/api/v1/iam/memberships/{user_id}", status_code=204)
def revoke_membership(
    user_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(catalogue.MEMBERSHIPS_REVOKE)),
    ],
) -> None:
    grants.handle_revoke_membership(session, context, user_id=user_id)


@router.post("/api/v1/iam/users/{user_id}/roles", status_code=204)
def grant_role(
    user_id: uuid.UUID,
    body: schemas.RoleGrantRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(catalogue.USER_ROLES_GRANT)),
    ],
) -> None:
    grants.handle_grant_role(
        session,
        context,
        user_id=user_id,
        role_id=body.role_id,
    )


@router.delete(
    "/api/v1/iam/users/{user_id}/roles/{role_id}",
    status_code=204,
)
def revoke_role(
    user_id: uuid.UUID,
    role_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(catalogue.USER_ROLES_REVOKE)),
    ],
) -> None:
    grants.handle_revoke_role(
        session,
        context,
        user_id=user_id,
        role_id=role_id,
    )


@router.get(
    "/api/v1/iam/users/{user_id}/permissions",
    response_model=schemas.EffectivePermissionsResponse,
)
def effective_permissions(
    user_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext,
        Depends(require_permission(catalogue.USERS_READ)),
    ],
) -> schemas.EffectivePermissionsResponse:
    codes = resolve_permissions(session, user_id, context.org_id)
    return schemas.EffectivePermissionsResponse(
        user_id=user_id,
        org_id=context.org_id,
        permissions=sorted(codes),
    )


@router.post(
    "/api/v1/iam/platform/users/{user_id}/deactivate",
    response_model=schemas.UserResponse,
)
def platform_deactivate_user(
    user_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        PlatformContext,
        Depends(require_platform_permission(catalogue.PLATFORM_USERS_DEACTIVATE)),
    ],
) -> schemas.UserResponse:
    user = platform_users.handle_platform_set_user_active(
        session, context, user_id=user_id, active=False
    )
    return _user_response(queries.user_view(user))


@router.post(
    "/api/v1/iam/platform/users/{user_id}/activate",
    response_model=schemas.UserResponse,
)
def platform_activate_user(
    user_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        PlatformContext,
        Depends(require_platform_permission(catalogue.PLATFORM_USERS_ACTIVATE)),
    ],
) -> schemas.UserResponse:
    user = platform_users.handle_platform_set_user_active(
        session, context, user_id=user_id, active=True
    )
    return _user_response(queries.user_view(user))
