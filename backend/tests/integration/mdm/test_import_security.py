# P2.5 security: tenant isolation, protected fields, file attacks, authz.
#
# P25-32: the seed context must hold mdm:units.manage because _seed creates a
# unit through the normal handler. Without it every test failed at seed.
# P25-31 regression: an actor holding ALL import capabilities but NOT the target
# entity's create capability is denied at BOTH preview and execution, and no
# master data is created. An import is never a privilege-escalation path.
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError, ProgrammingError

from pyrb.modules.iam import AuthorizationDeniedError
from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.mdm.application import import_adapters as adapters
from pyrb.modules.mdm.application import import_permissions as perms
from pyrb.modules.mdm.application import import_queries as queries
from pyrb.modules.mdm.application import product_permissions as product_perms
from pyrb.modules.mdm.application import uom_permissions as uom_perms
from pyrb.modules.mdm.application.commands import imports, units
from pyrb.modules.mdm.application.import_errors import (
    ImportFileInvalidError,
    ImportHeaderInvalidError,
    ImportJobNotFoundError,
)
from pyrb.modules.mdm.application.import_registry import ENTITY_TYPES
from pyrb.modules.mdm.infrastructure.import_models import ImportRow
from pyrb.modules.mdm.infrastructure.uom_models import UnitOfMeasure
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.db import create_session_factory
from pyrb.platform.errors import integrity_constraint_name
from pyrb.platform.ids import uuid7

pytestmark = [pytest.mark.db, pytest.mark.security]
ALL = (
    frozenset(code for code, _ in perms.PERMISSIONS)
    | frozenset(code for code, _ in product_perms.PERMISSIONS)
    | frozenset(code for code, _ in uom_perms.PERMISSIONS)
)
UNIT_CSV = b"code,name,dimension_code,factor_to_canonical\nSEER,Seer,mass,1\n"


@dataclass(frozen=True)
class Seed:
    """Named fields avoid unused-tuple-unpack lint and make each test explicit."""

    factory: Any
    org_a: Any
    org_b: Any
    ctx_a: AuthorizationContext
    ctx_b: AuthorizationContext
    unit_a: Any
    job_a: Any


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


def _org(session, label):
    actor = User(
        id=uuid7(),
        login_identity=f"s25-{uuid7()}@example.com",
        password_hash=hash_password("s25-password"),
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
        name="Same",
        status="active",
    )
    return org.id, AuthorizationContext(user_id=actor.id, org_id=org.id, permissions=ALL)


def _seed(db_engine) -> Seed:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org_a, ctx_a = _org(session, "A")
        org_b, ctx_b = _org(session, "B")
        unit_a = units.handle_create_unit(
            session,
            ctx_a,
            code="MAUND",
            name="Maund A",
            dimension_code="mass",
            factor_to_canonical="37.32417216",
        )
        job_a = imports.handle_create_import(
            session, ctx_a, entity_type="unit", file_name="a.csv", content=UNIT_CSV
        )
        return Seed(factory, org_a, org_b, ctx_a, ctx_b, unit_a.id, job_a.id)
    finally:
        session.close()


def test_capability_map_covers_every_importable_entity() -> None:
    assert set(adapters.REQUIRED_CAPABILITY) == ENTITY_TYPES


def test_cross_tenant_job_access_denied(db_engine) -> None:
    seed = _seed(db_engine)
    session = seed.factory()
    try:
        assert queries.get_job(session, seed.job_a, seed.org_b) is None
        assert queries.list_jobs(session, seed.org_b) == []
        with pytest.raises(ImportJobNotFoundError):
            queries.list_rows(session, seed.org_b, seed.job_a)
        with pytest.raises(ImportJobNotFoundError):
            imports.handle_preview_import(session, seed.ctx_b, job_id=seed.job_a)
        session.rollback()
        with pytest.raises(ImportJobNotFoundError):
            imports.handle_execute_import(session, seed.ctx_b, job_id=seed.job_a)
        session.rollback()
    finally:
        session.close()


def test_cross_tenant_reference_is_unresolved_not_leaked(db_engine) -> None:
    seed = _seed(db_engine)
    session = seed.factory()
    try:
        content = b"product_code,unit_code\nRICE,MAUND\n"
        job = imports.handle_create_import(
            session,
            seed.ctx_b,
            entity_type="product_unit",
            file_name="b.csv",
            content=content,
        )
        previewed = imports.handle_preview_import(session, seed.ctx_b, job_id=job.id)
        assert previewed.status == "validation_failed"
        rows = session.execute(select(ImportRow).where(ImportRow.job_id == job.id)).scalars().all()
        assert rows[0].error_code == "mdm.import_row_unresolved_reference"
        assert rows[0].error_field in {"product_code", "unit_code"}
        assert str(seed.unit_a) not in (rows[0].error_detail or "")
        assert str(seed.org_a) not in (rows[0].error_detail or "")
    finally:
        session.close()


def test_protected_and_unknown_headers_rejected(db_engine) -> None:
    seed = _seed(db_engine)
    session = seed.factory()
    try:
        for header in ("organization_id", "status", "is_canonical", "created_by_id", "id"):
            content = (
                b"code,name,dimension_code,factor_to_canonical,"
                + header.encode()
                + b"\nX,X,mass,1,"
                + str(seed.org_b).encode()
                + b"\n"
            )
            with pytest.raises(ImportHeaderInvalidError):
                imports.handle_create_import(
                    session,
                    seed.ctx_a,
                    entity_type="unit",
                    file_name="x.csv",
                    content=content,
                )
            session.rollback()
    finally:
        session.close()


def test_malicious_file_names_and_payloads_rejected(db_engine) -> None:
    seed = _seed(db_engine)
    session = seed.factory()
    try:
        with pytest.raises(ImportFileInvalidError):
            imports.handle_create_import(
                session,
                seed.ctx_a,
                entity_type="unit",
                file_name="../../etc/passwd;rm.csv",
                content=b"code,name,dimension_code,factor_to_canonical\nX,X,mass,1\n",
            )
        session.rollback()
        with pytest.raises(ImportFileInvalidError):
            imports.handle_create_import(
                session,
                seed.ctx_a,
                entity_type="unit",
                file_name="x.csv",
                content=b"code,name\n\x00,mass\n",
            )
        session.rollback()
    finally:
        session.close()


def test_read_only_actor_cannot_upload_or_execute(db_engine) -> None:
    seed = _seed(db_engine)
    session = seed.factory()
    try:
        reader = AuthorizationContext(
            user_id=seed.ctx_a.user_id,
            org_id=seed.org_a,
            permissions=frozenset({perms.IMPORTS_READ}),
        )
        with pytest.raises(AuthorizationDeniedError):
            imports.handle_create_import(
                session, reader, entity_type="unit", file_name="r.csv", content=UNIT_CSV
            )
        session.rollback()
        with pytest.raises(AuthorizationDeniedError):
            imports.handle_execute_import(session, reader, job_id=seed.job_a)
        session.rollback()
    finally:
        session.close()


def test_import_cannot_escalate_entity_privileges(db_engine) -> None:
    """P25-31: ALL import capabilities WITHOUT mdm:units.manage is insufficient.

    Preview and execution must agree: both deny, and no unit is created. Before
    this guard, preview reported preview_ready and execution failed every row,
    which is the weak-preview path the specification forbids.
    """
    seed = _seed(db_engine)
    session = seed.factory()
    try:
        importer_only = AuthorizationContext(
            user_id=seed.ctx_a.user_id,
            org_id=seed.org_a,
            permissions=frozenset(code for code, _ in perms.PERMISSIONS),
        )
        job = imports.handle_create_import(
            session,
            importer_only,
            entity_type="unit",
            file_name="esc.csv",
            content=b"code,name,dimension_code,factor_to_canonical\nESCALATE,E,mass,1\n",
        )
        with pytest.raises(AuthorizationDeniedError):
            imports.handle_preview_import(session, importer_only, job_id=job.id)
        session.rollback()
        with pytest.raises(AuthorizationDeniedError):
            imports.handle_execute_import(session, importer_only, job_id=job.id)
        session.rollback()
        assert (
            session.execute(
                select(func.count())
                .select_from(UnitOfMeasure)
                .where(
                    UnitOfMeasure.organization_id == seed.org_a,
                    UnitOfMeasure.code == "ESCALATE",
                )
            ).scalar_one()
            == 0
        )
    finally:
        session.close()


def test_cross_tenant_row_insert_rejected_by_composite_fk(db_engine) -> None:
    """Composite-FK proof via INSERT with the EXACT constraint name.

    P25-34 (repeat of the P22-15 / P24 class): the first version inserted
    row_number=1, which the seeded job ALREADY owns. A unique index is enforced
    during the heap insert, while foreign-key RI triggers run AFTER INSERT ROW,
    so uq_import_row_job_number fired first and the composite FK was never
    reached. The test was proving the wrong mechanism.

    An UNUSED row number isolates the FK: status is valid, the number is
    positive, payload is nullable, and organization B exists. The only violated
    invariant is the foreign (organization_id, job_id) pair.
    """
    seed = _seed(db_engine)
    session = seed.factory()
    try:
        stmt = text(
            "INSERT INTO mdm.import_row "
            "(id, organization_id, job_id, row_number, natural_key, status) "
            "VALUES (:id, :org, :job, :row_number, 'X', 'pending')"
        )
        with pytest.raises((IntegrityError, ProgrammingError)) as caught:
            session.execute(
                stmt,
                {
                    "id": uuid7(),
                    "org": seed.org_b,
                    "job": seed.job_a,
                    "row_number": 999,
                },
            )
            session.flush()
        name = integrity_constraint_name(caught.value)
        session.rollback()
        assert name == "fk_import_row_job_org", (name, str(caught.value.orig))
    finally:
        session.close()
