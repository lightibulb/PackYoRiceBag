# P1R-2 8.4: /config/keys requires authentication. Real PostgreSQL.
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from pyrb.config import Settings
from pyrb.main import create_app
from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.infrastructure.models import User
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = pytest.mark.db

PASSWORD = "keys-policy-password"


def test_config_keys_requires_authentication(db_settings: Settings, db_engine) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        identity = f"keys-{uuid7()}@example.com"
        session.add(
            User(
                id=uuid7(),
                login_identity=identity,
                password_hash=hash_password(PASSWORD),
                display_name="Keys",
                is_active=True,
            )
        )
        session.commit()
    finally:
        session.close()
    app = create_app(db_settings)
    with TestClient(app) as client:
        anon = client.get("/api/v1/config/keys")
        assert anon.status_code == 401
        assert anon.json()["code"] == "iam.session_expired"
        login = client.post(
            "/api/v1/auth/login", json={"login_identity": identity, "password": PASSWORD}
        )
        assert login.status_code == 200, login.text
        authed = client.get("/api/v1/config/keys")
        assert authed.status_code == 200
        keys = authed.json()
        assert "org.default_timezone" in keys
        assert all(isinstance(k, str) for k in keys)
