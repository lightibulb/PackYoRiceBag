# P2R-F3 / F2 regression: reference policy and preview/execution agreement.
#
# The subtle design point is proved explicitly: reference resolution requires an
# ACTIVE record, while the identity probe used for already_exists is deliberately
# status-agnostic. Collapsing them would make preview say "new" while execution
# said "already exists".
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
from pyrb.modules.mdm.application.commands import categories, imports, products, units
from pyrb.modules.mdm.application.import_errors import ImportStateError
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


def _ctx(session, label):
    actor = User(
        id=uuid7(),
        login_identity=f"rp25-{uuid7()}@example.com",
        password_hash=hash_password("rp25-password"),
        display_name=label,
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
        name=label,
        status="active",
    )
    return org.id, AuthorizationContext(user_id=actor.id, org_id=org.id, permissions=ALL)


def _seed(db_engine) -> Seed:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org_id, ctx = _ctx(session, "RP25")
        return Seed(factory, org_id, ctx)
    finally:
        session.close()


def _preview(session, ctx, entity_type, content):
    job = imports.handle_create_import(
        session, ctx, entity_type=entity_type, file_name="r.csv", content=content
    )
    return job, imports.handle_preview_import(session, ctx, job_id=job.id)


def _rows(session, job_id):
    return (
        session.execute(
            select(ImportRow).where(ImportRow.job_id == job_id).order_by(ImportRow.row_number)
        )
        .scalars()
        .all()
    )


def test_active_category_reference_is_accepted(db_engine) -> None:
    seed = _seed(db_engine)
    session = seed.factory()
    try:
        categories.handle_create_category(session, seed.ctx, code="CATA", name="Cat A")
        _job, ready = _preview(
            session,
            seed.ctx,
            "product",
            b"code,name,product_type,category_code\nP1,P1,goods,CATA\n",
        )
        assert ready.status == "preview_ready"
        assert ready.blocked_count == 0
    finally:
        session.close()


def test_inactive_category_reference_is_rejected_at_preview(db_engine) -> None:
    seed = _seed(db_engine)
    session = seed.factory()
    try:
        cat = categories.handle_create_category(session, seed.ctx, code="CATI", name="Cat I")
        categories.handle_set_category_active(session, seed.ctx, category_id=cat.id, active=False)
        job, blocked = _preview(
            session,
            seed.ctx,
            "product",
            b"code,name,product_type,category_code\nP2,P2,goods,CATI\n",
        )
        assert blocked.status == "validation_failed"
        row = _rows(session, job.id)[0]
        assert row.status == "blocked"
        assert row.error_code == "mdm.import_row_unresolved_reference"
        assert row.error_field == "category_code"
    finally:
        session.close()


def test_inactive_product_and_unit_references_are_rejected(db_engine) -> None:
    seed = _seed(db_engine)
    session = seed.factory()
    try:
        provisioned = units.handle_provision_standard_units(session, seed.ctx)
        by_code = {u.code: u for u in provisioned}
        product = products.handle_create_product(
            session, seed.ctx, code="PINACT", name="P Inact", product_type="goods"
        )[0]
        products.handle_set_product_active(session, seed.ctx, product_id=product.id, active=False)
        _job, blocked_product = _preview(
            session,
            seed.ctx,
            "product_unit",
            b"product_code,unit_code\nPINACT,KG\n",
        )
        assert blocked_product.status == "validation_failed"

        units.handle_set_unit_active(session, seed.ctx, unit_id=by_code["G"].id, active=False)
        _job2, blocked_unit = _preview(
            session,
            seed.ctx,
            "product_unit",
            b"product_code,unit_code\nPINACT,G\n",
        )
        assert blocked_unit.status == "validation_failed"
    finally:
        session.close()


def test_missing_and_cross_organization_references_are_rejected(db_engine) -> None:
    seed = _seed(db_engine)
    session = seed.factory()
    try:
        _job, missing = _preview(
            session,
            seed.ctx,
            "product",
            b"code,name,product_type,category_code\nP3,P3,goods,NOSUCH\n",
        )
        assert missing.status == "validation_failed"

        other_org, other_ctx = _ctx(session, "Other")
        categories.handle_create_category(session, other_ctx, code="FOREIGN", name="Foreign")
        job, cross = _preview(
            session,
            seed.ctx,
            "product",
            b"code,name,product_type,category_code\nP4,P4,goods,FOREIGN\n",
        )
        assert cross.status == "validation_failed"
        row = _rows(session, job.id)[0]
        assert row.error_code == "mdm.import_row_unresolved_reference"
        assert str(other_org) not in (row.error_detail or "")
    finally:
        session.close()


def test_same_file_parent_then_child_is_accepted(db_engine) -> None:
    seed = _seed(db_engine)
    session = seed.factory()
    try:
        _job, ready = _preview(
            session,
            seed.ctx,
            "product_category",
            b"code,name,parent_code\nPAR,Parent,\nCHI,Child,PAR\n",
        )
        assert ready.status == "preview_ready"
        assert ready.blocked_count == 0
    finally:
        session.close()


def test_inactive_code_still_classifies_as_already_exists(db_engine) -> None:
    """Identity probe is status-agnostic ON PURPOSE.

    uq_product_category_org_code covers the code regardless of status, so an
    inactive category with the same code is an EXISTING record, not a new one.
    Using the active-only lookup here would report 'new' at preview and then
    conflict at execution.
    """
    seed = _seed(db_engine)
    session = seed.factory()
    try:
        cat = categories.handle_create_category(session, seed.ctx, code="CATX", name="Cat X")
        categories.handle_set_category_active(session, seed.ctx, category_id=cat.id, active=False)
        job, ready = _preview(
            session,
            seed.ctx,
            "product_category",
            b"code,name,parent_code\nCATX,Cat X again,\n",
        )
        assert ready.status == "preview_ready"
        assert ready.exists_count == 1
        row = _rows(session, job.id)[0]
        assert row.status == "already_exists"
        assert row.entity_id == cat.id
    finally:
        session.close()


@pytest.mark.parametrize(
    "csv_bytes",
    [
        b"code,name,dimension_code,factor_to_canonical\nU1,U1,mass,0\n",
        b"code,name,dimension_code,factor_to_canonical\nU2,U2,mass,-1\n",
        b"code,name,dimension_code,factor_to_canonical\nU3,U3,weight,1\n",
        b"code,name,dimension_code,factor_to_canonical\nKG,Kilogram,mass,2\n",
        b"code,name,dimension_code,factor_to_canonical\nbad code,U5,mass,1\n",
    ],
)
def test_preview_and_execution_agree_on_invalid_domain_values(db_engine, csv_bytes) -> None:
    """F2 agreement: what preview blocks, approval/execution also refuses."""
    seed = _seed(db_engine)
    session = seed.factory()
    try:
        job, previewed = _preview(session, seed.ctx, "unit", csv_bytes)
        assert previewed.status == "validation_failed"
        assert previewed.blocked_count == 1
        with pytest.raises(ImportStateError):
            imports.handle_approve_import(session, seed.ctx, job_id=job.id)
        session.rollback()
        with pytest.raises(ImportStateError):
            imports.handle_execute_import(session, seed.ctx, job_id=job.id)
        session.rollback()
    finally:
        session.close()
