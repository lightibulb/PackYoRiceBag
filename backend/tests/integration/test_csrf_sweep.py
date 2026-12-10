"""Batch M: a state-changing request without a CSRF token must be rejected.

test_auth proves login works. Nothing proved that the CSRF requirement is
actually wired for downstream mutating routes in more than one module.

Real PostgreSQL. Marker db.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from pyrb.config import Settings
from pyrb.main import create_app
from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.infrastructure.models import User
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

PASSWORD = "csrf-sweep-password"


@pytest.mark.db
def test_mutation_without_csrf_is_rejected(db_settings: Settings, db_engine: Engine) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        identity = f"csrf-{uuid7()}@example.com"
        session.add(
            User(
                id=uuid7(),
                login_identity=identity,
                password_hash=hash_password(PASSWORD),
                display_name="CSRF",
                is_active=True,
            )
        )
        session.commit()
    finally:
        session.close()

    app = create_app(db_settings)
    with TestClient(app) as client:
        login = client.post(
            "/api/v1/auth/login",
            json={"login_identity": identity, "password": PASSWORD},
        )
        assert login.status_code == 200, login.text
        assert login.json()["csrf_token"]

        response = client.post(
            "/api/v1/org/branches",
            params={"org_id": str(uuid7())},
            json={"code": "X", "name": "X"},
        )
        assert response.status_code == 403, response.text
        assert response.json()["code"] == "iam.csrf_invalid"
        assert response.headers["content-type"].startswith("application/problem+json")
