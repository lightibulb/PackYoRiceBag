# P2.2 concurrency proofs. Real PostgreSQL, one connection per thread, barriers.
# Explicit markers: the concurrency directory gets no auto-marker from conftest.
from __future__ import annotations

import contextlib
from threading import Barrier, Thread

import pytest
from sqlalchemy import func, select

from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.mdm.application import product_permissions as perms
from pyrb.modules.mdm.application.commands import attributes, categories, products, variants
from pyrb.modules.mdm.application.product_errors import (
    CategoryCycleError,
    ProductConflictError,
    VariantConflictError,
)
from pyrb.modules.mdm.infrastructure.product_models import Product, ProductCategory, ProductVariant
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.audit.catalogue import MDM_PRODUCT_CREATED, MDM_PRODUCT_VARIANT_CREATED
from pyrb.platform.audit.models import AuditEvent
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = [pytest.mark.concurrency, pytest.mark.db, pytest.mark.timeout(120)]
ALL = frozenset(code for code, _ in perms.PERMISSIONS)


def _seed(db_engine):
    factory = create_session_factory(db_engine)
    s = factory()
    try:
        org = Organization(id=uuid7(), code=f"pc22-{uuid7()}", name="PC", status="active")
        s.add(org)
        s.commit()
        actor = User(
            id=uuid7(),
            login_identity=f"pc22-{uuid7()}@example.com",
            password_hash=hash_password("pc22-password"),
            display_name="PC",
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


def test_concurrent_duplicate_product_code_yields_one_row_one_audit(db_engine) -> None:
    factory, org_id, ctx = _seed(db_engine)
    attempts = 4
    barrier = Barrier(attempts)
    conflicts: list[str] = []

    def worker():
        s = factory()
        try:
            barrier.wait(timeout=30)
            try:
                products.handle_create_product(
                    s, ctx, code="RACE", name="Race", product_type="goods"
                )
            except ProductConflictError:
                conflicts.append("conflict")
        finally:
            s.close()

    assert not _run([worker for _ in range(attempts)])
    s = factory()
    try:
        assert (
            s.execute(
                select(func.count())
                .select_from(Product)
                .where(Product.organization_id == org_id, Product.code == "RACE")
            ).scalar_one()
            == 1
        )
        assert _audit_count(s, org_id, MDM_PRODUCT_CREATED) == 1
        assert len(conflicts) == attempts - 1
    finally:
        s.close()


def test_concurrent_duplicate_variant_combination_yields_one_row(db_engine) -> None:
    factory, org_id, ctx = _seed(db_engine)
    s = factory()
    try:
        pid = products.handle_create_product(
            s, ctx, code="RICE", name="Rice", product_type="goods"
        )[0].id
        aid = attributes.handle_create_attribute(
            s, ctx, code="grade", name="Grade", value_type="text", is_variant_defining=True
        ).id
    finally:
        s.close()
    attempts = 4
    barrier = Barrier(attempts)
    conflicts: list[str] = []

    def make_worker(index):
        def worker():
            s = factory()
            try:
                barrier.wait(timeout=30)
                try:
                    variants.handle_create_variant(
                        s,
                        ctx,
                        product_id=pid,
                        code=f"V{index}",
                        attributes=[{"attribute_id": aid, "value": "A"}],
                    )
                except VariantConflictError:
                    conflicts.append("conflict")
            finally:
                s.close()

        return worker

    assert not _run([make_worker(i) for i in range(attempts)])
    s = factory()
    try:
        assert (
            s.execute(
                select(func.count())
                .select_from(ProductVariant)
                .where(ProductVariant.product_id == pid)
            ).scalar_one()
            == 1
        )
        assert _audit_count(s, org_id, MDM_PRODUCT_VARIANT_CREATED) == 1
        assert len(conflicts) == attempts - 1
    finally:
        s.close()


def test_concurrent_reparenting_never_creates_a_cycle(db_engine) -> None:
    factory, org_id, ctx = _seed(db_engine)
    s = factory()
    try:
        a = categories.handle_create_category(s, ctx, code="A", name="A").id
        b = categories.handle_create_category(s, ctx, code="B", name="B").id
    finally:
        s.close()
    barrier = Barrier(2)

    def make_worker(self_id, other_id):
        def worker():
            s = factory()
            try:
                barrier.wait(timeout=30)
                with contextlib.suppress(CategoryCycleError):
                    categories.handle_update_category(
                        s, ctx, category_id=self_id, changes={"parent_id": other_id}
                    )
            finally:
                s.close()

        return worker

    assert not _run([make_worker(a, b), make_worker(b, a)])
    s = factory()
    try:
        rows = (
            s.execute(select(ProductCategory).where(ProductCategory.organization_id == org_id))
            .scalars()
            .all()
        )
        parents = {r.id: r.parent_id for r in rows}
        # At most one direction may have succeeded; no two-node cycle.
        assert not (parents[a] == b and parents[b] == a)
    finally:
        s.close()
