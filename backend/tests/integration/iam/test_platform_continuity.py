# P1R-2 P2 / ADR-027: platform-administrator continuity. Real PostgreSQL.
from __future__ import annotations

import pytest
from sqlalchemy import select

from pyrb.modules.iam.application import permissions as catalogue
from pyrb.modules.iam.application.authorization import resolve_platform_permissions
from pyrb.modules.iam.application.commands import platform_grants, platform_users
from pyrb.modules.iam.domain.authorization import PlatformContext
from pyrb.modules.iam.domain.errors import (
    PlatformContinuityError,
    PlatformSelfRevocationError,
)
from pyrb.modules.iam.infrastructure.authorization_repositories import PermissionRepository
from pyrb.modules.iam.infrastructure.models import Grant, Membership, Role, RolePermission, User
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.audit.catalogue import IAM_PLATFORM_ROLE_REVOKE_DENIED
from pyrb.platform.audit.models import AuditEvent
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = pytest.mark.db

REVOKE = frozenset({catalogue.PLATFORM_ROLES_REVOKE})
DEACT = frozenset({catalogue.PLATFORM_USERS_DEACTIVATE})


def _admin(session, org_id, *, active=True):
    from pyrb.modules.iam.application.auth_service import hash_password

    user = User(
        id=uuid7(),
        login_identity=f"pc-{uuid7()}@example.com",
        password_hash=hash_password("pc-password"),
        display_name="PC",
        is_active=active,
    )
    session.add(user)
    session.flush()
    m = Membership(id=uuid7(), user_id=user.id, org_id=org_id, is_active=True)
    session.add(m)
    session.flush()
    role = session.execute(select(Role).where(Role.name == "platform_admin")).scalar_one_or_none()
    if role is None:
        role = Role(
            id=uuid7(),
            org_id=None,
            name="platform_admin",
            description="",
            is_system=True,
            is_platform=True,
            is_active=True,
        )
        session.add(role)
        session.flush()
        codes = frozenset(c for c, _ in catalogue.PLATFORM_CATALOGUE) | frozenset(
            c for c, _ in catalogue.PLATFORM_GRANT_CATALOGUE
        )
        for p in PermissionRepository(session).by_codes(codes):
            session.add(RolePermission(id=uuid7(), role_id=role.id, permission_id=p.id))
    g = Grant(id=uuid7(), org_id=org_id, membership_id=m.id, role_id=role.id, granted_by_id=None)
    session.add(g)
    session.commit()
    return user, role, g


def _org(session):
    org = Organization(id=uuid7(), code=f"pc-{uuid7()}", name="PC", status="active")
    session.add(org)
    session.commit()
    return org


def _pctx(user, codes=REVOKE):
    return PlatformContext(user_id=user.id, permissions=frozenset(codes))


def test_sole_admin_self_revocation_denied(db_engine) -> None:
    factory = create_session_factory(db_engine)
    s = factory()
    try:
        org = _org(s)
        a, role, g = _admin(s, org.id)
        with pytest.raises(PlatformSelfRevocationError):
            platform_grants.handle_revoke_platform_role(
                s, _pctx(a), user_id=a.id, role_id=role.id, reason="self"
            )
        s.refresh(g)
        assert g.revoked_at is None
        assert resolve_platform_permissions(s, a.id)
        denied = (
            s.execute(
                select(AuditEvent).where(AuditEvent.action == IAM_PLATFORM_ROLE_REVOKE_DENIED)
            )
            .scalars()
            .all()
        )
        assert len(denied) == 1 and denied[0].outcome == "denied"
    finally:
        s.close()


def test_two_admins_mutual_revocation_continuity_holds(db_engine) -> None:
    factory = create_session_factory(db_engine)
    s = factory()
    try:
        org = _org(s)
        a, role, ga = _admin(s, org.id)
        b, _, _gb = _admin(s, org.id)
        assert (
            platform_grants.handle_revoke_platform_role(
                s, _pctx(a), user_id=b.id, role_id=role.id, reason="offboard"
            )
            == 1
        )
        # B (authority already gone) cannot remove the last admin A.
        with pytest.raises(PlatformContinuityError):
            platform_grants.handle_revoke_platform_role(
                s, _pctx(b), user_id=a.id, role_id=role.id, reason="retaliate"
            )
        s.refresh(ga)
        assert ga.revoked_at is None
        assert resolve_platform_permissions(s, a.id)
    finally:
        s.close()


def test_three_admins_revocation_allowed_while_two_remain(db_engine) -> None:
    factory = create_session_factory(db_engine)
    s = factory()
    try:
        org = _org(s)
        a, role, _ = _admin(s, org.id)
        b, _, gb = _admin(s, org.id)
        _admin(s, org.id)
        assert (
            platform_grants.handle_revoke_platform_role(
                s, _pctx(a), user_id=b.id, role_id=role.id, reason="rotate"
            )
            == 1
        )
        s.refresh(gb)
        assert gb.revoked_at is not None
    finally:
        s.close()


def test_inactive_admin_revocation_allowed_and_disabled_users_do_not_count(db_engine) -> None:
    factory = create_session_factory(db_engine)
    s = factory()
    try:
        org = _org(s)
        a, role, _ = _admin(s, org.id)
        inactive, _, _gi = _admin(s, org.id, active=False)
        # Inactive target is not effective: continuity never blocks this.
        assert (
            platform_grants.handle_revoke_platform_role(
                s, _pctx(a), user_id=inactive.id, role_id=role.id, reason="cleanup"
            )
            == 1
        )
        # Deactivating the LAST active admin is denied.
        with pytest.raises(PlatformContinuityError):
            platform_users.handle_platform_set_user_active(
                s, _pctx(a, DEACT), user_id=a.id, active=False
            )
    finally:
        s.close()


def test_failed_revocation_rolls_back(db_engine, monkeypatch) -> None:
    factory = create_session_factory(db_engine)
    s = factory()
    try:
        org = _org(s)
        a, role, _ = _admin(s, org.id)
        b, _, gb = _admin(s, org.id)

        def boom(self, spec):
            raise RuntimeError("injected audit failure")

        from pyrb.platform.audit.service import AuditRecorder

        monkeypatch.setattr(AuditRecorder, "record", boom)
        with pytest.raises(RuntimeError):
            platform_grants.handle_revoke_platform_role(
                s, _pctx(a), user_id=b.id, role_id=role.id, reason="x"
            )
        s.rollback()
        s.refresh(gb)
        assert gb.revoked_at is None
    finally:
        s.close()
