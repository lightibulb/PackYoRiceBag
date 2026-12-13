# P2.4 concurrency proofs. Real PostgreSQL, one connection per thread, barriers.
# Explicit markers: the concurrency directory gets no auto-marker.
from __future__ import annotations

from threading import Barrier, Thread

import pytest
from sqlalchemy import func, select

from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.org.application import location_permissions as perms
from pyrb.modules.org.application.commands import locations
from pyrb.modules.org.application.errors import (
    LocationConflictError,
    LocationCycleError,
    LocationHasActiveChildrenError,
    LocationHasChildrenError,
    LocationParentInactiveError,
)
from pyrb.modules.org.infrastructure.location_models import StorageLocation
from pyrb.modules.org.infrastructure.models import Branch, Organization, Warehouse
from pyrb.platform.audit.catalogue import ORG_STORAGE_LOCATION_CREATED
from pyrb.platform.audit.models import AuditEvent
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = [pytest.mark.concurrency, pytest.mark.db, pytest.mark.timeout(180)]
ALL = frozenset(code for code, _ in perms.PERMISSIONS)
TOLERATED = (
    LocationConflictError,
    LocationCycleError,
    LocationHasChildrenError,
    LocationHasActiveChildrenError,
    LocationParentInactiveError,
)


def _insert(session, model, actor_id, **provided):
    kwargs = dict(provided)
    for column in model.__table__.columns:
        if column.name in kwargs or column.nullable:
            continue
        if column.default is not None or column.server_default is not None:
            continue
        name = column.name
        if column.primary_key:
            kwargs[name] = uuid7()
        elif name == "organization_id":
            kwargs[name] = provided["organization_id"]
        elif name == "branch_id":
            kwargs[name] = provided["branch_id"]
        elif name.endswith("_by_id"):
            kwargs[name] = actor_id
        elif name == "status":
            kwargs[name] = "active"
        elif name == "code":
            kwargs[name] = f"C{uuid7().hex[-16:].upper()}"
        elif name == "name":
            kwargs[name] = "Auto"
        else:
            raise AssertionError(f"unexpected required column {model.__name__}.{name}")
    row = model(**kwargs)
    session.add(row)
    session.commit()
    return row


def _seed(db_engine):
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        actor = User(
            id=uuid7(),
            login_identity=f"c24-{uuid7()}@example.com",
            password_hash=hash_password("c24-password"),
            display_name="C24",
            is_active=True,
        )
        session.add(actor)
        session.commit()
        org = _insert(
            session,
            Organization,
            actor.id,
            id=uuid7(),
            code=f"O{uuid7().hex[-16:].upper()}",
            name="C24",
            status="active",
        )
        branch = _insert(
            session,
            Branch,
            actor.id,
            id=uuid7(),
            organization_id=org.id,
            code=f"B{uuid7().hex[-16:].upper()}",
            name="Main",
            status="active",
        )
        warehouse = _insert(
            session,
            Warehouse,
            actor.id,
            id=uuid7(),
            organization_id=org.id,
            branch_id=branch.id,
            code="WH01",
            name="WH01",
            status="active",
        )
        ctx = AuthorizationContext(user_id=actor.id, org_id=org.id, permissions=ALL)
        return factory, org.id, warehouse.id, ctx
    finally:
        session.close()


def _run(workers):
    errors: list[BaseException] = []

    def wrap(fn):
        def runner():
            try:
                fn()
            except TOLERATED:
                pass
            except BaseException as exc:
                errors.append(exc)

        return runner

    threads = [Thread(target=wrap(worker)) for worker in workers]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=90)
    assert not any(t.is_alive() for t in threads), "worker hung: probable deadlock"
    return errors


def _audit_count(session, org_id, action):
    return session.execute(
        select(func.count())
        .select_from(AuditEvent)
        .where(AuditEvent.org_id == org_id, AuditEvent.action == action)
    ).scalar_one()


def test_concurrent_duplicate_code_yields_one_row_one_audit(db_engine) -> None:
    factory, org_id, warehouse_id, ctx = _seed(db_engine)
    attempts = 4
    barrier = Barrier(attempts)

    def worker():
        session = factory()
        try:
            barrier.wait(timeout=30)
            locations.handle_create_location(
                session,
                ctx,
                warehouse_id=warehouse_id,
                code="Z01",
                name="Zone",
                location_type="zone",
                purpose="storage",
            )
        finally:
            session.close()

    assert not _run([worker for _ in range(attempts)])
    session = factory()
    try:
        assert (
            session.execute(
                select(func.count())
                .select_from(StorageLocation)
                .where(
                    StorageLocation.organization_id == org_id,
                    StorageLocation.code == "Z01",
                )
            ).scalar_one()
            == 1
        )
        assert _audit_count(session, org_id, ORG_STORAGE_LOCATION_CREATED) == 1
    finally:
        session.close()


def test_concurrent_reparenting_never_creates_a_cycle(db_engine) -> None:
    factory, org_id, warehouse_id, ctx = _seed(db_engine)
    session = factory()
    try:
        a = locations.handle_create_location(
            session,
            ctx,
            warehouse_id=warehouse_id,
            code="A",
            name="A",
            location_type="zone",
            purpose="storage",
        )
        b = locations.handle_create_location(
            session,
            ctx,
            warehouse_id=warehouse_id,
            code="B",
            name="B",
            location_type="zone",
            purpose="storage",
        )
        ids = (a.id, b.id)
    finally:
        session.close()
    barrier = Barrier(2)

    def make_worker(self_id, other_id):
        def worker():
            session = factory()
            try:
                barrier.wait(timeout=30)
                locations.handle_reparent_location(
                    session, ctx, location_id=self_id, parent_id=other_id
                )
            finally:
                session.close()

        return worker

    assert not _run([make_worker(ids[0], ids[1]), make_worker(ids[1], ids[0])])
    session = factory()
    try:
        rows = (
            session.execute(
                select(StorageLocation).where(StorageLocation.organization_id == org_id)
            )
            .scalars()
            .all()
        )
        parents = {row.id: row.parent_id for row in rows}
        assert not (parents[ids[0]] == ids[1] and parents[ids[1]] == ids[0])
    finally:
        session.close()


def test_concurrent_parent_deactivation_and_child_creation(db_engine) -> None:
    """Invariant: an ACTIVE child never sits under an INACTIVE parent."""
    factory, _org_id, warehouse_id, ctx = _seed(db_engine)
    session = factory()
    try:
        parent = locations.handle_create_location(
            session,
            ctx,
            warehouse_id=warehouse_id,
            code="Z01",
            name="Zone",
            location_type="zone",
            purpose="storage",
        )
        parent_id = parent.id
    finally:
        session.close()
    barrier = Barrier(2)

    def deactivate():
        session = factory()
        try:
            barrier.wait(timeout=30)
            locations.handle_set_location_active(session, ctx, location_id=parent_id, active=False)
        finally:
            session.close()

    def create_child():
        session = factory()
        try:
            barrier.wait(timeout=30)
            locations.handle_create_location(
                session,
                ctx,
                warehouse_id=warehouse_id,
                code="R01",
                name="Rack",
                location_type="rack",
                purpose="storage",
                parent_id=parent_id,
            )
        finally:
            session.close()

    assert not _run([deactivate, create_child])
    session = factory()
    try:
        parent_row = session.get(StorageLocation, parent_id)
        children = (
            session.execute(select(StorageLocation).where(StorageLocation.parent_id == parent_id))
            .scalars()
            .all()
        )
        if parent_row.status == "inactive":
            assert all(child.status == "inactive" for child in children)
    finally:
        session.close()


def test_concurrent_deactivation_emits_exactly_one_audit(db_engine) -> None:
    from pyrb.platform.audit.catalogue import ORG_STORAGE_LOCATION_DEACTIVATED

    factory, org_id, warehouse_id, ctx = _seed(db_engine)
    session = factory()
    try:
        row = locations.handle_create_location(
            session,
            ctx,
            warehouse_id=warehouse_id,
            code="Z01",
            name="Zone",
            location_type="zone",
            purpose="storage",
        )
        location_id = row.id
    finally:
        session.close()
    attempts = 5
    barrier = Barrier(attempts)

    def worker():
        session = factory()
        try:
            barrier.wait(timeout=30)
            locations.handle_set_location_active(
                session, ctx, location_id=location_id, active=False
            )
        finally:
            session.close()

    assert not _run([worker for _ in range(attempts)])
    session = factory()
    try:
        assert session.get(StorageLocation, location_id).status == "inactive"
        assert _audit_count(session, org_id, ORG_STORAGE_LOCATION_DEACTIVATED) == 1
    finally:
        session.close()
