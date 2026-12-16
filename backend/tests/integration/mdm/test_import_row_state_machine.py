# P2R-F9 regression: ImportRow transitions enforced by the DATABASE.
#
# Every case uses direct SQL, not application methods, so the proof is about the
# trigger rather than about application discipline. Row numbers start at 900 so
# they cannot collide with the seeded row 1 (the P25-34 lesson: a unique index
# fires during the heap insert, before FK/trigger checks, and would mask the
# mechanism under test).
from __future__ import annotations

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, ProgrammingError

from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.mdm.application import import_permissions as perms
from pyrb.modules.mdm.application import product_permissions as product_perms
from pyrb.modules.mdm.application import uom_permissions as uom_perms
from pyrb.modules.mdm.application.commands import imports
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = pytest.mark.db
ALL = (
    frozenset(code for code, _ in perms.PERMISSIONS)
    | frozenset(code for code, _ in product_perms.PERMISSIONS)
    | frozenset(code for code, _ in uom_perms.PERMISSIONS)
)
UNIT_CSV = b"code,name,dimension_code,factor_to_canonical\nSEEDED,Seeded,mass,1\n"

_INSERT_ROW = text(
    "INSERT INTO mdm.import_row "
    "(id, organization_id, job_id, row_number, natural_key, status, "
    " entity_id, error_code) "
    "VALUES (:id, :org, :job, :n, 'K', :status, :entity, :err)"
)
_SET_STATUS = text("UPDATE mdm.import_row SET status = :to WHERE id = :id")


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


def _seed(db_engine):
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        actor = User(
            id=uuid7(),
            login_identity=f"sm25-{uuid7()}@example.com",
            password_hash=hash_password("sm25-password"),
            display_name="SM25",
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
            name="SM25",
            status="active",
        )
        ctx = AuthorizationContext(user_id=actor.id, org_id=org.id, permissions=ALL)
        job = imports.handle_create_import(
            session, ctx, entity_type="unit", file_name="sm.csv", content=UNIT_CSV
        )
        return factory, org.id, job.id, ctx
    finally:
        session.close()


def _make_row(session, org_id, job_id, number, status):
    """Insert a row directly in a chosen state, satisfying the status CHECKs."""
    row_id = uuid7()
    session.execute(
        _INSERT_ROW,
        {
            "id": row_id,
            "org": org_id,
            "job": job_id,
            "n": number,
            "status": status,
            "entity": uuid7() if status == "created" else None,
            "err": "mdm.test_seed" if status in ("blocked", "failed") else None,
        },
    )
    session.commit()
    return row_id


@pytest.mark.parametrize(
    ("start", "target"),
    [
        ("created", "pending"),
        ("created", "failed"),
        ("created", "already_exists"),
        ("blocked", "pending"),
        ("blocked", "created"),
        ("blocked", "failed"),
        ("already_exists", "created"),
        ("already_exists", "pending"),
        ("already_exists", "failed"),
        ("failed", "blocked"),
        ("failed", "pending"),
    ],
)
def test_illegal_transitions_rejected_by_database(db_engine, start, target) -> None:
    factory, org_id, job_id, _ctx = _seed(db_engine)
    session = factory()
    try:
        row_id = _make_row(session, org_id, job_id, 900, start)
        with pytest.raises((IntegrityError, ProgrammingError)) as caught:
            session.execute(_SET_STATUS, {"to": target, "id": row_id})
            session.flush()
        session.rollback()
        assert getattr(caught.value.orig, "sqlstate", None) == "23514"
        assert "mdm.import_row_transition_invalid" in str(caught.value.orig)
    finally:
        session.close()


@pytest.mark.parametrize(
    ("start", "target"),
    [
        ("pending", "blocked"),
        ("pending", "already_exists"),
        ("pending", "created"),
        ("pending", "failed"),
        ("failed", "created"),
        ("failed", "already_exists"),
    ],
)
def test_legal_transitions_still_permitted(db_engine, start, target) -> None:
    factory, org_id, job_id, _ctx = _seed(db_engine)
    session = factory()
    try:
        row_id = _make_row(session, org_id, job_id, 901, start)
        # P2R-28: the destination values are computed in Python. Reusing :to
        # both as the varchar column value AND inside a CASE comparison against
        # a text literal made PostgreSQL raise AmbiguousParameter
        # ("inconsistent types deduced for parameter $1"). A plain UPDATE with
        # one parameter per column removes the ambiguity entirely.
        entity = uuid7() if target == "created" else None
        error = "mdm.test" if target in ("blocked", "failed") else None
        session.execute(
            text(
                "UPDATE mdm.import_row "
                "SET status = :to, entity_id = :entity, error_code = :error "
                "WHERE id = :id"
            ),
            {"to": target, "entity": entity, "error": error, "id": row_id},
        )
        session.commit()
        stored = session.execute(
            text("SELECT status FROM mdm.import_row WHERE id = :id"), {"id": row_id}
        ).scalar_one()
        assert stored == target
    finally:
        session.close()


def test_status_preserving_updates_remain_permitted(db_engine) -> None:
    """Payload retention and updated_at maintenance must not be blocked."""
    factory, org_id, job_id, _ctx = _seed(db_engine)
    session = factory()
    try:
        row_id = _make_row(session, org_id, job_id, 902, "failed")
        session.execute(
            text(
                "UPDATE mdm.import_row "
                "SET payload = NULL, error_code = 'mdm.import_payload_expired' "
                "WHERE id = :id"
            ),
            {"id": row_id},
        )
        session.commit()
        cleared = session.execute(
            text("SELECT payload IS NULL FROM mdm.import_row WHERE id = :id"),
            {"id": row_id},
        ).scalar_one()
        assert cleared is True
    finally:
        session.close()


def test_identity_remains_immutable(db_engine) -> None:
    factory, org_id, job_id, _ctx = _seed(db_engine)
    session = factory()
    try:
        row_id = _make_row(session, org_id, job_id, 903, "pending")
        for stmt, params in (
            ("UPDATE mdm.import_row SET row_number = 999 WHERE id = :id", {"id": row_id}),
            ("UPDATE mdm.import_row SET job_id = :j WHERE id = :id", {"j": uuid7(), "id": row_id}),
            (
                "UPDATE mdm.import_row SET organization_id = :o WHERE id = :id",
                {"o": uuid7(), "id": row_id},
            ),
        ):
            with pytest.raises((IntegrityError, ProgrammingError)) as caught:
                session.execute(text(stmt), params)
                session.flush()
            session.rollback()
            assert "mdm.import_row_scope_immutable" in str(caught.value.orig)
    finally:
        session.close()
