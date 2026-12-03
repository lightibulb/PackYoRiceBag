# Shared pytest fixtures and marker auto-assignment.
# DB-marked tests require real PostgreSQL via PYRB_TEST_DATABASE__URL.
# They fail loudly, never silently skip, per P0.4 anti-green-washing.

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from pyrb.config import (
    AppSettings,
    DatabaseSettings,
    LoggingSettings,
    SecuritySettings,
    ServerSettings,
    Settings,
    get_settings,
)

TEST_DB_ENV = "PYRB_TEST_DATABASE__URL"
DEFAULT_TEST_DB_URL = "postgresql+psycopg://pyrb:pyrb@127.0.0.1:5432/pyrb_test"


@pytest.fixture(autouse=True)
def _clear_settings_cache() -> Iterator[None]:
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _base_settings(database_url: str) -> Settings:
    return Settings(
        _env_file=None,
        app=AppSettings(environment="test", debug=False, docs_enabled=True),
        server=ServerSettings(),
        logging=LoggingSettings(level="WARNING", format="json"),
        security=SecuritySettings(),
        database=DatabaseSettings(url=database_url),
    )


@pytest.fixture
def settings() -> Settings:
    return _base_settings(DEFAULT_TEST_DB_URL)


@pytest.fixture(scope="session")
def pg_url() -> str:
    url = os.environ.get(TEST_DB_ENV)
    if not url:
        pytest.fail(
            "PostgreSQL is required for db-marked tests. "
            f"Set {TEST_DB_ENV} or run the no-DB subset: pytest -m 'not db'. "
            "See docs/guides/getting-started.md.",
            pytrace=False,
        )
    return url


@pytest.fixture
def db_settings(pg_url: str) -> Settings:
    return _base_settings(pg_url)


@pytest.fixture
def db_engine(db_settings: Settings) -> Iterator[Engine]:
    from pyrb.platform.db import create_database_engine

    engine = create_database_engine(db_settings.database)
    yield engine
    engine.dispose()


@pytest.fixture
def db_session(db_engine: Engine) -> Iterator[Session]:
    from pyrb.platform.db import create_session_factory

    factory = create_session_factory(db_engine)
    session = factory()
    yield session
    session.close()


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    for item in items:
        path = str(item.fspath)
        if "/unit/" in path:
            item.add_marker("unit")
        elif "/integration/" in path:
            item.add_marker("integration")
        elif "/architecture/" in path:
            item.add_marker("architecture")
