# P2.2 security: cross-tenant IDOR + composite FK rejection at the DB layer.
from __future__ import annotations

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, ProgrammingError

from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.mdm.application import product_permissions as perms
from pyrb.modules.mdm.application import product_queries as queries
from pyrb.modules.mdm.application.commands import attributes, categories, products, variants
from pyrb.modules.mdm.application.product_errors import (
    AttributeNotFoundError,
    CategoryNotFoundError,
    ProductNotFoundError,
    VariantNotFoundError,
)
from pyrb.modules.mdm.infrastructure.product_models import Product, ProductVariant
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = [pytest.mark.db, pytest.mark.security]
ALL = frozenset(code for code, _ in perms.PERMISSIONS)


def _ctx(s, org_id):
    actor = User(
        id=uuid7(),
        login_identity=f"ti22-{uuid7()}@example.com",
        password_hash=hash_password("ti22-password"),
        display_name="TI",
        is_active=True,
    )
    s.add(actor)
    s.commit()
    return AuthorizationContext(user_id=actor.id, org_id=org_id, permissions=ALL)


def _seed(db_engine):
    factory = create_session_factory(db_engine)
    s = factory()
    try:
        a = Organization(id=uuid7(), code=f"ta22-{uuid7()}", name="Same", status="active")
        b = Organization(id=uuid7(), code=f"tb22-{uuid7()}", name="Same", status="active")
        s.add_all([a, b])
        s.commit()
        ca, cb = _ctx(s, a.id), _ctx(s, b.id)
        cat_a = categories.handle_create_category(s, ca, code="PADDY", name="Paddy")
        cat_b = categories.handle_create_category(s, cb, code="PADDY", name="Paddy")
        attr_a = attributes.handle_create_attribute(
            s, ca, code="grade", name="Grade", value_type="text", is_variant_defining=True
        )
        pa = products.handle_create_product(
            s,
            ca,
            code="RICE",
            name="Rice",
            product_type="goods",
            category_id=cat_a.id,
            external_ref="SHARED",
        )[0]
        pb = products.handle_create_product(
            s,
            cb,
            code="RICE",
            name="Rice",
            product_type="goods",
            category_id=cat_b.id,
            external_ref="SHARED",
        )[0]
        va = variants.handle_create_variant(
            s,
            ca,
            product_id=pa.id,
            code="RICE-A",
            attributes=[{"attribute_id": attr_a.id, "value": "A"}],
        )
        return (factory, a.id, b.id, ca, cb, cat_a.id, cat_b.id, attr_a.id, pa.id, pb.id, va.id)
    finally:
        s.close()


def test_same_codes_coexist_and_cross_tenant_access_is_denied(db_engine) -> None:
    (factory, org_a, org_b, _ca, cb, cat_a, _cat_b, attr_a, pa, pb, va) = _seed(db_engine)
    s = factory()
    try:
        assert queries.get_product(s, pa, org_b) is None
        assert [r.id for r in queries.list_products(s, org_b, q="Rice")] == [pb]
        assert [r.id for r in queries.list_products(s, org_a, q="Rice")] == [pa]
        with pytest.raises(ProductNotFoundError):
            products.handle_update_product(s, cb, product_id=pa, changes={"name": "Hacked"})
        s.rollback()
        with pytest.raises(ProductNotFoundError):
            products.handle_set_product_active(s, cb, product_id=pa, active=False)
        s.rollback()
        with pytest.raises(CategoryNotFoundError):
            categories.handle_update_category(s, cb, category_id=cat_a, changes={"name": "X"})
        s.rollback()
        with pytest.raises(AttributeNotFoundError):
            attributes.handle_update_attribute(s, cb, attribute_id=attr_a, changes={"name": "X"})
        s.rollback()
        with pytest.raises(VariantNotFoundError):
            variants.handle_set_variant_active(s, cb, product_id=pb, variant_id=va, active=False)
        s.rollback()
        with pytest.raises(CategoryNotFoundError):
            products.handle_create_product(
                s, cb, code="X1", name="X", product_type="goods", category_id=cat_a
            )
        s.rollback()
        s.expire_all()
        assert s.get(Product, pa).name == "Rice"
    finally:
        s.close()


def test_cross_tenant_relationships_rejected_by_composite_fks(db_engine) -> None:
    (factory, _org_a, _org_b, _ca, _cb, cat_a, cat_b, _attr_a, pa, pb, va) = _seed(db_engine)
    s = factory()
    try:
        for stmt, params, constraint in (
            (
                "UPDATE mdm.product SET category_id = :c WHERE id = :p",
                {"c": cat_a, "p": pb},
                "fk_product_category_org",
            ),
            (
                "UPDATE mdm.product_category SET parent_id = :c WHERE id = :p",
                {"c": cat_a, "p": cat_b},
                "fk_product_category_parent_org",
            ),
            (
                "UPDATE mdm.product_variant SET product_id = :p WHERE id = :v",
                {"p": pb, "v": va},
                "fk_product_variant_product_org",
            ),
        ):
            with pytest.raises((IntegrityError, ProgrammingError)) as caught:
                s.execute(text(stmt), params)
            s.rollback()
            name = getattr(getattr(caught.value.orig, "diag", None), "constraint_name", "")
            assert name in (constraint, ""), (name, constraint)
        assert s.get(ProductVariant, va).product_id == pa
    finally:
        s.close()
