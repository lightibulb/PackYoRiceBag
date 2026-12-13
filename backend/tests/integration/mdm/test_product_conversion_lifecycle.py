# P2.3 packaging conversions: product-scoped, immutable factor, active-pair
# uniqueness, history via deactivation. Real PostgreSQL.
from __future__ import annotations

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, ProgrammingError

from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.mdm.application import product_permissions as product_perms
from pyrb.modules.mdm.application import uom_permissions as perms
from pyrb.modules.mdm.application.commands import product_conversions, products, units
from pyrb.modules.mdm.application.uom_errors import (
    ProductConversionConflictError,
    ProductConversionInvalidError,
)
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = pytest.mark.db
ALL = frozenset(code for code, _ in perms.PERMISSIONS) | frozenset(
    code for code, _ in product_perms.PERMISSIONS
)


def _seed(db_engine):
    factory = create_session_factory(db_engine)
    s = factory()
    try:
        org = Organization(id=uuid7(), code=f"pc23-{uuid7()}", name="PC", status="active")
        s.add(org)
        s.commit()
        actor = User(
            id=uuid7(),
            login_identity=f"pc23-{uuid7()}@example.com",
            password_hash=hash_password("pc23-password"),
            display_name="PC",
            is_active=True,
        )
        s.add(actor)
        s.commit()
        ctx = AuthorizationContext(user_id=actor.id, org_id=org.id, permissions=ALL)
        created = units.handle_provision_standard_units(s, ctx)
        by_code = {u.code: u for u in created}
        bag = units.handle_create_unit(
            s,
            ctx,
            code="BAG",
            name="Bag (count)",
            dimension_code="count",
            factor_to_canonical="1",
        )
        p1 = products.handle_create_product(
            s, ctx, code="RICE-A", name="Rice A", product_type="goods"
        )[0]
        p2 = products.handle_create_product(
            s, ctx, code="RICE-B", name="Rice B", product_type="goods"
        )[0]
        return factory, org.id, ctx, p1.id, p2.id, bag.id, by_code["KG"].id
    finally:
        s.close()


def test_packaging_is_product_scoped_and_immutable(db_engine) -> None:
    factory, _org_id, ctx, p1, p2, bag, kg = _seed(db_engine)
    s = factory()
    try:
        a = product_conversions.handle_create_product_conversion(
            s,
            ctx,
            product_id=p1,
            from_unit_id=bag,
            to_unit_id=kg,
            factor="50",
        )
        assert str(a.factor).startswith("50")
        # Same pair on ANOTHER product is independent.
        b = product_conversions.handle_create_product_conversion(
            s,
            ctx,
            product_id=p2,
            from_unit_id=bag,
            to_unit_id=kg,
            factor="25",
        )
        assert b.id != a.id
        with pytest.raises(ProductConversionConflictError):
            product_conversions.handle_create_product_conversion(
                s,
                ctx,
                product_id=p1,
                from_unit_id=bag,
                to_unit_id=kg,
                factor="40",
            )
        with pytest.raises(ProductConversionInvalidError):
            product_conversions.handle_create_product_conversion(
                s,
                ctx,
                product_id=p1,
                from_unit_id=bag,
                to_unit_id=bag,
                factor="1",
            )
        s.rollback()
        with pytest.raises((IntegrityError, ProgrammingError)) as caught:
            s.execute(
                text("UPDATE mdm.product_unit_conversion SET factor = 40 WHERE id = :i"),
                {"i": a.id},
            )
            s.flush()
        s.rollback()
        assert getattr(caught.value.orig, "sqlstate", None) == "23514"
    finally:
        s.close()


def test_supersede_via_deactivation_preserves_history(db_engine) -> None:
    factory, _org_id, ctx, p1, _p2, bag, kg = _seed(db_engine)
    s = factory()
    try:
        old = product_conversions.handle_create_product_conversion(
            s,
            ctx,
            product_id=p1,
            from_unit_id=bag,
            to_unit_id=kg,
            factor="50",
        )
        product_conversions.handle_set_product_conversion_active(
            s, ctx, product_id=p1, conversion_id=old.id, active=False
        )
        new = product_conversions.handle_create_product_conversion(
            s,
            ctx,
            product_id=p1,
            from_unit_id=bag,
            to_unit_id=kg,
            factor="25",
        )
        assert new.id != old.id
        # Reactivating the OLD row conflicts with the active pair (partial unique).
        with pytest.raises(ProductConversionConflictError):
            product_conversions.handle_set_product_conversion_active(
                s, ctx, product_id=p1, conversion_id=old.id, active=True
            )
        s.rollback()
        rows = s.execute(
            text("SELECT count(*) FROM mdm.product_unit_conversion WHERE product_id = :p"),
            {"p": p1},
        ).scalar_one()
        assert rows == 2  # history preserved
    finally:
        s.close()
