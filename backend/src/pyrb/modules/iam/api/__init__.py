"""IAM public HTTP wiring facade (ADR-026).

Foreign API layers import this package root to obtain authentication and
authorization dependencies. Keeping it separate from `pyrb.modules.iam` means
application and domain code never imports FastAPI through the contract facade.
"""

from __future__ import annotations

from pyrb.modules.iam.api.dependencies import (
    CSRF_HEADER_NAME,
    SESSION_COOKIE_NAME,
    get_auth_service,
    require_any_permission,
    require_authenticated,
    require_login_rate_limit,
    require_permission,
    require_platform_permission,
)

__all__ = [
    "CSRF_HEADER_NAME",
    "SESSION_COOKIE_NAME",
    "get_auth_service",
    "require_any_permission",
    "require_authenticated",
    "require_login_rate_limit",
    "require_permission",
    "require_platform_permission",
]
