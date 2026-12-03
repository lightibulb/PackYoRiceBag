# Database engine and session behavior on real PostgreSQL.
# Marker db.

from __future__ import annotations

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from pyrb.platform.db import check_database, create_session_factory


@pytest.mark.db
def test_select_one(db_engine: Engine) -> None:
    with db_engine.connect() as connection:
        assert connection.execute(text("SELECT 1")).scalar_one() == 1


@pytest.mark.db
def test_check_database_passes(db_engine: Engine) -> None:
    check_database(db_engine)


@pytest.mark.db
def test_isolation_is_read_committed(db_engine: Engine) -> None:
    with db_engine.connect() as connection:
        value = connection.execute(text("SHOW transaction_isolation")).scalar_one()
        assert value == "read committed"


@pytest.mark.db
def test_statement_timeout_applied(db_engine: Engine) -> None:
    with db_engine.connect() as connection:
        value = connection.execute(text("SHOW statement_timeout")).scalar_one()
        assert value == "30s"


@pytest.mark.db
def test_session_lifecycle(db_engine: Engine) -> None:
    factory = create_session_factory(db_engine)
    session: Session = factory()
    try:
        assert session.execute(text("SELECT 1")).scalar_one() == 1
    finally:
        session.close()
