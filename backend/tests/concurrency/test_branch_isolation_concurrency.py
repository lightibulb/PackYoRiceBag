"""D12 B5: concurrent cross-branch isolation and revocation visibility.

Real PostgreSQL, one connection per thread/session. Markers concurrency, db.
Branch configuration locks and grants are never cached: parallel requests for
different branches of the same user stay on their own row, and a committed
assignment/grant revocation is observed by the next handler call (including on
an already-open session).
"""

from __future__ import annotations

from datetime import UTC, datetime
from threading import Event, Thread, current_thread

import pytest
from sqlalchemy import select

from pyrb.modules.config.application import permissions as perms
from pyrb.modules.config.application.commands import settings as config_commands
from pyrb.modules.config.application.queries import resolve_effective
from pyrb.modules.config.application.registry import SCOPE_BRANCH
from pyrb.modules.config.infrastructure.repositories import ConfigValueRepository
from pyrb.modules.iam.domain.authorization import AuthorizationContext
from pyrb.modules.iam.domain.errors import AuthorizationDeniedError
from pyrb.modules.iam.infrastructure.authorization_repositories import PermissionRepository
from pyrb.modules.iam.infrastructure.models import (
    Grant,
    Membership,
    Role,
    RolePermission,
    User,
    UserBranchAssignment,
)
from pyrb.modules.iam.infrastructure.repositories import UserBranchAssignmentRepository
from pyrb.modules.org.infrastructure.models import Branch, Organization
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = [pytest.mark.concurrency, pytest.mark.db]

BRANCH_READ = perms.BRANCH_CONFIG_READ
BRANCH_UPDATE = perms.BRANCH_CONFIG_UPDATE
KEY = "org.default_timezone"


def _ctx(user_id, org_id) -> AuthorizationContext:
    return AuthorizationContext(user_id=user_id, org_id=org_id, permissions=frozenset())


def _seed(db_engine, *, branch_count: int = 2):
    """Create org, user, membership, assigned branches, and branch-scoped grants."""
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org = Organization(id=uuid7(), code=f"iso-{uuid7()}", name="Isolation", status="active")
        user = User(
            id=uuid7(),
            login_identity=f"iso-{uuid7()}@example.com",
            password_hash="x",
            display_name="Isolation User",
            is_active=True,
        )
        session.add_all([org, user])
        session.flush()
        branches = [
            Branch(
                id=uuid7(),
                organization_id=org.id,
                code=f"b-{uuid7()}",
                name=f"Branch {idx}",
                status="active",
            )
            for idx in range(branch_count)
        ]
        session.add_all(branches)
        session.flush()
        membership = Membership(id=uuid7(), user_id=user.id, org_id=org.id, is_active=True)
        session.add(membership)
        session.flush()
        permission_rows = PermissionRepository(session).by_codes(
            frozenset({BRANCH_READ, BRANCH_UPDATE})
        )
        assert len(permission_rows) == 2
        for branch in branches:
            role = Role(
                id=uuid7(),
                org_id=org.id,
                name=f"r-{uuid7()}",
                description="branch isolation role",
                is_system=False,
                is_active=True,
            )
            session.add(role)
            session.flush()
            session.add_all(
                RolePermission(id=uuid7(), role_id=role.id, permission_id=perm.id)
                for perm in permission_rows
            )
            session.add(
                Grant(
                    id=uuid7(),
                    org_id=org.id,
                    membership_id=membership.id,
                    role_id=role.id,
                    branch_id=branch.id,
                )
            )
            session.add(
                UserBranchAssignment(
                    id=uuid7(),
                    user_id=user.id,
                    branch_id=branch.id,
                    org_id=org.id,
                    is_active=True,
                )
            )
        session.commit()
        return factory, org.id, user.id, [b.id for b in branches]
    finally:
        session.close()


def _read_row(factory, org_id, branch_id):
    session = factory()
    try:
        row = ConfigValueRepository(session).get(KEY, SCOPE_BRANCH, org_id, branch_id)
        assert row is not None
        return row.value, row.version
    finally:
        session.close()


def _revoke_grant(session, org_id, user_id, branch_id) -> None:
    grant = session.execute(
        select(Grant)
        .join(Membership, Membership.id == Grant.membership_id)
        .where(
            Membership.user_id == user_id,
            Membership.org_id == org_id,
            Grant.org_id == org_id,
            Grant.branch_id == branch_id,
            Grant.revoked_at.is_(None),
        )
    ).scalar_one()
    grant.revoked_at = datetime.now(UTC)
    session.commit()


def test_same_user_parallel_branch_writes_stay_isolated(db_engine, monkeypatch) -> None:
    factory, org_id, user_id, branch_ids = _seed(db_engine, branch_count=2)
    branch_a, branch_b = branch_ids

    setup = factory()
    try:
        config_commands.handle_set_value(
            setup,
            _ctx(user_id, org_id),
            key=KEY,
            value="Asia/Dubai",
            scope=SCOPE_BRANCH,
            org_id=org_id,
            branch_id=branch_a,
            expected_version=None,
        )
        config_commands.handle_set_value(
            setup,
            _ctx(user_id, org_id),
            key=KEY,
            value="Asia/Karachi",
            scope=SCOPE_BRANCH,
            org_id=org_id,
            branch_id=branch_b,
            expected_version=None,
        )
    finally:
        setup.close()

    reached, release = Event(), Event()
    original = ConfigValueRepository.get_for_update

    def paused(self, key, scope, row_org_id, row_branch_id):
        row = original(self, key, scope, row_org_id, row_branch_id)
        if current_thread().name == "branch-a-worker":
            reached.set()
            if not release.wait(timeout=30):
                raise RuntimeError("release timed out")
        return row

    monkeypatch.setattr(ConfigValueRepository, "get_for_update", paused)

    errors: list[tuple[str, BaseException]] = []
    outcomes: dict[str, tuple[str, str, int]] = {}

    def worker(name: str, branch_id, value: str) -> None:
        session = factory()
        try:
            row = config_commands.handle_set_value(
                session,
                _ctx(user_id, org_id),
                key=KEY,
                value=value,
                scope=SCOPE_BRANCH,
                org_id=org_id,
                branch_id=branch_id,
                expected_version=1,
            )
            outcomes[name] = (str(row.branch_id), row.value, row.version)
        except BaseException as exc:  # pragma: no cover - surfaced in assertion below
            errors.append((name, exc))
        finally:
            session.close()

    thread_a = Thread(
        target=worker,
        args=("branch-a-worker", branch_a, "Asia/Karachi"),
        name="branch-a-worker",
    )
    thread_b = Thread(
        target=worker,
        args=("branch-b-worker", branch_b, "Asia/Dubai"),
        name="branch-b-worker",
    )
    thread_b_started = False
    thread_a.start()
    try:
        assert reached.wait(timeout=30), "branch A never reached the row lock"
        thread_b.start()
        thread_b_started = True
        thread_b.join(timeout=30)
        assert not thread_b.is_alive(), "branch B write was blocked by branch A's row lock"
        assert thread_a.is_alive(), "branch A paused while holding its branch row lock"
    finally:
        release.set()
        thread_a.join(timeout=30)
        if thread_b_started:
            thread_b.join(timeout=30)

    assert not errors, errors
    assert outcomes["branch-a-worker"] == (str(branch_a), "Asia/Karachi", 2)
    assert outcomes["branch-b-worker"] == (str(branch_b), "Asia/Dubai", 2)

    assert _read_row(factory, org_id, branch_a) == ("Asia/Karachi", 2)
    assert _read_row(factory, org_id, branch_b) == ("Asia/Dubai", 2)


def test_revoked_branch_assignment_denies_next_request_on_open_and_fresh_sessions(
    db_engine,
) -> None:
    factory, org_id, user_id, (branch_id,) = _seed(db_engine, branch_count=1)
    open_session = factory()
    revoker = factory()
    fresh = factory()
    try:
        ctx = _ctx(user_id, org_id)
        created = config_commands.handle_set_value(
            open_session,
            ctx,
            key=KEY,
            value="Asia/Dubai",
            scope=SCOPE_BRANCH,
            org_id=org_id,
            branch_id=branch_id,
            expected_version=None,
        )
        assert created.version == 1

        # Another connection revokes the assignment and commits.
        UserBranchAssignmentRepository(revoker).revoke(
            user_id, org_id, branch_id, datetime.now(UTC)
        )
        revoker.commit()

        # The already-open session observes the revocation immediately: no cache.
        with pytest.raises(AuthorizationDeniedError):
            resolve_effective(open_session, ctx, key=KEY, branch_id=branch_id)
        with pytest.raises(AuthorizationDeniedError):
            config_commands.handle_set_value(
                open_session,
                ctx,
                key=KEY,
                value="Asia/Karachi",
                scope=SCOPE_BRANCH,
                org_id=org_id,
                branch_id=branch_id,
                expected_version=1,
            )

        # A fresh request connection is denied as well.
        with pytest.raises(AuthorizationDeniedError):
            resolve_effective(fresh, ctx, key=KEY, branch_id=branch_id)
        with pytest.raises(AuthorizationDeniedError):
            config_commands.handle_set_value(
                fresh,
                ctx,
                key=KEY,
                value="Asia/Karachi",
                scope=SCOPE_BRANCH,
                org_id=org_id,
                branch_id=branch_id,
                expected_version=1,
            )

        # Denied writes did not mutate the authorized earlier value.
        assert _read_row(factory, org_id, branch_id) == ("Asia/Dubai", 1)
    finally:
        open_session.close()
        revoker.close()
        fresh.close()


def test_revoked_branch_grant_denies_next_request_across_connections(db_engine) -> None:
    factory, org_id, user_id, (branch_id,) = _seed(db_engine, branch_count=1)
    open_session = factory()
    revoker = factory()
    fresh = factory()
    try:
        ctx = _ctx(user_id, org_id)
        created = config_commands.handle_set_value(
            open_session,
            ctx,
            key=KEY,
            value="Asia/Dubai",
            scope=SCOPE_BRANCH,
            org_id=org_id,
            branch_id=branch_id,
            expected_version=None,
        )
        assert created.version == 1

        _revoke_grant(revoker, org_id, user_id, branch_id)

        with pytest.raises(AuthorizationDeniedError):
            resolve_effective(open_session, ctx, key=KEY, branch_id=branch_id)
        with pytest.raises(AuthorizationDeniedError):
            config_commands.handle_set_value(
                open_session,
                ctx,
                key=KEY,
                value="Asia/Karachi",
                scope=SCOPE_BRANCH,
                org_id=org_id,
                branch_id=branch_id,
                expected_version=1,
            )
        with pytest.raises(AuthorizationDeniedError):
            resolve_effective(fresh, ctx, key=KEY, branch_id=branch_id)

        assert _read_row(factory, org_id, branch_id) == ("Asia/Dubai", 1)
    finally:
        open_session.close()
        revoker.close()
        fresh.close()
