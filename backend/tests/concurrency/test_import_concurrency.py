# P2.5 concurrency proofs. Real PostgreSQL, one connection per thread, barriers.
from __future__ import annotations

from threading import Barrier, Thread

import pytest
from sqlalchemy import func, select

from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.mdm.application import import_permissions as perms
from pyrb.modules.mdm.application import product_permissions as product_perms
from pyrb.modules.mdm.application import uom_permissions as uom_perms
from pyrb.modules.mdm.application.commands import imports
from pyrb.modules.mdm.application.import_errors import ImportBusyError, ImportStateError
from pyrb.modules.mdm.infrastructure.uom_models import UnitOfMeasure
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = [pytest.mark.concurrency, pytest.mark.db, pytest.mark.timeout(180)]
ALL = (
    frozenset(code for code, _ in perms.PERMISSIONS)
    | frozenset(code for code, _ in product_perms.PERMISSIONS)
    | frozenset(code for code, _ in uom_perms.PERMISSIONS)
)
TOLERATED = (ImportBusyError, ImportStateError)
CSV = b"code,name,dimension_code,factor_to_canonical\nMAUND,Maund,mass,37.32417216\n"


def _uniq(prefix: str) -> str:
    return f"{prefix}{uuid7().hex[-16:].upper()}"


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
        elif name.endswith("_by_id"):
            kwargs[name] = actor_id
        elif name == "status":
            kwargs[name] = "active"
        elif name == "code":
            kwargs[name] = _uniq("C")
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
            login_identity=f"c25-{uuid7()}@example.com",
            password_hash=hash_password("c25-password"),
            display_name="C25",
            is_active=True,
        )
        session.add(actor)
        session.commit()
        org = _insert(
            session,
            Organization,
            actor.id,
            id=uuid7(),
            code=_uniq("O"),
            name="C25",
            status="active",
        )
        ctx = AuthorizationContext(user_id=actor.id, org_id=org.id, permissions=ALL)
        return factory, org.id, ctx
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

    threads = [Thread(target=wrap(w)) for w in workers]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=90)
    assert not any(t.is_alive() for t in threads), "worker hung: probable deadlock"
    return errors


def _prepared_job(factory, ctx, content=CSV):
    session = factory()
    try:
        job = imports.handle_create_import(
            session, ctx, entity_type="unit", file_name="c.csv", content=content
        )
        imports.handle_preview_import(session, ctx, job_id=job.id)
        imports.handle_approve_import(session, ctx, job_id=job.id)
        return job.id
    finally:
        session.close()


def test_concurrent_execution_of_same_job_creates_record_once(db_engine) -> None:
    factory, org_id, ctx = _seed(db_engine)
    job_id = _prepared_job(factory, ctx)
    attempts = 4
    barrier = Barrier(attempts)

    def worker():
        session = factory()
        try:
            barrier.wait(timeout=30)
            imports.handle_execute_import(session, ctx, job_id=job_id)
        finally:
            session.close()

    assert not _run([worker for _ in range(attempts)])
    session = factory()
    try:
        assert (
            session.execute(
                select(func.count())
                .select_from(UnitOfMeasure)
                .where(
                    UnitOfMeasure.organization_id == org_id,
                    UnitOfMeasure.code == "MAUND",
                )
            ).scalar_one()
            == 1
        )
    finally:
        session.close()


def test_two_jobs_with_same_file_do_not_duplicate_records(db_engine) -> None:
    factory, org_id, ctx = _seed(db_engine)
    first = _prepared_job(factory, ctx)
    second = _prepared_job(factory, ctx)
    barrier = Barrier(2)

    def make_worker(job_id):
        def worker():
            session = factory()
            try:
                barrier.wait(timeout=30)
                imports.handle_execute_import(session, ctx, job_id=job_id)
            finally:
                session.close()

        return worker

    assert not _run([make_worker(first), make_worker(second)])
    session = factory()
    try:
        assert (
            session.execute(
                select(func.count())
                .select_from(UnitOfMeasure)
                .where(
                    UnitOfMeasure.organization_id == org_id,
                    UnitOfMeasure.code == "MAUND",
                )
            ).scalar_one()
            == 1
        )
    finally:
        session.close()
