"""Initial-administrator provisioning service (Batch I, ADR-026).

iam owns iam.user, iam.membership and iam.grant. A foreign module that provisions
an organization must call this service rather than inserting iam rows itself
(ADR-005 / P0.1 rule 1: write only your own schema).

This service NEVER commits. The calling command handler owns the transaction
(P0.1 rule 22), so the organization and its administrator commit or roll back
together.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.application.password_policy import (
    validate_login_identity,
    validate_password,
)
from pyrb.modules.iam.domain.errors import GrantConflictError
from pyrb.modules.iam.infrastructure.models import Grant, Membership, Role, User
from pyrb.modules.iam.infrastructure.repositories import UserRepository
from pyrb.platform.ids import uuid7

ORG_ADMIN_ROLE = "org_admin"


def assert_login_identity_available(session: SASession, login_identity: str) -> None:
    validate_login_identity(login_identity)
    if UserRepository(session).get_by_login_identity(login_identity) is not None:
        raise GrantConflictError("Administrator login identity already exists.")


def provision_initial_admin(
    session: SASession,
    *,
    org_id: uuid.UUID,
    login_identity: str,
    password: str,
    display_name: str,
    granted_by_id: uuid.UUID | None,
) -> uuid.UUID:
    """Create user + membership + org_admin grant. Returns the new user id."""
    validate_login_identity(login_identity)
    validate_password(password)
    assert_login_identity_available(session, login_identity)

    role = session.execute(
        select(Role).where(Role.name == ORG_ADMIN_ROLE, Role.org_id.is_(None))
    ).scalar_one_or_none()
    if role is None:
        raise GrantConflictError(
            "org_admin system role missing; run the bootstrap CLI before provisioning."
        )

    user = User(
        id=uuid7(),
        login_identity=login_identity,
        password_hash=hash_password(password),
        display_name=display_name,
        is_active=True,
    )
    session.add(user)
    session.flush()

    session.add(Membership(id=uuid7(), user_id=user.id, org_id=org_id, is_active=True))
    session.flush()

    membership = session.execute(
        select(Membership).where(Membership.user_id == user.id, Membership.org_id == org_id)
    ).scalar_one()

    session.add(
        Grant(
            id=uuid7(),
            org_id=org_id,
            membership_id=membership.id,
            role_id=role.id,
            granted_by_id=granted_by_id,
        )
    )
    return user.id
