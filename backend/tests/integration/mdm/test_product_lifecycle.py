from __future__ import annotations

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError, ProgrammingError

from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.mdm.application import product_permissions as perms
from pyrb.modules.mdm.application.commands import categories, products
from pyrb.modules.mdm.application.product_errors import (
    CategoryCycleError,
    CategoryHasActiveChildrenError,
    CategoryInactiveError,
    ProductConflictError,
    ProductInvalidError,
)
from pyrb.modules.mdm.infrastructure.product_models import Product, ProductCategory
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.audit.catalogue import (
    MDM_PRODUCT_CATEGORY_REPARENTED,
    MDM_PRODUCT_CREATED,
    MDM_PRODUCT_DEACTIVATED,
    MDM_PRODUCT_REACTIVATED,
    MDM_PRODUCT_UPDATED,
)
from pyrb.platform.audit.models import AuditEvent
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = pytest.mark.db
ALL = frozenset(code for code, _ in perms.PERMISSIONS)


def _seed(db_engine):
    factory = create_session_factory(db_engine)
    s = factory()
    try:
        org = Organization(id=uuid7(), code=f"p22-{uuid7()}", name="P22", status="active")
        s.add(org)
        s.commit()
        actor = User(
            id=uuid7(),
            login_identity=f"p22-{uuid7()}@example.com",
            password_hash=hash_password("p22-password"),
            display_name="P22",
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


def _count(s, org_id, action):
    return s.execute(
        select(func.count())
        .select_from(AuditEvent)
        .where(AuditEvent.org_id == org_id, AuditEvent.action == action)
    ).scalar_one()


def test_create_update_lifecycle_and_advisory_duplicate(db_engine) -> None:
    factory, org_id, ctx = _seed(db_engine)
    s = factory()
    try:
        cat = categories.handle_create_category(s, ctx, code="PADDY", name="Paddy")
        p, warnings = products.handle_create_product(
            s,
            ctx,
            code="PADDY-01",
            name="  Super   Paddy ",
            product_type="goods",
            category_id=cat.id,
        )
        assert p.code == "PADDY-01"
        assert p.name == "Super Paddy"
        assert p.name_normalized == "super paddy"
        assert warnings == []
        assert _count(s, org_id, MDM_PRODUCT_CREATED) == 1
        again, warn2 = products.handle_create_product(
            s, ctx, code="PADDY-02", name="SUPER PADDY", product_type="goods"
        )
        assert again.id != p.id
        assert any(w.product_id == p.id for w in warn2)
        updated = products.handle_update_product(
            s, ctx, product_id=p.id, changes={"name": "Kernel Paddy", "barcode": "123456"}
        )
        assert updated.name == "Kernel Paddy"
        assert updated.barcode == "123456"
        assert _count(s, org_id, MDM_PRODUCT_UPDATED) == 1
        products.handle_update_product(s, ctx, product_id=p.id, changes={"name": "Kernel Paddy"})
        assert _count(s, org_id, MDM_PRODUCT_UPDATED) == 1
        off = products.handle_set_product_active(s, ctx, product_id=p.id, active=False)
        stamp = off.deactivated_at
        assert off.status == "inactive" and stamp is not None
        products.handle_set_product_active(s, ctx, product_id=p.id, active=False)
        assert _count(s, org_id, MDM_PRODUCT_DEACTIVATED) == 1
        on = products.handle_set_product_active(s, ctx, product_id=p.id, active=True)
        assert on.status == "active"
        assert on.deactivated_at == stamp
        assert _count(s, org_id, MDM_PRODUCT_REACTIVATED) == 1
    finally:
        s.close()


def test_code_conflict_and_invalid_type_write_nothing(db_engine) -> None:
    factory, org_id, ctx = _seed(db_engine)
    s = factory()
    try:
        products.handle_create_product(s, ctx, code="RICE-1", name="Rice", product_type="goods")
        with pytest.raises(ProductConflictError):
            products.handle_create_product(
                s, ctx, code="rice-1", name="Other", product_type="goods"
            )
        with pytest.raises(ProductInvalidError):
            products.handle_create_product(s, ctx, code="RICE-2", name="Rice", product_type="wip")
        s.rollback()
        assert (
            s.execute(
                select(func.count()).select_from(Product).where(Product.organization_id == org_id)
            ).scalar_one()
            == 1
        )
        assert _count(s, org_id, MDM_PRODUCT_CREATED) == 1
    finally:
        s.close()


def test_category_hierarchy_cycle_depth_and_deactivation_rules(db_engine) -> None:
    factory, org_id, ctx = _seed(db_engine)
    s = factory()
    try:
        root = categories.handle_create_category(s, ctx, code="RAW", name="Raw materials")
        child = categories.handle_create_category(
            s, ctx, code="PADDY", name="Paddy", parent_id=root.id
        )
        with pytest.raises(CategoryCycleError):
            categories.handle_update_category(
                s, ctx, category_id=root.id, changes={"parent_id": child.id}
            )
        s.rollback()
        with pytest.raises(CategoryCycleError):
            categories.handle_update_category(
                s, ctx, category_id=root.id, changes={"parent_id": root.id}
            )
        s.rollback()
        with pytest.raises(CategoryHasActiveChildrenError):
            categories.handle_set_category_active(s, ctx, category_id=root.id, active=False)
        s.rollback()
        categories.handle_set_category_active(s, ctx, category_id=child.id, active=False)
        categories.handle_set_category_active(s, ctx, category_id=root.id, active=False)
        with pytest.raises(CategoryInactiveError):
            categories.handle_create_category(s, ctx, code="LEAF", name="Leaf", parent_id=root.id)
        s.rollback()
        new_root = categories.handle_create_category(s, ctx, code="FINISHED", name="Finished")
        categories.handle_update_category(
            s, ctx, category_id=child.id, changes={"parent_id": new_root.id}
        )
        assert _count(s, org_id, MDM_PRODUCT_CATEGORY_REPARENTED) == 1
    finally:
        s.close()


def test_direct_sql_cycle_and_product_type_immutability_are_rejected(db_engine) -> None:
    factory, _org_id, ctx = _seed(db_engine)
    s = factory()
    try:
        a = categories.handle_create_category(s, ctx, code="A", name="A")
        b = categories.handle_create_category(s, ctx, code="B", name="B", parent_id=a.id)
        p = products.handle_create_product(s, ctx, code="P1", name="P", product_type="goods")[0]
        for stmt, params in (
            (
                "UPDATE mdm.product_category SET parent_id = :c WHERE id = :p",
                {"c": b.id, "p": a.id},
            ),
            ("UPDATE mdm.product SET product_type = 'service' WHERE id = :p", {"p": p.id}),
        ):
            with pytest.raises((IntegrityError, ProgrammingError)):
                s.execute(text(stmt), params)
            s.rollback()
        assert s.get(ProductCategory, a.id).parent_id is None
    finally:
        s.close()
