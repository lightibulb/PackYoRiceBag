# ADR-027: concurrent mutual revocation must never empty the platform.
# The continuity invariant is GLOBAL (admins across ALL organizations), so this
# test runs on its OWN fresh database. Leftover platform grants from earlier
# suites in the shared CI database legitimately satisfy the invariant and let
# BOTH revocations succeed - that was the observed CI failure (2 x revoked).
# Owner connection is used for CREATE/DROP DATABASE and Alembic, matching the
# installation/legacy fresh-DB tests; privilege proofs live in their own suite.
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from threading import Barrier, Thread

import pytest
import sqlalchemy as sa
from sqlalchemy import select

from pyrb.config import DatabaseSettings
from pyrb.modules.iam.application import permissions as catalogue
from pyrb.modules.iam.application.authorization import resolve_platform_permissions
from pyrb.modules.iam.application.commands import platform_grants
from pyrb.modules.iam.domain.authorization import PlatformContext
from pyrb.modules.iam.domain.errors import PlatformContinuityError
from pyrb.modules.iam.infrastructure.authorization_repositories import PermissionRepository
from pyrb.modules.iam.infrastructure.models import Grant, Membership, Role, RolePermission, User
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.audit.catalogue import IAM_PLATFORM_ROLE_REVOKE_DENIED
from pyrb.platform.audit.models import AuditEvent
from pyrb.platform.db import create_database_engine, create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = [pytest.mark.concurrency, pytest.mark.db, pytest.mark.timeout(300)]

BACKEND = Path(__file__).resolve().parents[2]


def _alembic(url: str, *args: str) -> None:
    env = dict(os.environ, PYRB_DATABASE__URL=url)
    # Fixed interpreter + module invocation: no shell, no untrusted input.
    subprocess.run(  # noqa: S603
        [sys.executable, "-m", "alembic", *args],
        cwd=BACKEND,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )


def _seed_two_admins(factory):
    from pyrb.modules.iam.application.auth_service import hash_password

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
        return ids[0], ids[1], role.id
    finally:
        s.close()


def test_concurrent_mutual_revocation_never_empties_platform(privileged_pg_url) -> None:
    name = f"pyrb_pcrace_{uuid7().hex[:12]}"
    admin = sa.create_engine(privileged_pg_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(sa.text(f"CREATE DATABASE {name}"))
    admin.dispose()
    url = privileged_pg_url.rsplit("/", 1)[0] + f"/{name}"
    engine = None
    try:
        _alembic(url, "upgrade", "head")
        engine = create_database_engine(DatabaseSettings(url=url))
        factory = create_session_factory(engine)
        a_id, b_id, role_id = _seed_two_admins(factory)
        barrier = Barrier(2)
        outcomes: list[str] = []
        errors: list[BaseException] = []

        def worker(actor_id, target_id):
            s = factory()
            try:
                barrier.wait(timeout=30)
                ctx = PlatformContext(
                    user_id=actor_id,
                    permissions=frozenset({catalogue.PLATFORM_ROLES_REVOKE}),
                )
                try:
                    platform_grants.handle_revoke_platform_role(
                        s, ctx, user_id=target_id, role_id=role_id, reason="race"
                    )
                    outcomes.append("revoked")
                except PlatformContinuityError:
                    outcomes.append("denied")
            except BaseException as exc:
                errors.append(exc)
            finally:
                s.close()

        threads = [
            Thread(target=worker, args=(a_id, b_id)),
            Thread(target=worker, args=(b_id, a_id)),
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=120)
        assert not any(t.is_alive() for t in threads), "worker hung: probable deadlock"
        assert not errors, errors
        # On a clean DB the advisory lock serializes: exactly one winner, and the
        # loser (whose own authority is already gone) cannot remove the last admin.
        assert sorted(outcomes) == ["denied", "revoked"], outcomes

        verify = factory()
        try:
            active = (
                verify.execute(
                    select(Grant).where(Grant.role_id == role_id, Grant.revoked_at.is_(None))
                )
                .scalars()
                .all()
            )
            assert len(active) == 1, "continuity invariant violated"
            survivors = [u for u in (a_id, b_id) if resolve_platform_permissions(verify, u)]
            assert len(survivors) == 1
            denied = (
                verify.execute(
                    select(AuditEvent).where(AuditEvent.action == IAM_PLATFORM_ROLE_REVOKE_DENIED)
                )
                .scalars()
                .all()
            )
            assert len(denied) == 1
            assert denied[0].outcome == "denied"
            assert denied[0].metadata_["reason_code"] == "last_administrator"
        finally:
            verify.close()
    finally:
        if engine is not None:
            engine.dispose()
        admin = sa.create_engine(privileged_pg_url, isolation_level="AUTOCOMMIT")
        with admin.connect() as c:
            c.execute(sa.text(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)"))
        admin.dispose()
