"""Platform-administrator continuity invariant (P1R-2 P2, ADR-027).

Every operation that can REDUCE effective platform authority acquires
``lock_platform_authority`` FIRST, before any row lock:

- platform role-grant revocation (commands/platform_grants.py),
- global account deactivation (commands/platform_users.py),
- post-installation platform-admin extension (bootstrap.py).

Lock order: advisory iam.platform_authority -> iam.user -> iam.grant /
iam.session. Session validation never takes this advisory lock, so the B2
canonical iam.user-before-iam.session order is unchanged; no cycle exists.

Authorization remains request-time (the established PlatformContext pattern,
no caching, revocation effective on the NEXT request). The continuity check
under the advisory lock is what makes concurrent revocations safe: an actor
whose authority vanished mid-flight still cannot remove the last admin.

"Effective platform administrator" mirrors resolve_platform_permissions:
an ACTIVE global user with an unrevoked grant of an ACTIVE platform role
carrying at least one ACTIVE iam:platform.* permission. Membership
is_active is deliberately NOT consulted (ADR-024).

The guard applies ONLY when the target is currently an effective admin.
Removing a non-admin can never reduce the admin count, so it is never
blocked (including on databases with zero platform administrators).
"""

from __future__ import annotations

import uuid

from sqlalchemy import select, text
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam.application.permissions import PLATFORM_PREFIX
from pyrb.modules.iam.infrastructure.models import (
    Grant,
    Membership,
    Permission,
    Role,
    RolePermission,
    User,
)

PLATFORM_AUTHORITY_LOCK_KEY = "iam.platform_authority"


def lock_platform_authority(session: SASession) -> None:
    """Transaction-scoped advisory lock; released at commit/rollback."""
    session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:lock_key)::bigint)"),
        {"lock_key": PLATFORM_AUTHORITY_LOCK_KEY},
    )


def effective_platform_admin_ids(session: SASession) -> list[uuid.UUID]:
    """Distinct active users with effective platform authority, sorted.

    Non-locking joined read (ADR-009). Callers hold the platform advisory
    lock and flush their own pending mutations before calling, so the
    result reflects the post-mutation state of THIS transaction.
    """
    has_capability = (
        select(RolePermission.id)
        .join(Permission, Permission.id == RolePermission.permission_id)
        .where(
            RolePermission.role_id == Role.id,
            Permission.is_active.is_(True),
            Permission.code.startswith(PLATFORM_PREFIX),
        )
        .exists()
    )
    stmt = (
        select(Membership.user_id)
        .join(Grant, Grant.membership_id == Membership.id)
        .join(Role, Role.id == Grant.role_id)
        .join(User, User.id == Membership.user_id)
        .where(
            Grant.revoked_at.is_(None),
            Role.is_platform.is_(True),
            Role.is_active.is_(True),
            User.is_active.is_(True),
            has_capability,
        )
        .distinct()
        .order_by(Membership.user_id)
    )
    return list(session.execute(stmt).scalars().all())
