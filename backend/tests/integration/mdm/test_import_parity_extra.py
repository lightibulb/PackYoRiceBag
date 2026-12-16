"""P2RES §8: preview must reject what execution rejects."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pytest
from sqlalchemy import select

from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.mdm.application import import_permissions as perms
from pyrb.modules.mdm.application import product_permissions as product_perms
from pyrb.modules.mdm.application import uom_permissions as uom_perms
from pyrb.modules.mdm.application.commands import imports, products, units
from pyrb.modules.mdm.infrastructure.import_models import ImportRow
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = pytest.mark.db
ALL = (
    frozenset(code for code, _ in perms.PERMISSIONS)
    | frozenset(code for code, _ in product_perms.PERMISSIONS)
    | frozenset(code for code, _ in uom_perms.PERMISSIONS)
)


@dataclass(frozen=True)
class Seed:
    factory: Any
    org_id: Any
    ctx: AuthorizationContext


def _uniq(p):
    return f"{p}{uuid7().hex[-16:].upper()}"


def _insert(session, model, actor_id, **provided):
    kwargs = dict(provided)
    for c in model.__table__.columns:
        if c.name in kwargs or c.nullable:
            continue
        if c.default is not None or c.server_default is not None:
            continue
        n = c.name
        if c.primary_key:
            kwargs[n] = uuid7()
        elif n.endswith("_by_id"):
            kwargs[n] = actor_id
        elif n == "status":
            kwargs[n] = "active"
        elif n == "code":
            kwargs[n] = _uniq("C")
        elif n == "name":
            kwargs[n] = "Auto"
        else:
            raise AssertionError(n)
    row = model(**kwargs)
    session.add(row)
    session.commit()
    return row


def _seed(db_engine) -> Seed:
    factory = create_session_factory(db_engine)
    s = factory()
    try:
        a = User(
            id=uuid7(),
            login_identity=f"px-{uuid7()}@example.com",
            password_hash=hash_password("px-password"),
            display_name="PX",
            is_active=True,
        )
        s.add(a)
        s.commit()
        org = _insert(
            s, Organization, a.id, id=uuid7(), code=_uniq("O"), name="PX", status="active"
        )
        return Seed(
            factory, org.id, AuthorizationContext(user_id=a.id, org_id=org.id, permissions=ALL)
        )
    finally:
        s.close()


def _preview(s, ctx, kind, content):
    job = imports.handle_create_import(
        s, ctx, entity_type=kind, file_name="px.csv", content=content
    )
    return job, imports.handle_preview_import(s, ctx, job_id=job.id)


def _rows(s, job_id):
    return (
        s.execute(
            select(ImportRow).where(ImportRow.job_id == job_id).order_by(ImportRow.row_number)
        )
        .scalars()
        .all()
    )


def test_identical_conversion_units_fail_preview(db_engine) -> None:
    seed = _seed(db_engine)
    s = seed.factory()
    try:
        units.handle_provision_standard_units(s, seed.ctx)
        products.handle_create_product(s, seed.ctx, code="PX1", name="PX1", product_type="goods")
        job, p = _preview(
            s,
            seed.ctx,
            "product_conversion",
            b"product_code,from_unit_code,to_unit_code,factor\nPX1,KG,kg,1\n",
        )
        assert p.status == "validation_failed"
        assert _rows(s, job.id)[0].error_code == "mdm.import_row_identical_units"
    finally:
        s.close()


def test_distinct_conversion_units_still_pass_preview(db_engine) -> None:
    seed = _seed(db_engine)
    s = seed.factory()
    try:
        units.handle_provision_standard_units(s, seed.ctx)
        products.handle_create_product(s, seed.ctx, code="PX2", name="PX2", product_type="goods")
        _j, p = _preview(
            s,
            seed.ctx,
            "product_conversion",
            b"product_code,from_unit_code,to_unit_code,factor\nPX2,KG,G,1000\n",
        )
        assert p.status == "preview_ready"
    finally:
        s.close()


def test_incompatible_product_unit_dimension_fails_preview(db_engine) -> None:
    seed = _seed(db_engine)
    s = seed.factory()
    try:
        by = {u.code: u for u in units.handle_provision_standard_units(s, seed.ctx)}
        product = products.handle_create_product(
            s, seed.ctx, code="PX3", name="PX3", product_type="goods"
        )[0]
        from pyrb.modules.mdm.application.commands import product_units

        product_units.handle_assign_product_unit(
            s, seed.ctx, product_id=product.id, unit_id=by["KG"].id
        )
        job, p = _preview(s, seed.ctx, "product_unit", b"product_code,unit_code\nPX3,PC\n")
        assert p.status == "validation_failed"
        assert _rows(s, job.id)[0].error_code == "mdm.import_row_dimension_mismatch"
    finally:
        s.close()


def test_compatible_product_unit_still_passes_preview(db_engine) -> None:
    seed = _seed(db_engine)
    s = seed.factory()
    try:
        by = {u.code: u for u in units.handle_provision_standard_units(s, seed.ctx)}
        product = products.handle_create_product(
            s, seed.ctx, code="PX4", name="PX4", product_type="goods"
        )[0]
        from pyrb.modules.mdm.application.commands import product_units

        product_units.handle_assign_product_unit(
            s, seed.ctx, product_id=product.id, unit_id=by["KG"].id
        )
        _j, p = _preview(s, seed.ctx, "product_unit", b"product_code,unit_code\nPX4,TONNE\n")
        assert p.status == "preview_ready"
    finally:
        s.close()


def test_category_self_parent_fails_preview(db_engine) -> None:
    seed = _seed(db_engine)
    s = seed.factory()
    try:
        job, p = _preview(
            s, seed.ctx, "product_category", b"code,name,parent_code\nSELF,Self,SELF\n"
        )
        assert p.status == "validation_failed"
        assert _rows(s, job.id)[0].error_code == "mdm.import_row_self_parent"
    finally:
        s.close()
