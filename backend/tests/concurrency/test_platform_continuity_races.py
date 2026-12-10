# ADR-027: concurrent revocations must never both pass the continuity check.
# Local helpers only (test_suite_layout forbids cross-test imports).
from __future__ import annotations

from threading import Barrier, Thread

import pytest
from sqlalchemy import select

from pyrb.modules.iam.application import permissions as catalogue
from pyrb.modules.iam.application.authorization import resolve_platform_permissions
from pyrb.modules.iam.application.commands import platform_grants
from pyrb.modules.iam.domain.authorization import PlatformContext
from pyrb.modules.iam.infrastructure.authorization_repositories import PermissionRepository
from pyrb.modules.iam.infrastructure.models import Grant, Membership, Role, RolePermission, User
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = [pytest.mark.concurrency, pytest.mark.db]


def _seed_two_admins(db_engine):
    from pyrb.modules.iam.application.auth_service import hash_password

    factory = create_session_factory(db_engine)
    s = factory()
    try:
        org = Organization(id=uuid7(), code=f"pcr-{uuid7()}", name="PCR", status="active")
        s.add(org)
        s.flush()
        role = Role(
            id=uuid7(),
            org_id=None,
            name=f"pa-{uuid7()}",
            description="",
            is_system=True,
            is_platform=True,
            is_active=True,
        )
        s.add(role)
        s.flush()
        codes = frozenset(c for c, _ in catalogue.PLATFORM_GRANT_CATALOGUE)
        for p in PermissionRepository(s).by_codes(codes):
            s.add(RolePermission(id=uuid7(), role_id=role.id, permission_id=p.id))
        ids = []
        for _ in range(2):
            u = User(
                id=uuid7(),
                login_identity=f"pcr-{uuid7()}@example.com",
                password_hash=hash_password("pcr-password"),
                display_name="R",
                is_active=True,
            )
            s.add(u)
            s.flush()
            m = Membership(id=uuid7(), user_id=u.id, org_id=org.id, is_active=True)
            s.add(m)
            s.flush()
            s.add(
                Grant(
                    id=uuid7(),
                    org_id=org.id,
                    membership_id=m.id,
                    role_id=role.id,
                    granted_by_id=None,
                )
            )
            ids.append(u.id)
        s.commit()
        return factory, ids[0], ids[1], role.id
    finally:
        s.close()


def test_concurrent_mutual_revocation_never_empties_platform(db_engine) -> None:
    factory, a_id, b_id, role_id = _seed_two_admins(db_engine)
    barrier = Barrier(2)
    outcomes: list[str] = []
    errors: list[BaseException] = []

    def worker(actor_id, target_id):
        s = factory()
        try:
            barrier.wait(timeout=20)
            ctx = PlatformContext(
                user_id=actor_id, permissions=frozenset({catalogue.PLATFORM_ROLES_REVOKE})
            )
            try:
                platform_grants.handle_revoke_platform_role(
                    s, ctx, user_id=target_id, role_id=role_id, reason="race"
                )
                outcomes.append("revoked")
            except Exception:
                outcomes.append("denied")
        except BaseException as exc:
            errors.append(exc)
        finally:
            s.close()

    threads = [Thread(target=worker, args=(a_id, b_id)), Thread(target=worker, args=(b_id, a_id))]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=45)
    assert not errors, errors
    assert outcomes.count("revoked") <= 1
    verify = factory()
    try:
        active = (
            verify.execute(
                select(Grant).where(Grant.role_id == role_id, Grant.revoked_at.is_(None))
            )
            .scalars()
            .all()
        )
        assert active, "all platform grants were revoked concurrently"
        assert resolve_platform_permissions(verify, a_id) or resolve_platform_permissions(
            verify, b_id
        )
    finally:
        verify.close()
