# P2R-F7 regression: duplicate natural keys are knowable at PREVIEW time.
# Entity-specific keys, normalized before comparison; the later row is blocked
# and names the first row that declared the key.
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
HEADER = b"code,name,dimension_code,factor_to_canonical\n"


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


def _seed(db_engine) -> Seed:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        actor = User(
            id=uuid7(),
            login_identity=f"dk25-{uuid7()}@example.com",
            password_hash=hash_password("dk25-password"),
            display_name="DK25",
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
            name="DK25",
            status="active",
        )
        ctx = AuthorizationContext(user_id=actor.id, org_id=org.id, permissions=ALL)
        return Seed(factory, org.id, ctx)
    finally:
        session.close()


def _preview(session, ctx, entity_type, content):
    job = imports.handle_create_import(
        session, ctx, entity_type=entity_type, file_name="d.csv", content=content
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


@pytest.mark.parametrize(
    "second_code",
    ["SEER", "seer", "  SEER  ", "SeEr"],
)
def test_duplicate_after_normalization_is_blocked_and_names_first_row(
    db_engine, second_code
) -> None:
    seed = _seed(db_engine)
    session = seed.factory()
    try:
        content = HEADER + b"SEER,Seer,mass,1\n" + (f"{second_code},Seer again,mass,1\n".encode())
        job, previewed = _preview(session, seed.ctx, "unit", content)
        assert previewed.status == "validation_failed"
        assert previewed.blocked_count == 1
        rows = _rows(session, job.id)
        assert rows[0].status == "pending"
        assert rows[1].status == "blocked"
        assert rows[1].error_code == "mdm.import_row_duplicate_in_file"
        assert rows[1].error_field == "code"
        assert "row 1" in (rows[1].error_detail or "")
    finally:
        session.close()


def test_multiple_duplicates_are_all_blocked(db_engine) -> None:
    seed = _seed(db_engine)
    session = seed.factory()
    try:
        content = HEADER + b"SEER,A,mass,1\nseer,B,mass,1\n SEER ,C,mass,1\n"
        job, previewed = _preview(session, seed.ctx, "unit", content)
        assert previewed.blocked_count == 2
        rows = _rows(session, job.id)
        assert [r.status for r in rows] == ["pending", "blocked", "blocked"]
        assert all("row 1" in (r.error_detail or "") for r in rows[1:])
    finally:
        session.close()


def test_duplicate_against_existing_database_entity_is_distinguished(db_engine) -> None:
    """Row 1 already exists in the DB; row 2 duplicates row 1 IN THE FILE."""
    seed = _seed(db_engine)
    session = seed.factory()
    try:
        units.handle_create_unit(
            session,
            seed.ctx,
            code="SEER",
            name="Seer",
            dimension_code="mass",
            factor_to_canonical="1",
        )
        content = HEADER + b"SEER,A,mass,1\nSEER,B,mass,1\n"
        job, previewed = _preview(session, seed.ctx, "unit", content)
        assert previewed.exists_count == 1
        assert previewed.blocked_count == 1
        rows = _rows(session, job.id)
        assert rows[0].status == "already_exists"
        assert rows[1].status == "blocked"
        assert rows[1].error_code == "mdm.import_row_duplicate_in_file"
    finally:
        session.close()


def test_same_code_in_different_entity_types_is_not_a_duplicate(db_engine) -> None:
    seed = _seed(db_engine)
    session = seed.factory()
    try:
        _u, unit_ready = _preview(session, seed.ctx, "unit", HEADER + b"SHARED,Shared,mass,1\n")
        _p, product_ready = _preview(
            session,
            seed.ctx,
            "product",
            b"code,name,product_type\nSHARED,Shared,goods\n",
        )
        assert unit_ready.status == "preview_ready"
        assert product_ready.status == "preview_ready"
    finally:
        session.close()


def test_composite_key_duplicate_and_distinct_combination(db_engine) -> None:
    seed = _seed(db_engine)
    session = seed.factory()
    try:
        units.handle_provision_standard_units(session, seed.ctx)
        products.handle_create_product(
            session, seed.ctx, code="RICE", name="Rice", product_type="goods"
        )
        content = b"product_code,unit_code\nRICE,KG\nRICE,G\nrice,kg\n"
        job, previewed = _preview(session, seed.ctx, "product_unit", content)
        assert previewed.blocked_count == 1
        rows = _rows(session, job.id)
        assert [r.status for r in rows] == ["pending", "pending", "blocked"]
        assert rows[2].error_field == "product_code"
        assert "row 1" in (rows[2].error_detail or "")
    finally:
        session.close()


def test_attribute_code_case_duplicate_is_blocked(db_engine) -> None:
    seed = _seed(db_engine)
    session = seed.factory()
    try:
        content = b"code,name,value_type\ngrade,Grade,text\nGRADE,Grade again,text\n"
        job, previewed = _preview(session, seed.ctx, "product_attribute", content)
        assert previewed.blocked_count == 1
        rows = _rows(session, job.id)
        assert rows[1].status == "blocked"
        assert rows[1].error_code == "mdm.import_row_duplicate_in_file"
    finally:
        session.close()


def test_blocked_first_declaration_does_not_poison_a_later_valid_row(db_engine) -> None:
    """Only NON-BLOCKED declarations register a key, so a valid later row that
    reuses the code of an INVALID earlier row is not falsely called a duplicate."""
    seed = _seed(db_engine)
    session = seed.factory()
    try:
        content = HEADER + b"SEER,Bad,weight,1\nSEER,Good,mass,1\n"
        job, previewed = _preview(session, seed.ctx, "unit", content)
        assert previewed.blocked_count == 1
        rows = _rows(session, job.id)
        assert rows[0].status == "blocked"
        assert rows[0].error_field == "dimension_code"
        assert rows[1].status == "pending"
    finally:
        session.close()


def test_legitimate_same_file_reference_still_resolves(db_engine) -> None:
    seed = _seed(db_engine)
    session = seed.factory()
    try:
        content = b"code,name,parent_code\nPAR,Parent,\nCHI,Child,PAR\n"
        job, previewed = _preview(session, seed.ctx, "product_category", content)
        assert previewed.status == "preview_ready"
        assert previewed.blocked_count == 0
        imports.handle_approve_import(session, seed.ctx, job_id=job.id)
        done = imports.handle_execute_import(session, seed.ctx, job_id=job.id)
        assert done.status == "completed"
        assert done.created_count == 2
    finally:
        session.close()
