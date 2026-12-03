"""Engine construction and connectivity verification (P0.3 D2, D9, D11).

Sync SQLAlchemy 2.0 only (ADR-002 / ADR-011). READ COMMITTED is set explicitly.
"""

from __future__ import annotations

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from pyrb.config import DatabaseSettings
from pyrb.platform.errors import InfrastructureError

READ_COMMITTED = "READ COMMITTED"


def create_database_engine(settings: DatabaseSettings) -> Engine:
    """Build the engine. Opens NO connection, so app startup does not require PostgreSQL."""
    options = (
        f"-c statement_timeout={settings.statement_timeout_ms} "
        f"-c idle_in_transaction_session_timeout="
        f"{settings.idle_in_transaction_session_timeout_ms}"
    )
    return create_engine(
        settings.url,
        pool_size=settings.pool_size,
        max_overflow=settings.max_overflow,
        pool_timeout=settings.pool_timeout_seconds,
        pool_recycle=settings.pool_recycle_seconds,
        pool_pre_ping=True,
        echo=settings.echo,
        isolation_level=READ_COMMITTED,
        connect_args={"application_name": "pyrb", "options": options},
    )


def check_database(engine: Engine) -> None:
    """Minimal connectivity proof used by /readyz.

    Raises InfrastructureError with a client-safe detail; the cause chain stays in server logs.
    """
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise InfrastructureError("Database connectivity check failed.") from exc


def database_major_version(engine: Engine) -> int:
    """Return the server major version, e.g. 17. Used by the DB-001 pin test."""
    with engine.connect() as connection:
        value: str = connection.execute(text("SHOW server_version_num")).scalar_one()
    return int(value) // 10000
