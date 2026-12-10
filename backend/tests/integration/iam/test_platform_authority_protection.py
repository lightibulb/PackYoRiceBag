# Batch A2 / decision D1(b). Real PostgreSQL. Marker db.
#
# Invariant: an organization administrator can never revoke, cascade away, or
# otherwise disable platform authority. Platform authority is global and survives
# organization membership lifecycle changes.
from __future__ import annotations

import pytest
from sqlalchemy import Engine

from pyrb.modules.iam.application import permissions as catalogue
from pyrb.modules.iam.application.authorization import (
    resolve_permissions,
    resolve_platform_permissions,
)
from pyrb.modules.iam.application.commands import grants, platform_grants, roles
from pyrb.modules.iam.domain.authorization import PlatformContext
from pyrb.modules.iam.domain.errors import (
    PlatformGrantProtectedError,
    PlatformRevokeReasonRequiredError,
    RoleProtectedError,
)
from pyrb.modules.iam.infrastructure.authorization_repositories import (
    PermissionRepository,
)
from pyrb.modules.iam.infrastructure.models import (
    Grant,
    Membership,
    Role,
    RolePermission,
    User,
)
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

ORG_CODES = frozenset(
    {
        catalogue.USER_ROLES_GRANT,
        catalogue.USER_ROLES_REVOKE,
        catalogue.MEMBERSHIPS_GRANT,
        catalogue.MEMBERSHIPS_REVOKE,
        catalogue.ROLES_READ,
        catalogue.ROLES_UPDATE,
        catalogue.USERS_READ,
    }
)


def _user(session) -> User:
    from pyrb.modules.iam.application.auth_service import hash_password

    user = User(
        id=uuid7(),
        login_identity=f"u-{uuid7()}@example.com",
        password_hash=hash_password("pw"),
        display_name="U",
        is_active=True,
    )
    session.add(user)
    session.commit()
    return user


def _org(session) -> Organization:
    org = Organization(id=uuid7(), code=f"o-{uuid7()}", name="O", status="active")
    session.add(org)
    session.commit()
    return org


def _membership(session, user, org_id) -> Membership:
    m = Membership(id=uuid7(), user_id=user.id, org_id=org_id, is_active=True)
    session.add(m)
    session.commit()
    return m


def _role(session, *, org_id, codes, platform: bool) -> Role:
    role = Role(
        id=uuid7(),
        org_id=org_id,
        name=f"r-{uuid7()}",
        description="",
        is_system=platform,
        is_platform=platform,
        is_active=True,
    )
    session.add(role)
    session.flush()
    for perm in PermissionRepository(session).by_codes(frozenset(codes)):
        session.add(RolePermission(id=uuid7(), role_id=role.id, permission_id=perm.id))
    session.commit()
    return role


def _grant(session, membership, role, org_id) -> Grant:
    g = Grant(
        id=uuid7(),
        org_id=org_id,
        membership_id=membership.id,
        role_id=role.id,
        granted_by_id=None,
        revoked_at=None,
    )
    session.add(g)
    session.commit()
    return g


def _ctx(session, actor, org_id, codes=ORG_CODES):
    from pyrb.modules.iam.application.authorization import AuthorizationContext

    return AuthorizationContext(user_id=actor.id, org_id=org_id, permissions=frozenset(codes))


@pytest.mark.db
def test_org_admin_cannot_revoke_a_platform_role_grant(db_engine: Engine) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org = _org(session)
        actor, target = _user(session), _user(session)
        m = _membership(session, target, org.id)
        prole = _role(
            session,
            org_id=None,
            codes=[catalogue.PLATFORM_USERS_DEACTIVATE],
            platform=True,
        )
        g = _grant(session, m, prole, org.id)

        with pytest.raises(PlatformGrantProtectedError):
            grants.handle_revoke_role(
                session, _ctx(session, actor, org.id), user_id=target.id, role_id=prole.id
            )
        session.rollback()

        session.refresh(g)
        assert g.revoked_at is None
        assert catalogue.PLATFORM_USERS_DEACTIVATE in resolve_platform_permissions(
            session, target.id
        )
    finally:
        session.close()


@pytest.mark.db
def test_membership_revocation_preserves_platform_authority(db_engine: Engine) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org = _org(session)
        actor, target = _user(session), _user(session)
        m = _membership(session, target, org.id)
        prole = _role(
            session, org_id=None, codes=[catalogue.PLATFORM_USERS_DEACTIVATE], platform=True
        )
        orole = _role(session, org_id=org.id, codes=[catalogue.USERS_READ], platform=False)
        pg = _grant(session, m, prole, org.id)
        og = _grant(session, m, orole, org.id)

        grants.handle_revoke_membership(session, _ctx(session, actor, org.id), user_id=target.id)

        session.refresh(m)
        session.refresh(pg)
        session.refresh(og)
        assert m.is_active is False
        assert og.revoked_at is not None, "organization grant must be cascaded"
        assert pg.revoked_at is None, "platform grant must survive"
        assert resolve_permissions(session, target.id, org.id) == frozenset()
        assert catalogue.PLATFORM_USERS_DEACTIVATE in resolve_platform_permissions(
            session, target.id
        )
    finally:
        session.close()


@pytest.mark.db
def test_platform_actor_can_revoke_platform_authority(db_engine: Engine) -> None:
    # P1R-2 P2 / ADR-027 contract correction: the actor is a REAL platform
    # administrator, so revoking the target still leaves one active admin.
    # Assertions are unchanged in strength (n == 1, grant revoked, perms empty).
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org = _org(session)
        actor, target = _user(session), _user(session)
        m_actor = _membership(session, actor, org.id)
        m = _membership(session, target, org.id)
        prole = _role(
            session,
            org_id=None,
            codes=[catalogue.PLATFORM_USERS_DEACTIVATE, catalogue.PLATFORM_ROLES_REVOKE],
            platform=True,
        )
        _grant(session, m_actor, prole, org.id)
        g = _grant(session, m, prole, org.id)
        pctx = PlatformContext(
            user_id=actor.id, permissions=frozenset({catalogue.PLATFORM_ROLES_REVOKE})
        )
        with pytest.raises(PlatformRevokeReasonRequiredError):
            platform_grants.handle_revoke_platform_role(
                session, pctx, user_id=target.id, role_id=prole.id, reason="   "
            )
        n = platform_grants.handle_revoke_platform_role(
            session, pctx, user_id=target.id, role_id=prole.id, reason="offboarding"
        )
        assert n == 1
        session.refresh(g)
        assert g.revoked_at is not None
        assert resolve_platform_permissions(session, target.id) == frozenset()
    finally:
        session.close()


@pytest.mark.db
def test_org_context_cannot_use_the_platform_revoke_command(db_engine: Engine) -> None:
    from pyrb.modules.iam.domain.errors import PlatformAuthorityRequiredError

    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org = _org(session)
        actor, target = _user(session), _user(session)
        m = _membership(session, target, org.id)
        prole = _role(
            session, org_id=None, codes=[catalogue.PLATFORM_USERS_DEACTIVATE], platform=True
        )
        _grant(session, m, prole, org.id)

        weak = PlatformContext(user_id=actor.id, permissions=frozenset())
        with pytest.raises(PlatformAuthorityRequiredError):
            platform_grants.handle_revoke_platform_role(
                session, weak, user_id=target.id, role_id=prole.id, reason="attempt"
            )
    finally:
        session.close()


@pytest.mark.db
def test_org_admin_still_revokes_ordinary_org_roles(db_engine: Engine) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org = _org(session)
        actor, target = _user(session), _user(session)
        m = _membership(session, target, org.id)
        orole = _role(session, org_id=org.id, codes=[catalogue.USERS_READ], platform=False)
        g = _grant(session, m, orole, org.id)

        grants.handle_revoke_role(
            session, _ctx(session, actor, org.id), user_id=target.id, role_id=orole.id
        )
        session.refresh(g)
        assert g.revoked_at is not None
        assert resolve_permissions(session, target.id, org.id) == frozenset()
    finally:
        session.close()


@pytest.mark.db
def test_global_role_discovery_does_not_grant_management_authority(db_engine: Engine) -> None:
    from pyrb.modules.iam.infrastructure.authorization_repositories import RoleRepository

    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org = _org(session)
        actor = _user(session)
        prole = _role(
            session, org_id=None, codes=[catalogue.PLATFORM_USERS_DEACTIVATE], platform=True
        )
        visible = {r.id for r in RoleRepository(session).visible_in_org(org.id)}
        assert prole.id in visible, "global roles are discoverable"

        with pytest.raises(RoleProtectedError):
            roles.handle_update_role(
                session,
                _ctx(session, actor, org.id),
                role_id=prole.id,
                name="hijacked",
                description="",
            )
    finally:
        session.close()
