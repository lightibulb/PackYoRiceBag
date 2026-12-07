"""Batch D3: append-only proven against a NON-SUPERUSER runtime role.

Two independent guarantees are asserted separately:

1. PRIVILEGES: with only SELECT/INSERT, UPDATE/DELETE/TRUNCATE/ALTER
   are denied with SQLSTATE 42501 (insufficient privilege).
2. TRIGGERS: even when those privileges are granted, the immutability
   and no-truncate triggers still reject the operation.

Requires a superuser CI connection to create the probe role.
The application runtime role itself remains a Batch J concern.
"""

from __future__ import annotations

import uuid

import pytest
import sqlalchemy as sa
from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.sql.elements import TextClause

from pyrb.platform.audit import catalogue
from pyrb.platform.audit.context import AuditActor, AuditEventSpec
from pyrb.platform.audit.service import AuditRecorder
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7


def _sqlstate(exc: DBAPIError) -> str | None:
    return getattr(exc.orig, "sqlstate", None)


def _seed_event(engine: Engine) -> uuid.UUID:
    factory = create_session_factory(engine)
    session = factory()
    try:
        event = AuditRecorder(session).record(
            AuditEventSpec(
                action=catalogue.IAM_ROLE_GRANTED,
                category=catalogue.CATEGORY_ACCESS_CONTROL,
                outcome=catalogue.OUTCOME_SUCCESS,
                actor=AuditActor(type=catalogue.ACTOR_ANONYMOUS),
            )
        )
        session.commit()
        return event.id
    finally:
        session.close()


def _run_as(engine: Engine, role: str, stmt: TextClause | str) -> None:
    """Execute a statement after switching to the probe role.

    The role name is generated from uuid7().hex and is not user
    input. PostgreSQL does not accept bind parameters for SET ROLE
    or DDL identifiers, so those necessarily use string
    construction. Data-manipulation statements use bind params.
    """
    with engine.connect() as conn:
        conn.execute(text(f'SET ROLE "{role}"'))
        if isinstance(stmt, str):
            conn.execute(text(stmt))
        else:
            conn.execute(stmt)
        conn.commit()


_INSERT_SQL = (
    "INSERT INTO audit.event "
    "(id, occurred_at, persisted_at, actor_type, "
    "category, action, outcome, severity, "
    "schema_version) "
    "VALUES "
    "(:id, now(), now(), :actor_type, "
    ":category, :action, :outcome, :severity, 1)"
)


@pytest.mark.db
def test_runtime_role_can_append_but_cannot_mutate(
    db_engine: Engine,
) -> None:
    with db_engine.connect() as conn:
        is_super = conn.execute(
            text("SELECT rolsuper FROM pg_roles WHERE rolname = current_user")
        ).scalar_one()

    if not is_super:
        pytest.fail(
            "Privilege proof requires a superuser CI "
            "connection to create a probe role. Running the "
            "application itself as superuser is a separate "
            "finding (Batch J)."
        )

    event_id = _seed_event(db_engine)
    role = f"pyrb_probe_{uuid7().hex[:12]}"

    tamper = sa.text("UPDATE audit.event SET action = 'tampered' WHERE id = :eid").bindparams(
        eid=event_id
    )

    delete_event = sa.text("DELETE FROM audit.event WHERE id = :eid").bindparams(eid=event_id)

    with db_engine.connect() as conn:
        conn.execute(text(f'CREATE ROLE "{role}" NOSUPERUSER NOLOGIN NOCREATEDB'))
        conn.execute(text(f'GRANT USAGE ON SCHEMA audit TO "{role}"'))
        conn.execute(text(f'GRANT SELECT, INSERT ON audit.event TO "{role}"'))
        conn.commit()

    try:
        _run_as(
            db_engine,
            role,
            "SELECT id FROM audit.event LIMIT 1",
        )

        _run_as(
            db_engine,
            role,
            sa.text(_INSERT_SQL).bindparams(
                id=uuid7(),
                actor_type=catalogue.ACTOR_ANONYMOUS,
                category=catalogue.CATEGORY_AUTH,
                action=catalogue.AUTH_LOGOUT,
                outcome=catalogue.OUTCOME_SUCCESS,
                severity=catalogue.SEVERITY_INFO,
            ),
        )

        for label, stmt in (
            ("UPDATE", tamper),
            ("DELETE", delete_event),
            ("TRUNCATE", "TRUNCATE audit.event"),
            ("ALTER", "ALTER TABLE audit.event DROP COLUMN action"),
        ):
            with pytest.raises(DBAPIError) as caught:
                _run_as(db_engine, role, stmt)
            state = _sqlstate(caught.value)
            assert state == "42501", f"expected insufficient-privilege for {label}, got {state}"

        with db_engine.connect() as conn:
            conn.execute(text(f'GRANT UPDATE, DELETE, TRUNCATE ON audit.event TO "{role}"'))
            conn.commit()

        for label, stmt in (
            ("UPDATE", tamper),
            ("DELETE", delete_event),
            ("TRUNCATE", "TRUNCATE audit.event"),
        ):
            with pytest.raises(DBAPIError) as caught:
                _run_as(db_engine, role, stmt)
            state = _sqlstate(caught.value)
            assert state == "23514", f"trigger must still block {label}, got {state}"
    finally:
        with db_engine.connect() as conn:
            conn.execute(text(f'REVOKE ALL ON audit.event FROM "{role}"'))
            conn.execute(text(f'REVOKE USAGE ON SCHEMA audit FROM "{role}"'))
            conn.execute(text(f'DROP OWNED BY "{role}"'))
            conn.execute(text(f'DROP ROLE "{role}"'))
            conn.commit()
