"""P2RES §10: two connections per active import is a documented requirement."""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import TimeoutError as SATimeoutError

from pyrb.modules.mdm.application.import_locks import advisory_key, import_job_lock
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = [pytest.mark.db, pytest.mark.timeout(60)]


def _url(db_engine) -> str:
    """Render the REAL URL. str(settings.database.url) may be a masked secret."""
    return db_engine.url.render_as_string(hide_password=False)


def test_one_connection_pool_fails_in_bounded_time(db_engine) -> None:
    """pool_size=1/max_overflow=0 is UNSUPPORTED for import execution.

    The work Session holds a connection after organization authorization; the
    advisory lock needs its own. The failure must be a controlled pool timeout,
    never an indefinite hang.
    """
    engine = create_engine(_url(db_engine), pool_size=1, max_overflow=0, pool_timeout=1)
    factory = create_session_factory(engine)
    session = factory()
    try:
        session.execute(text("SELECT 1"))
        with pytest.raises(SATimeoutError), import_job_lock(session, uuid7()):
            pass
    finally:
        session.close()
        engine.dispose()


def test_minimally_sufficient_pool_succeeds(db_engine) -> None:
    engine = create_engine(_url(db_engine), pool_size=2, max_overflow=0, pool_timeout=5)
    factory = create_session_factory(engine)
    session = factory()
    job_id = uuid7()
    try:
        session.execute(text("SELECT 1"))
        with import_job_lock(session, job_id) as handle:
            assert handle.backend_pid > 0
            session.commit()
        with engine.connect() as conn:
            got = conn.execute(
                text("SELECT pg_try_advisory_lock(:k)"), {"k": advisory_key(job_id)}
            ).scalar_one()
            assert got is True
            conn.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": advisory_key(job_id)})
            conn.commit()
    finally:
        session.close()
        engine.dispose()
