# P2.3 concurrency proofs. Real PG, one connection per thread, barriers.
from __future__ import annotations

from threading import Barrier, Thread

import pytest
from sqlalchemy import func, select

from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.mdm.application import product_permissions as product_perms
from pyrb.modules.mdm.application import uom_permissions as perms
from pyrb.modules.mdm.application.commands import (
    product_conversions,
    product_units,
    products,
    units,
)
from pyrb.modules.mdm.application.uom_catalogue import STANDARD_UNITS
from pyrb.modules.mdm.application.uom_errors import (
    ProductConversionConflictError,
    UnitConflictError,
)
from pyrb.modules.mdm.infrastructure.uom_models import (
    ProductUnit,
    ProductUnitConversion,
    UnitOfMeasure,
)
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.audit.catalogue import MDM_UNIT_CREATED, MDM_UNITS_PROVISIONED
from pyrb.platform.audit.models import AuditEvent
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = [pytest.mark.concurrency, pytest.mark.db, pytest.mark.timeout(120)]
ALL = frozenset(code for code, _ in perms.PERMISSIONS) | frozenset(
    code for code, _ in product_perms.PERMISSIONS
)


def _seed(db_engine):
    factory = create_session_factory(db_engine)
    s = factory()
    try:
        org = Organization(id=uuid7(), code=f"cc23-{uuid7()}", name="CC", status="active")
        s.add(org)
        s.commit()
        actor = User(
            id=uuid7(),
            login_identity=f"cc23-{uuid7()}@example.com",
            password_hash=hash_password("cc23-password"),
            display_name="CC",
            is_active=True,
        )
        s.add(actor)
        s.commit()
        return (
            factory,
            org.id,
            AuthorizationContext(user_id=actor.id, org_id=org.id, permissions=ALL),
        )
    finally:
        s.close()


def _run(workers):
    errors: list[BaseException] = []

    def wrap(fn):
        def runner():
            try:
                fn()
            except BaseException as exc:
                errors.append(exc)

        return runner

    threads = [Thread(target=wrap(w)) for w in workers]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    assert not any(t.is_alive() for t in threads), "worker hung: probable deadlock"
    return errors


def _audit_count(s, org_id, action):
    return s.execute(
        select(func.count())
        .select_from(AuditEvent)
        .where(AuditEvent.org_id == org_id, AuditEvent.action == action)
    ).scalar_one()


def test_concurrent_provision_yields_exact_catalogue_once(db_engine) -> None:
    factory, org_id, ctx = _seed(db_engine)
    attempts = 4
    barrier = Barrier(attempts)

    def worker():
        s = factory()
        try:
            barrier.wait(timeout=30)
            units.handle_provision_standard_units(s, ctx)
        finally:
            s.close()

    assert not _run([worker for _ in range(attempts)])
    s = factory()
    try:
        n = s.execute(
            select(func.count())
            .select_from(UnitOfMeasure)
            .where(UnitOfMeasure.organization_id == org_id)
        ).scalar_one()
        assert n == len(STANDARD_UNITS)
        assert _audit_count(s, org_id, MDM_UNITS_PROVISIONED) == 1
    finally:
        s.close()


def test_concurrent_duplicate_unit_code_one_row_one_audit(db_engine) -> None:
    factory, org_id, ctx = _seed(db_engine)
    attempts = 4
    barrier = Barrier(attempts)
    conflicts: list[str] = []

    def worker():
        s = factory()
        try:
            barrier.wait(timeout=30)
            try:
                units.handle_create_unit(
                    s,
                    ctx,
                    code="MAUND",
                    name="Maund",
                    dimension_code="mass",
                    factor_to_canonical="37.32417216",
                )
            except UnitConflictError:
                conflicts.append("conflict")
        finally:
            s.close()

    assert not _run([worker for _ in range(attempts)])
    s = factory()
    try:
        n = s.execute(
            select(func.count())
            .select_from(UnitOfMeasure)
            .where(UnitOfMeasure.organization_id == org_id, UnitOfMeasure.code == "MAUND")
        ).scalar_one()
        assert n == 1
        assert _audit_count(s, org_id, MDM_UNIT_CREATED) == 1
        assert len(conflicts) == attempts - 1
    finally:
        s.close()


def test_concurrent_base_switch_keeps_exactly_one_base(db_engine) -> None:
    factory, _org_id, ctx = _seed(db_engine)
    s = factory()
    try:
        created = units.handle_provision_standard_units(s, ctx)
        by_code = {u.code: u for u in created}
        pid = products.handle_create_product(
            s, ctx, code="RICE", name="Rice", product_type="goods"
        )[0].id
        a = product_units.handle_assign_product_unit(
            s, ctx, product_id=pid, unit_id=by_code["KG"].id
        )
        b = product_units.handle_assign_product_unit(
            s, ctx, product_id=pid, unit_id=by_code["TONNE"].id
        )
        ids = (a.id, b.id)
    finally:
        s.close()
    barrier = Barrier(2)

    def make_worker(target_id):
        def worker():
            s = factory()
            try:
                barrier.wait(timeout=30)
                product_units.handle_set_base_unit(s, ctx, product_id=pid, assignment_id=target_id)
            finally:
                s.close()

        return worker

    assert not _run([make_worker(ids[0]), make_worker(ids[1])])
    s = factory()
    try:
        bases = (
            s.execute(
                select(ProductUnit).where(
                    ProductUnit.product_id == pid,
                    ProductUnit.is_base.is_(True),
                    ProductUnit.is_active.is_(True),
                )
            )
            .scalars()
            .all()
        )
        assert len(bases) == 1
        assert bases[0].id in ids
    finally:
        s.close()


def test_concurrent_packaging_pair_one_active(db_engine) -> None:
    factory, _org_id, ctx = _seed(db_engine)
    s = factory()
    try:
        created = units.handle_provision_standard_units(s, ctx)
        by_code = {u.code: u for u in created}
        bag = units.handle_create_unit(
            s, ctx, code="BAG", name="Bag", dimension_code="count", factor_to_canonical="1"
        )
        pid = products.handle_create_product(
            s, ctx, code="RICE", name="Rice", product_type="goods"
        )[0].id
        bag_id, kg_id = bag.id, by_code["KG"].id
    finally:
        s.close()
    attempts = 4
    barrier = Barrier(attempts)
    conflicts: list[str] = []

    def make_worker(factor):
        def worker():
            s = factory()
            try:
                barrier.wait(timeout=30)
                try:
                    product_conversions.handle_create_product_conversion(
                        s,
                        ctx,
                        product_id=pid,
                        from_unit_id=bag_id,
                        to_unit_id=kg_id,
                        factor=factor,
                    )
                except ProductConversionConflictError:
                    conflicts.append("conflict")
            finally:
                s.close()

        return worker

    assert not _run([make_worker(str(25 + i)) for i in range(attempts)])
    s = factory()
    try:
        n = s.execute(
            select(func.count())
            .select_from(ProductUnitConversion)
            .where(
                ProductUnitConversion.product_id == pid,
                ProductUnitConversion.is_active.is_(True),
            )
        ).scalar_one()
        assert n == 1
        assert len(conflicts) == attempts - 1
    finally:
        s.close()
