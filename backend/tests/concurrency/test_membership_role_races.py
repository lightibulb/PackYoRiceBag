# Batch B2 / findings B3 and B4. Real PostgreSQL, one connection per thread.
# Markers concurrency, db.
#
# Ordering is established with threading Events. The wrappers below only PAUSE a
# real repository call; they never replace PostgreSQL locking semantics, so the
# row lock genuinely happens after the pause.
from __future__ import annotations

import time
from threading import Event, Thread, local

import pytest
from sqlalchemy import Engine, select

from pyrb.modules.iam.application import permissions as catalogue
from pyrb.modules.iam.application.authorization import (
    AuthorizationContext,
    resolve_permissions,
)
from pyrb.modules.iam.application.commands import grants, roles
from pyrb.modules.iam.domain.errors import EscalationDeniedError, MembershipRequiredError
from pyrb.modules.iam.infrastructure.authorization_repositories import (
    MembershipRepository,
    PermissionRepository,
    RoleRepository,
)
from pyrb.modules.iam.infrastructure.models import Grant, Membership, Role, RolePermission, User
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

FULL = frozenset(
    {
        catalogue.USER_ROLES_GRANT,
        catalogue.USER_ROLES_REVOKE,
        catalogue.MEMBERSHIPS_GRANT,
        catalogue.MEMBERSHIPS_REVOKE,
        catalogue.ROLE_PERMISSIONS_ASSIGN,
        catalogue.ROLE_PERMISSIONS_REVOKE,
        catalogue.USERS_READ,
        catalogue.ROLES_READ,
        catalogue.PERMISSIONS_READ,
    }
)
ASSIGN_ONLY = frozenset(
    {catalogue.ROLE_PERMISSIONS_ASSIGN, catalogue.USERS_READ, catalogue.ROLES_READ}
)


def _user(session) -> User:
    from pyrb.modules.iam.application.auth_service import hash_password

    u = User(
        id=uuid7(),
        login_identity=f"b2-{uuid7()}@example.com",
        password_hash=hash_password("b2-password"),
        display_name="B2",
        is_active=True,
    )
    session.add(u)
    session.commit()
    return u


def _role(session, org_id, codes):
    role = Role(
        id=uuid7(),
        org_id=org_id,
        name=f"r-{uuid7()}",
        description="",
        is_system=False,
        is_active=True,
    )
    session.add(role)
    session.flush()
    for perm in PermissionRepository(session).by_codes(frozenset(codes)):
        session.add(RolePermission(id=uuid7(), role_id=role.id, permission_id=perm.id))
    session.commit()
    return role


def _seed(db_engine: Engine, codes=(catalogue.USERS_READ,)):
    factory = create_session_factory(db_engine)
    s = factory()
    try:
        org = Organization(id=uuid7(), code=f"b2-{uuid7()}", name="B2 Org", status="active")
        s.add(org)
        s.commit()
        actor, target = _user(s), _user(s)
        m = Membership(id=uuid7(), user_id=target.id, org_id=org.id, is_active=True)
        s.add(m)
        s.commit()
        role = _role(s, org.id, codes)
        return factory, org.id, actor.id, target.id, m.id, role.id
    finally:
        s.close()


def _ctx(actor_id, org_id, codes=FULL) -> AuthorizationContext:
    return AuthorizationContext(user_id=actor_id, org_id=org_id, permissions=frozenset(codes))


def _codes(factory, role_id) -> frozenset[str]:
    s = factory()
    try:
        return PermissionRepository(s).codes_for_role(role_id)
    finally:
        s.close()


@pytest.mark.concurrency
@pytest.mark.db
def test_b3_grant_after_revocation_commit_is_rejected(
    db_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Revocation wins the serialization point; the later grant must not land."""
    factory, org_id, actor_id, target_id, _m_id, role_id = _seed(db_engine)
    reached, release = Event(), Event()
    flag = local()
    errors: list[BaseException] = []
    outcome: list[str] = []

    original = MembershipRepository.get_for_update

    def paused(self, user_id, org_id_):
        if getattr(flag, "pause", False):
            reached.set()
            if not release.wait(timeout=20):
                raise RuntimeError("release timed out")
        return original(self, user_id, org_id_)

    monkeypatch.setattr(MembershipRepository, "get_for_update", paused)

    def grant_worker() -> None:
        flag.pause = True
        s = factory()
        try:
            grants.handle_grant_role(s, _ctx(actor_id, org_id), user_id=target_id, role_id=role_id)
            outcome.append("granted")
        except MembershipRequiredError:
            outcome.append("rejected")
        except BaseException as exc:
            errors.append(exc)
        finally:
            s.close()

    t = Thread(target=grant_worker)
    t.start()
    try:
        assert reached.wait(timeout=20), "grant never reached the membership lock"
        s = factory()
        try:
            grants.handle_revoke_membership(s, _ctx(actor_id, org_id), user_id=target_id)
        finally:
            s.close()
    finally:
        release.set()
    t.join(timeout=45)

    assert not errors, errors
    assert outcome == ["rejected"], "a grant landed on a revoked membership"
    verify = factory()
    try:
        active = (
            verify.execute(
                select(Grant.id).where(Grant.role_id == role_id, Grant.revoked_at.is_(None))
            )
            .scalars()
            .all()
        )
        assert active == []
        assert resolve_permissions(verify, target_id, org_id) == frozenset()
    finally:
        verify.close()


@pytest.mark.concurrency
@pytest.mark.db
def test_b3_revocation_cascades_a_grant_committed_before_it(
    db_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Enumeration runs AFTER the lock, so a just-committed grant is revoked too."""
    factory, org_id, actor_id, target_id, m_id, role_id = _seed(db_engine)
    reached, release = Event(), Event()
    flag = local()
    errors: list[BaseException] = []

    original = MembershipRepository.get_for_update

    def paused(self, user_id, org_id_):
        if getattr(flag, "pause", False):
            reached.set()
            if not release.wait(timeout=20):
                raise RuntimeError("release timed out")
        return original(self, user_id, org_id_)

    monkeypatch.setattr(MembershipRepository, "get_for_update", paused)

    def revoke_worker() -> None:
        flag.pause = True
        s = factory()
        try:
            grants.handle_revoke_membership(s, _ctx(actor_id, org_id), user_id=target_id)
        except BaseException as exc:
            errors.append(exc)
        finally:
            s.close()

    t = Thread(target=revoke_worker)
    t.start()
    try:
        assert reached.wait(timeout=20)
        s = factory()
        try:
            grants.handle_grant_role(s, _ctx(actor_id, org_id), user_id=target_id, role_id=role_id)
        finally:
            s.close()
    finally:
        release.set()
    t.join(timeout=45)

    assert not errors, errors
    verify = factory()
    try:
        m = verify.get(Membership, m_id)
        assert m is not None and m.is_active is False
        rows = verify.execute(select(Grant).where(Grant.membership_id == m_id)).scalars().all()
        assert rows, "the concurrent grant should have produced a row"
        assert all(g.revoked_at is not None for g in rows), "stale unrevoked grant survived"
        assert resolve_permissions(verify, target_id, org_id) == frozenset()
    finally:
        verify.close()


@pytest.mark.concurrency
@pytest.mark.db
def test_b4_assign_only_cannot_remove_a_concurrent_addition(
    db_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The diff is recomputed under the role lock, so REVOKE is still required."""
    factory, org_id, actor_id, _t, _m, role_id = _seed(db_engine)
    reached, release = Event(), Event()
    flag = local()
    errors: list[BaseException] = []
    outcome: list[str] = []

    original = RoleRepository.get_for_update

    def paused(self, rid):
        if getattr(flag, "pause", False):
            reached.set()
            if not release.wait(timeout=20):
                raise RuntimeError("release timed out")
        return original(self, rid)

    monkeypatch.setattr(RoleRepository, "get_for_update", paused)

    def assign_only_worker() -> None:
        flag.pause = True
        s = factory()
        try:
            roles.handle_replace_role_permissions(
                s,
                _ctx(actor_id, org_id, ASSIGN_ONLY),
                role_id=role_id,
                permission_codes=frozenset({catalogue.USERS_READ, catalogue.ROLES_READ}),
            )
            outcome.append("replaced")
        except EscalationDeniedError:
            outcome.append("denied")
        except BaseException as exc:
            errors.append(exc)
        finally:
            s.close()

    t = Thread(target=assign_only_worker)
    t.start()
    try:
        assert reached.wait(timeout=20)
        s = factory()
        try:
            roles.handle_replace_role_permissions(
                s,
                _ctx(actor_id, org_id),
                role_id=role_id,
                permission_codes=frozenset({catalogue.USERS_READ, catalogue.PERMISSIONS_READ}),
            )
        finally:
            s.close()
    finally:
        release.set()
    t.join(timeout=45)

    assert not errors, errors
    assert outcome == ["denied"], "assign-only actor removed a permission via a stale diff"
    assert _codes(factory, role_id) == frozenset({catalogue.USERS_READ, catalogue.PERMISSIONS_READ})


@pytest.mark.concurrency
@pytest.mark.db
def test_b4_concurrent_replacements_do_not_interleave(db_engine: Engine) -> None:
    """Serialized replacement: the final set is exactly one requested set."""
    factory, org_id, actor_id, _t, _m, role_id = _seed(db_engine)
    set_a = frozenset({catalogue.USERS_READ, catalogue.ROLES_READ})
    set_b = frozenset({catalogue.PERMISSIONS_READ})
    errors: list[BaseException] = []
    start = Event()

    def worker(codes) -> None:
        s = factory()
        try:
            start.wait(timeout=20)
            roles.handle_replace_role_permissions(
                s, _ctx(actor_id, org_id), role_id=role_id, permission_codes=codes
            )
        except BaseException as exc:
            errors.append(exc)
        finally:
            s.close()

    threads = [Thread(target=worker, args=(set_a,)), Thread(target=worker, args=(set_b,))]
    for t in threads:
        t.start()
    start.set()
    for t in threads:
        t.join(timeout=45)

    assert not any(t.is_alive() for t in threads), "a worker hung: probable deadlock"
    assert not errors, errors
    final = _codes(factory, role_id)
    assert final in (set_a, set_b), f"interleaved permission set: {final}"


@pytest.mark.concurrency
@pytest.mark.db
def test_b4_grant_snapshot_blocks_concurrent_replacement(
    db_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """FOR SHARE held by the grant blocks the replacement's FOR UPDATE."""
    factory, org_id, actor_id, target_id, _m, role_id = _seed(db_engine)
    holding, release = Event(), Event()
    order: list[tuple[str, float]] = []
    errors: list[BaseException] = []

    original = RoleRepository.get_for_share

    def paused(self, rid):
        row = original(self, rid)
        holding.set()
        if not release.wait(timeout=20):
            raise RuntimeError("release timed out")
        return row

    monkeypatch.setattr(RoleRepository, "get_for_share", paused)

    def grant_worker() -> None:
        s = factory()
        try:
            grants.handle_grant_role(s, _ctx(actor_id, org_id), user_id=target_id, role_id=role_id)
            order.append(("grant_commit", time.monotonic()))
        except BaseException as exc:
            errors.append(exc)
        finally:
            s.close()

    def replace_worker() -> None:
        s = factory()
        try:
            holding.wait(timeout=20)
            roles.handle_replace_role_permissions(
                s,
                _ctx(actor_id, org_id),
                role_id=role_id,
                permission_codes=frozenset({catalogue.PERMISSIONS_READ}),
            )
            order.append(("replace_commit", time.monotonic()))
        except BaseException as exc:
            errors.append(exc)
        finally:
            s.close()

    tg = Thread(target=grant_worker)
    tg.start()
    assert holding.wait(timeout=20)
    tr = Thread(target=replace_worker)
    tr.start()
    release.set()
    tg.join(timeout=45)
    tr.join(timeout=45)

    assert not errors, errors
    stamps = dict(order)
    assert "grant_commit" in stamps and "replace_commit" in stamps
    assert stamps["replace_commit"] >= stamps["grant_commit"]
