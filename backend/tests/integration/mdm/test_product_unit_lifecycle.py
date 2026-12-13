# P2.3 product-unit assignments: auto-base, dimension guard, base switch,
# in-use unit deactivation. Real PostgreSQL.
from __future__ import annotations

from decimal import Decimal

import pytest
from sqlalchemy import select

from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.mdm.application import product_permissions as product_perms
from pyrb.modules.mdm.application import uom_permissions as perms
from pyrb.modules.mdm.application.commands import product_units, products, units
from pyrb.modules.mdm.application.uom_errors import (
    ProductUnitInvalidError,
    UnitInUseError,
)
from pyrb.modules.mdm.infrastructure.uom_models import ProductUnit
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
        org = Organization(id=uuid7(), code=f"pu23-{uuid7()}", name="PU", status="active")
        s.add(org)
        s.commit()
        actor = User(
            id=uuid7(),
            login_identity=f"pu23-{uuid7()}@example.com",
            password_hash=hash_password("pu23-password"),
            display_name="PU",
            is_active=True,
        )
        s.add(actor)
        s.commit()
        ctx = AuthorizationContext(user_id=actor.id, org_id=org.id, permissions=ALL)
        created = units.handle_provision_standard_units(s, ctx)
        by_code = {u.code: u for u in created}
        product = products.handle_create_product(
            s, ctx, code="RICE", name="Rice", product_type="goods"
        )[0]
        return factory, org.id, ctx, product.id, by_code
    finally:
        s.close()


def test_first_assignment_auto_base_and_dimension_guard(db_engine) -> None:
    factory, _org_id, ctx, pid, by_code = _seed(db_engine)
    s = factory()
    try:
        kg = product_units.handle_assign_product_unit(
            s, ctx, product_id=pid, unit_id=by_code["KG"].id
        )
        assert kg.is_base is True
        again = product_units.handle_assign_product_unit(
            s, ctx, product_id=pid, unit_id=by_code["KG"].id
        )
        assert again.id == kg.id
        tonne = product_units.handle_assign_product_unit(
            s, ctx, product_id=pid, unit_id=by_code["TONNE"].id
        )
        assert tonne.is_base is False
        with pytest.raises(ProductUnitInvalidError):
            product_units.handle_assign_product_unit(
                s, ctx, product_id=pid, unit_id=by_code["PC"].id
            )
        s.rollback()
    finally:
        s.close()


def test_base_switch_keeps_exactly_one_base(db_engine) -> None:
    factory, _org_id, ctx, pid, by_code = _seed(db_engine)
    s = factory()
    try:
        kg = product_units.handle_assign_product_unit(
            s, ctx, product_id=pid, unit_id=by_code["KG"].id
        )
        tonne = product_units.handle_assign_product_unit(
            s, ctx, product_id=pid, unit_id=by_code["TONNE"].id
        )
        promoted = product_units.handle_set_base_unit(
            s, ctx, product_id=pid, assignment_id=tonne.id
        )
        assert promoted.is_base is True
        s.refresh(kg)
        assert kg.is_base is False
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
        assert [b.id for b in bases] == [tonne.id]
        with pytest.raises(ProductUnitInvalidError):
            product_units.handle_set_product_unit_active(
                s, ctx, product_id=pid, assignment_id=tonne.id, active=False
            )
        s.rollback()
        off = product_units.handle_set_product_unit_active(
            s, ctx, product_id=pid, assignment_id=kg.id, active=False
        )
        assert off.is_active is False
        on = product_units.handle_set_product_unit_active(
            s, ctx, product_id=pid, assignment_id=kg.id, active=True
        )
        assert on.is_active is True and on.is_base is False
    finally:
        s.close()


def test_unit_in_use_cannot_deactivate(db_engine) -> None:
    factory, _org_id, ctx, pid, by_code = _seed(db_engine)
    s = factory()
    try:
        product_units.handle_assign_product_unit(
            s, ctx, product_id=pid, unit_id=by_code["TONNE"].id
        )
        with pytest.raises(UnitInUseError):
            units.handle_set_unit_active(s, ctx, unit_id=by_code["TONNE"].id, active=False)
        s.rollback()
    finally:
        s.close()


def test_maund_purchase_flow_math_via_service(db_engine) -> None:
    """Paddy: purchased in maunds, canonical kg. Explicit org fixture."""
    factory, org_id, ctx, pid, by_code = _seed(db_engine)
    s = factory()
    try:
        maund = units.handle_create_unit(
            s,
            ctx,
            code="MAUND",
            name="Maund (org definition)",
            dimension_code="mass",
            factor_to_canonical="37.32417216",
        )
        product_units.handle_assign_product_unit(s, ctx, product_id=pid, unit_id=by_code["KG"].id)
        product_units.handle_assign_product_unit(s, ctx, product_id=pid, unit_id=maund.id)
        from pyrb.modules.mdm.application.uom_queries import convert_quantity

        view = convert_quantity(
            s,
            org_id,
            source_unit_id=maund.id,
            target_unit_id=by_code["KG"].id,
            quantity="100",
        )
        assert view.result == Decimal("3732.417216")
        assert view.result_rounded is False
    finally:
        s.close()
