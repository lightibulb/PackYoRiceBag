"""Session factory and request-scoped session dependency (P0.3 D11)."""

from __future__ import annotations

from collections.abc import Iterator

from fastapi import Request
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """autoflush=False and expire_on_commit=False are mandated by P0.3 D11."""
    return sessionmaker(
        bind=engine,
        class_=Session,
        expire_on_commit=False,
        autoflush=False,
    )


def session_dependency(request: Request) -> Iterator[Session]:
    """Yield a request-scoped Session and always close it.

    Deliberately does NOT commit. P0.1 rule 22 / P0.2 D4 make the command handler the
    only committer in a chain. No command handlers exist in P1.1.
    """
    factory: sessionmaker[Session] = request.app.state.session_factory
    session = factory()
    try:
        yield session
    finally:
        session.close()
