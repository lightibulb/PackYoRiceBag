# Batch C concurrency proof: branch deactivation vs warehouse creation.
# Real PostgreSQL, one connection per thread. Markers concurrency, db.
#
# Actors are real iam.user rows because org commands write audit events
# whose actor_user_id carries a foreign key to iam.user.
#
# Ordering is established with Events, never sleeps. The wrappers only
# pause a real repository locking read; PostgreSQL lock semantics are
# not replaced.
from __future__ import annotations

import uuid
from threading import Event, Thread, local

import pytest
from sqlalchemy import Engine, select

from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.org.application import permissions as perms
from pyrb.modules.org.application.commands import branches, warehouses
from pyrb.modules.org.application.errors import (
    BranchHasActiveWarehousesError,
    BranchInactiveError,
)
from pyrb.modules.org.infrastructure.models import Branch, Organization, Warehouse
from pyrb.modules.org.infrastructure.repositories import BranchRepository
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

ALL = frozenset(
    {
        perms.BRANCHES_CREATE,
        perms.BRANCHES_DEACTIVATE,
        perms.WAREHOUSES_CREATE,
        perms.WAREHOUSES_DEACTIVATE,
    }
)


def _actor(session) -> uuid.UUID:
    from pyrb.modules.iam.application.auth_service import hash_password
    from pyrb.modules.iam.infrastructure.models import User

    user = User(
        id=uuid7(),
        login_identity=f"cc-actor-{uuid7()}@example.com",
        password_hash=hash_password("cc-password"),
        display_name="CC Actor",
        is_active=True,
    )
    session.add(user)
    session.commit()
    return user.id


def _ctx(session, org_id: uuid.UUID) -> AuthorizationContext:
    return AuthorizationContext(user_id=_actor(session), org_id=org_id, permissions=ALL)


def _seed(db_engine: Engine):
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org = Organization(id=uuid7(), code=f"cc-{uuid7()}", name="CC", status="active")
        session.add(org)
        session.commit()
        ctx = _ctx(session, org.id)
        branch = branches.handle_create_branch(session, ctx, code="CCB", name="CCB")
        return factory, org.id, branch.id, ctx
    finally:
        session.close()


@pytest.mark.concurrency
@pytest.mark.db
def test_warehouse_commit_before_branch_deactivation_blocks_deactivation(
    db_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    factory, _org_id, branch_id, ctx = _seed(db_engine)
    reached, release = Event(), Event()
    flag = local()
    errors: list[BaseException] = []
    outcomes: list[str] = []

    original = BranchRepository.get_for_update

    def paused(self, bid, oid):
        if getattr(flag, "pause", False):
            reached.set()
            if not release.wait(timeout=20):
                raise RuntimeError("release timed out")
        return original(self, bid, oid)

    monkeypatch.setattr(BranchRepository, "get_for_update", paused)

    def deactivate_worker() -> None:
        flag.pause = True
        session = factory()
        try:
            branches.handle_deactivate_branch(session, ctx, branch_id=branch_id)
            outcomes.append("deactivated")
        except BranchHasActiveWarehousesError:
            outcomes.append("blocked")
        except BaseException as exc:
            errors.append(exc)
        finally:
            session.close()

    t = Thread(target=deactivate_worker)
    t.start()
    try:
        assert reached.wait(timeout=20)
        session = factory()
        try:
            warehouses.handle_create_warehouse(
                session,
                ctx,
                branch_id=branch_id,
                code="CCW",
                name="CCW",
            )
        finally:
            session.close()
    finally:
        release.set()
    t.join(timeout=45)

    assert not errors, errors
    assert outcomes == ["blocked"]

    verify = factory()
    try:
        branch = verify.get(Branch, branch_id)
        assert branch is not None and branch.status == "active"
        rows = (
            verify.execute(
                select(Warehouse.id).where(
                    Warehouse.branch_id == branch_id,
                    Warehouse.status == "active",
                )
            )
            .scalars()
            .all()
        )
        assert len(rows) == 1
    finally:
        verify.close()


@pytest.mark.concurrency
@pytest.mark.db
def test_branch_deactivation_before_warehouse_creation_rejects_warehouse(
    db_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    factory, _org_id, branch_id, ctx = _seed(db_engine)
    reached, release = Event(), Event()
    flag = local()
    errors: list[BaseException] = []
    outcomes: list[str] = []

    original = BranchRepository.get_for_share

    def paused(self, bid, oid):
        if getattr(flag, "pause", False):
            reached.set()
            if not release.wait(timeout=20):
                raise RuntimeError("release timed out")
        return original(self, bid, oid)

    monkeypatch.setattr(BranchRepository, "get_for_share", paused)

    def warehouse_worker() -> None:
        flag.pause = True
        session = factory()
        try:
            warehouses.handle_create_warehouse(
                session,
                ctx,
                branch_id=branch_id,
                code="CCW2",
                name="CCW2",
            )
            outcomes.append("created")
        except BranchInactiveError:
            outcomes.append("rejected")
        except BaseException as exc:
            errors.append(exc)
        finally:
            session.close()

    t = Thread(target=warehouse_worker)
    t.start()
    try:
        assert reached.wait(timeout=20)
        session = factory()
        try:
            branches.handle_deactivate_branch(session, ctx, branch_id=branch_id)
        finally:
            session.close()
    finally:
        release.set()
    t.join(timeout=45)

    assert not errors, errors
    assert outcomes == ["rejected"]

    verify = factory()
    try:
        branch = verify.get(Branch, branch_id)
        assert branch is not None and branch.status == "inactive"
        rows = (
            verify.execute(select(Warehouse.id).where(Warehouse.branch_id == branch_id))
            .scalars()
            .all()
        )
        assert rows == []
    finally:
        verify.close()
