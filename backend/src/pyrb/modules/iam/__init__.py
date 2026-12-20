"""iam public interface (ADR-026). Foreign modules import this root only.

LAZY by design (PEP 562). An eager facade would execute heavy application
imports whenever ANY submodule is imported, because importing a submodule
runs the parent package __init__. That dragged argon2 into pure domain
imports and created circular facade chains. Names resolve on first access.
"""

from __future__ import annotations

from importlib import import_module
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from pyrb.modules.iam.application import (
        permissions,
    )
    from pyrb.modules.iam.application.auth_service import (
        AccountLockedError,
        AuthenticationError,
        CsrfError,
        SessionExpiredError,
        hash_password,
    )
    from pyrb.modules.iam.application.authorization import (
        active_membership,
        authorize,
        authorize_branch,
        authorize_platform,
        require_active_organization,
        resolve_branch_permissions,
        resolve_permissions,
        resolve_platform_permissions,
    )
    from pyrb.modules.iam.application.password_policy import (
        validate_login_identity,
        validate_password,
    )
    from pyrb.modules.iam.application.principal import (
        Principal,
        build_auth_service,
    )
    from pyrb.modules.iam.application.provisioning import (
        ORG_ADMIN_ROLE,
        assert_login_identity_available,
        provision_initial_admin,
    )
    from pyrb.modules.iam.application.rate_limit import (
        RateLimitExceededError,
    )
    from pyrb.modules.iam.domain.authorization import (
        AuthorizationContext,
        BranchContext,
        PlatformContext,
        assert_no_escalation,
        assert_platform_capability,
    )
    from pyrb.modules.iam.domain.errors import (
        AuthorizationDeniedError,
        EscalationDeniedError,
        GrantConflictError,
        MembershipRequiredError,
        PermissionNotFoundError,
        PlatformAuthorityRequiredError,
        PlatformGrantProtectedError,
        PlatformRevokeReasonRequiredError,
        RoleNotFoundError,
        RoleProtectedError,
        SelfLockoutError,
        UserNotFoundError,
    )

_LAZY: dict[str, tuple[str, str]] = {
    "AccountLockedError": ("pyrb.modules.iam.application.auth_service", "AccountLockedError"),
    "AuthenticationError": ("pyrb.modules.iam.application.auth_service", "AuthenticationError"),
    "AuthorizationContext": ("pyrb.modules.iam.domain.authorization", "AuthorizationContext"),
    "AuthorizationDeniedError": ("pyrb.modules.iam.domain.errors", "AuthorizationDeniedError"),
    "BranchContext": ("pyrb.modules.iam.domain.authorization", "BranchContext"),
    "CsrfError": ("pyrb.modules.iam.application.auth_service", "CsrfError"),
    "EscalationDeniedError": ("pyrb.modules.iam.domain.errors", "EscalationDeniedError"),
    "GrantConflictError": ("pyrb.modules.iam.domain.errors", "GrantConflictError"),
    "MembershipRequiredError": ("pyrb.modules.iam.domain.errors", "MembershipRequiredError"),
    "ORG_ADMIN_ROLE": ("pyrb.modules.iam.application.provisioning", "ORG_ADMIN_ROLE"),
    "PermissionNotFoundError": ("pyrb.modules.iam.domain.errors", "PermissionNotFoundError"),
    "PlatformAuthorityRequiredError": (
        "pyrb.modules.iam.domain.errors",
        "PlatformAuthorityRequiredError",
    ),
    "PlatformContext": ("pyrb.modules.iam.domain.authorization", "PlatformContext"),
    "PlatformGrantProtectedError": (
        "pyrb.modules.iam.domain.errors",
        "PlatformGrantProtectedError",
    ),
    "PlatformRevokeReasonRequiredError": (
        "pyrb.modules.iam.domain.errors",
        "PlatformRevokeReasonRequiredError",
    ),
    "Principal": ("pyrb.modules.iam.application.principal", "Principal"),
    "RateLimitExceededError": ("pyrb.modules.iam.application.rate_limit", "RateLimitExceededError"),
    "RoleNotFoundError": ("pyrb.modules.iam.domain.errors", "RoleNotFoundError"),
    "RoleProtectedError": ("pyrb.modules.iam.domain.errors", "RoleProtectedError"),
    "SelfLockoutError": ("pyrb.modules.iam.domain.errors", "SelfLockoutError"),
    "SessionExpiredError": ("pyrb.modules.iam.application.auth_service", "SessionExpiredError"),
    "UserNotFoundError": ("pyrb.modules.iam.domain.errors", "UserNotFoundError"),
    "active_membership": ("pyrb.modules.iam.application.authorization", "active_membership"),
    "assert_login_identity_available": (
        "pyrb.modules.iam.application.provisioning",
        "assert_login_identity_available",
    ),
    "assert_no_escalation": ("pyrb.modules.iam.domain.authorization", "assert_no_escalation"),
    "assert_platform_capability": (
        "pyrb.modules.iam.domain.authorization",
        "assert_platform_capability",
    ),
    "authorize": ("pyrb.modules.iam.application.authorization", "authorize"),
    "authorize_branch": ("pyrb.modules.iam.application.authorization", "authorize_branch"),
    "authorize_platform": ("pyrb.modules.iam.application.authorization", "authorize_platform"),
    "build_auth_service": ("pyrb.modules.iam.application.principal", "build_auth_service"),
    "hash_password": ("pyrb.modules.iam.application.auth_service", "hash_password"),
    "permissions": ("pyrb.modules.iam.application", "permissions"),
    "provision_initial_admin": (
        "pyrb.modules.iam.application.provisioning",
        "provision_initial_admin",
    ),
    "resolve_branch_permissions": (
        "pyrb.modules.iam.application.authorization",
        "resolve_branch_permissions",
    ),
    "resolve_permissions": ("pyrb.modules.iam.application.authorization", "resolve_permissions"),
    "resolve_platform_permissions": (
        "pyrb.modules.iam.application.authorization",
        "resolve_platform_permissions",
    ),
    "require_active_organization": (
        "pyrb.modules.iam.application.authorization",
        "require_active_organization",
    ),
    "validate_login_identity": (
        "pyrb.modules.iam.application.password_policy",
        "validate_login_identity",
    ),
    "validate_password": (
        "pyrb.modules.iam.application.password_policy",
        "validate_password",
    ),
}

__all__ = [
    "ORG_ADMIN_ROLE",
    "AccountLockedError",
    "AuthenticationError",
    "AuthorizationContext",
    "AuthorizationDeniedError",
    "BranchContext",
    "CsrfError",
    "EscalationDeniedError",
    "GrantConflictError",
    "MembershipRequiredError",
    "PermissionNotFoundError",
    "PlatformAuthorityRequiredError",
    "PlatformContext",
    "PlatformGrantProtectedError",
    "PlatformRevokeReasonRequiredError",
    "Principal",
    "RateLimitExceededError",
    "RoleNotFoundError",
    "RoleProtectedError",
    "SelfLockoutError",
    "SessionExpiredError",
    "UserNotFoundError",
    "active_membership",
    "assert_login_identity_available",
    "assert_no_escalation",
    "assert_platform_capability",
    "authorize",
    "authorize_branch",
    "authorize_platform",
    "build_auth_service",
    "hash_password",
    "permissions",
    "provision_initial_admin",
    "require_active_organization",
    "resolve_branch_permissions",
    "resolve_permissions",
    "resolve_platform_permissions",
    "validate_login_identity",
    "validate_password",
]


def __getattr__(name: str) -> Any:
    try:
        dotted, attr = _LAZY[name]
    except KeyError:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}") from None
    value = getattr(import_module(dotted), attr)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted(__all__)
