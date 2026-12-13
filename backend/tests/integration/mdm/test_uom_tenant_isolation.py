# P2.3 security: cross-tenant IDOR; composite FK proof via INSERT (P22-15:
# UPDATEs are intercepted by triggers, INSERTs reach the FK); exact names.
from __future__ import annotations

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, ProgrammingError

from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.mdm.application import product_permissions as product_perms
from pyrb.modules.mdm.application import uom_permissions as perms
from pyrb.modules.mdm.application import uom_queries as queries
from pyrb.modules.mdm.application.commands import product_units, products, units
from pyrb.modules.mdm.application.uom_errors import UnitNotFoundError
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.db import create_session_factory
from pyrb.platform.errors import integrity_constraint_name
from pyrb.platform.ids import uuid7

pytestmark = [pytest.mark.db, pytest.mark.security]
ALL = frozenset(code for code, _ in perms.PERMISSIONS) | frozenset(
    code for code, _ in product_perms.PERMISSIONS
)


def _ctx(s, org_id):
    actor = User(
        id=uuid7(),
        login_identity=f"ti23-{uuid7()}@example.com",
        password_hash=hash_password("ti23-password"),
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
        a = Organization(id=uuid7(), code=f"ta23-{uuid7()}", name="Same", status="active")
        b = Organization(id=uuid7(), code=f"tb23-{uuid7()}", name="Same", status="active")
        s.add_all([a, b])
        s.commit()
        ca, cb = _ctx(s, a.id), _ctx(s, b.id)
        ua = {u.code: u for u in units.handle_provision_standard_units(s, ca)}
        ub = {u.code: u for u in units.handle_provision_standard_units(s, cb)}
        # Different commercial definitions per org (isolation of settings).
        ma = units.handle_create_unit(
            s,
            ca,
            code="MAUND",
            name="Maund A",
            dimension_code="mass",
            factor_to_canonical="37.32417216",
        )
        mb = units.handle_create_unit(
            s,
            cb,
            code="MAUND",
            name="Maund B",
            dimension_code="mass",
            factor_to_canonical="40",
        )
        pa = products.handle_create_product(s, ca, code="RICE", name="Rice", product_type="goods")[
            0
        ]
        pb = products.handle_create_product(s, cb, code="RICE", name="Rice", product_type="goods")[
            0
        ]
        aa = product_units.handle_assign_product_unit(s, ca, product_id=pa.id, unit_id=ua["KG"].id)
        return factory, a.id, b.id, ca, cb, ua, ub, ma.id, mb.id, pa.id, pb.id, aa.id
    finally:
        s.close()


def test_org_specific_definitions_do_not_leak(db_engine) -> None:
    (factory, org_a, org_b, _ca, cb, ua, ub, ma, mb, _pa, pb, _aa) = _seed(db_engine)
    s = factory()
    try:
        va = queries.convert_quantity(
            s, org_a, source_unit_id=ma, target_unit_id=ua["KG"].id, quantity="1"
        )
        vb = queries.convert_quantity(
            s, org_b, source_unit_id=mb, target_unit_id=ub["KG"].id, quantity="1"
        )
        assert str(va.result).startswith("37.32417216")
        assert str(vb.result).startswith("40")
        assert queries.get_unit(s, ma, org_b) is None
        with pytest.raises(UnitNotFoundError):
            queries.convert_quantity(
                s, org_b, source_unit_id=ma, target_unit_id=ub["KG"].id, quantity="1"
            )
        with pytest.raises(UnitNotFoundError):
            units.handle_update_unit(s, cb, unit_id=ma, changes={"name": "Hacked"})
        s.rollback()
        with pytest.raises(UnitNotFoundError):
            units.handle_set_unit_active(s, cb, unit_id=ua["G"].id, active=False)
        s.rollback()
        with pytest.raises(UnitNotFoundError):
            product_units.handle_assign_product_unit(s, cb, product_id=pb, unit_id=ua["KG"].id)
        s.rollback()
    finally:
        s.close()


def test_cross_tenant_fks_rejected_by_insert_exact_names(db_engine) -> None:
    (factory, _org_a, org_b, _ca, cb, ua, ub, ma, _mb, pa, pb, _aa) = _seed(db_engine)
    s = factory()
    try:
        actor = cb.user_id
        cases = (
            (
                "INSERT INTO mdm.product_unit "
                "(id, organization_id, product_id, unit_id, created_by_id, updated_by_id) "
                "VALUES (:id, :org, :product, :unit, :actor, :actor)",
                {"id": uuid7(), "org": org_b, "product": pb, "unit": ua["KG"].id, "actor": actor},
                "fk_product_unit_unit_org",
            ),
            (
                "INSERT INTO mdm.product_unit "
                "(id, organization_id, product_id, unit_id, created_by_id, updated_by_id) "
                "VALUES (:id, :org, :product, :unit, :actor, :actor)",
                {"id": uuid7(), "org": org_b, "product": pa, "unit": ub["KG"].id, "actor": actor},
                "fk_product_unit_product_org",
            ),
            (
                "INSERT INTO mdm.product_unit_conversion "
                "(id, organization_id, product_id, from_unit_id, to_unit_id, factor, "
                " created_by_id, updated_by_id) "
                "VALUES (:id, :org, :product, :from_u, :to_u, 50, :actor, :actor)",
                {
                    "id": uuid7(),
                    "org": org_b,
                    "product": pb,
                    "from_u": ma,
                    "to_u": ub["KG"].id,
                    "actor": actor,
                },
                "fk_product_unit_conversion_from_org",
            ),
        )
        for stmt, params, constraint in cases:
            with pytest.raises((IntegrityError, ProgrammingError)) as caught:
                s.execute(text(stmt), params)
                s.flush()
            name = integrity_constraint_name(caught.value)
            s.rollback()
            assert name == constraint, (constraint, name, str(caught.value.orig))
    finally:
        s.close()
