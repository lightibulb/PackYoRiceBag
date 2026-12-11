# P2.2 security: cross-tenant IDOR, composite FK rejection, immutability triggers.
#
# P22-15 FIX (found by CI). The previous version of
# test_cross_tenant_relationships_rejected_by_composite_fks was wrong twice:
#
# 1. It read diag.constraint_name via getattr(..., "constraint_name", "").
#    psycopg PRESENTS that attribute with value None when the error was raised
#    by RAISE EXCEPTION (a trigger), so getattr returned None, not the ""
#    default. pyrb.platform.errors.integrity_constraint_name already normalizes
#    this with `or ""`; the test had reimplemented the helper incorrectly.
#
# 2. It claimed FK protection for an UPDATE that never reaches the FK:
#    UPDATE mdm.product_variant SET product_id = ... is rejected FIRST by
#    tg_product_variant_immutable. Accepting "" as a pass also let ANY unrelated
#    failure masquerade as FK proof.
#
# Now: composite FKs are proven by INSERT (UPDATE triggers cannot intercept an
# INSERT), asserting EXACT constraint names. Trigger guards are proven separately
# by UPDATE, asserting SQLSTATE 23514 and the exact trigger message. There is no
# "" escape hatch, so an unrelated failure cannot pass as integrity proof.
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
from pyrb.platform.errors import integrity_constraint_name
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
    """Composite FK proof via INSERT.

    An INSERT is used deliberately: the scope-immutability triggers are BEFORE
    UPDATE, so an UPDATE of a scope column is rejected by the trigger and never
    reaches the FK. Only an INSERT exercises the composite FK itself. Each case
    supplies a LOCAL parent for every other reference, so exactly ONE FK can
    fail and the constraint name is deterministic.
    """
    (factory, _org_a, org_b, _ca, cb, cat_a, _cat_b, attr_a, pa, pb, va) = _seed(db_engine)
    s = factory()
    try:
        # Local org-B attribute and variant, so the value-row cases isolate a
        # single failing FK instead of two simultaneous ones.
        attr_b = attributes.handle_create_attribute(
            s, cb, code="grade", name="Grade", value_type="text", is_variant_defining=True
        )
        vb = variants.handle_create_variant(
            s,
            cb,
            product_id=pb,
            code="RICE-B",
            attributes=[{"attribute_id": attr_b.id, "value": "B"}],
        )
        actor = cb.user_id
        cases = (
            (
                "INSERT INTO mdm.product "
                "(id, organization_id, code, name, name_normalized, product_type, "
                " category_id, created_by_id, updated_by_id) "
                "VALUES (:id, :org, 'XFK1', 'X', 'x', 'goods', :parent, :actor, :actor)",
                {"id": uuid7(), "org": org_b, "parent": cat_a, "actor": actor},
                "fk_product_category_org",
            ),
            (
                "INSERT INTO mdm.product_category "
                "(id, organization_id, code, name, parent_id, created_by_id, updated_by_id) "
                "VALUES (:id, :org, 'XFKCAT', 'X', :parent, :actor, :actor)",
                {"id": uuid7(), "org": org_b, "parent": cat_a, "actor": actor},
                "fk_product_category_parent_org",
            ),
            (
                "INSERT INTO mdm.product_variant "
                "(id, organization_id, product_id, code, combination_key, "
                " created_by_id, updated_by_id) "
                "VALUES (:id, :org, :parent, 'XFKV1', 'grade=x', :actor, :actor)",
                {"id": uuid7(), "org": org_b, "parent": pa, "actor": actor},
                "fk_product_variant_product_org",
            ),
            (
                "INSERT INTO mdm.product_variant_attribute "
                "(id, organization_id, variant_id, attribute_id, value_text, "
                " created_by_id, updated_by_id) "
                "VALUES (:id, :org, :parent, :attr, 'A', :actor, :actor)",
                {"id": uuid7(), "org": org_b, "parent": va, "attr": attr_b.id, "actor": actor},
                "fk_product_variant_attribute_variant_org",
            ),
            (
                "INSERT INTO mdm.product_variant_attribute "
                "(id, organization_id, variant_id, attribute_id, value_text, "
                " created_by_id, updated_by_id) "
                "VALUES (:id, :org, :variant, :parent, 'A', :actor, :actor)",
                {"id": uuid7(), "org": org_b, "variant": vb.id, "parent": attr_a, "actor": actor},
                "fk_product_variant_attribute_attribute_org",
            ),
        )
        for stmt, params, constraint in cases:
            with pytest.raises((IntegrityError, ProgrammingError)) as caught:
                s.execute(text(stmt), params)
                s.flush()
            name = integrity_constraint_name(caught.value)
            s.rollback()
            assert name == constraint, (constraint, name, str(caught.value.orig))
        s.expire_all()
        assert s.get(ProductVariant, va).product_id == pa
    finally:
        s.close()


def test_scope_and_identity_mutation_rejected_by_triggers(db_engine) -> None:
    """Trigger proof via UPDATE, asserting SQLSTATE and the exact message.

    These are a DIFFERENT mechanism from the composite FKs above. Recording them
    separately keeps each assertion honest about what actually rejected the write.
    """
    (factory, _org_a, org_b, ca, _cb, cat_a, _cat_b, attr_a, pa, pb, va) = _seed(db_engine)
    s = factory()
    try:
        child = categories.handle_create_category(
            s, ca, code="CHILD", name="Child", parent_id=cat_a
        )
        cases = (
            (
                "UPDATE mdm.product SET organization_id = :o WHERE id = :p",
                {"o": org_b, "p": pa},
                "mdm.product_organization_immutable",
            ),
            (
                "UPDATE mdm.product SET product_type = 'service' WHERE id = :p",
                {"p": pa},
                "mdm.product_type_immutable",
            ),
            (
                "UPDATE mdm.product_variant SET product_id = :q WHERE id = :v",
                {"q": pb, "v": va},
                "mdm.product_variant_scope_immutable",
            ),
            (
                "UPDATE mdm.product_variant SET combination_key = 'grade=z' WHERE id = :v",
                {"v": va},
                "mdm.product_variant_combination_immutable",
            ),
            (
                "UPDATE mdm.product_attribute SET value_type = 'integer' WHERE id = :a",
                {"a": attr_a},
                "mdm.product_attribute_identity_immutable",
            ),
            (
                "UPDATE mdm.product_category SET parent_id = :c WHERE id = :p",
                {"c": child.id, "p": cat_a},
                "mdm.product_category_cycle",
            ),
        )
        for stmt, params, message in cases:
            with pytest.raises((IntegrityError, ProgrammingError)) as caught:
                s.execute(text(stmt), params)
                s.flush()
            s.rollback()
            assert getattr(caught.value.orig, "sqlstate", None) == "23514", message
            assert message in str(caught.value.orig), str(caught.value.orig)
        s.expire_all()
        assert s.get(ProductVariant, va).product_id == pa
        assert s.get(Product, pa).product_type == "goods"
    finally:
        s.close()


def test_not_found_codes_for_foreign_nested_ids_under_own_product(db_engine) -> None:
    (factory, _org_a, _org_b, ca, _cb, _cat_a, _cat_b, _attr_a, pa, _pb, _va) = _seed(db_engine)
    s = factory()
    try:
        with pytest.raises(VariantNotFoundError):
            variants.handle_set_variant_active(
                s, ca, product_id=pa, variant_id=uuid7(), active=False
            )
        s.rollback()
        with pytest.raises(AttributeNotFoundError):
            attributes.handle_set_attribute_active(s, ca, attribute_id=uuid7(), active=False)
        s.rollback()
        with pytest.raises(CategoryNotFoundError):
            categories.handle_set_category_active(s, ca, category_id=uuid7(), active=False)
        s.rollback()
    finally:
        s.close()
