# Readiness and DB connectivity tests.
# Require real PostgreSQL, marker db.

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from pyrb.config import Settings
from pyrb.main import create_app
from pyrb.platform.db import database_major_version


@pytest.mark.db
def test_readyz_reports_ready_with_live_database(db_settings: Settings) -> None:
    app = create_app(db_settings)
    with TestClient(app) as client:
        response = client.get("/readyz")
        assert response.status_code == 200
        assert response.json()["status"] == "ready"


@pytest.mark.db
def test_database_major_version_is_seventeen(db_engine: Engine) -> None:
    assert database_major_version(db_engine) == 17
