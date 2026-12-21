"""F02: the retention CLI must authenticate against the REAL application.

The earlier CLI test used a local HTTP server that SET its own cookie name. That
proves the cookie jar works, but it cannot prove the CLI matches the real login
contract. This test starts the actual FastAPI app under uvicorn on an ephemeral
port and drives the CLI's own opener against it, so the Set-Cookie header, the
CSRF requirement and the session validation are all the production path.
"""

from __future__ import annotations

import importlib.util
import json
import threading
import time
from pathlib import Path

import pytest
import uvicorn

from pyrb.config import Settings
from pyrb.main import create_app
from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.infrastructure.authorization_repositories import PermissionRepository
from pyrb.modules.iam.infrastructure.models import (
    Grant,
    Membership,
    Role,
    RolePermission,
    User,
)
from pyrb.modules.mdm.application import import_permissions as perms
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = [pytest.mark.db, pytest.mark.security, pytest.mark.timeout(120)]

_SPEC = importlib.util.spec_from_file_location(
    "purge_cli_real",
    Path(__file__).resolve().parents[3].parent / "scripts" / "purge_import_payloads.py",
)
assert _SPEC is not None and _SPEC.loader is not None
CLI = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(CLI)

PASSWORD = "cli-real-auth-password"


def _uniq(prefix: str) -> str:
    return f"{prefix}{uuid7().hex[-16:].upper()}"


def _seed_admin(db_engine):
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        user = User(
            id=uuid7(),
            login_identity=f"cli-{uuid7()}@example.com",
            password_hash=hash_password(PASSWORD),
            display_name="CLI Operator",
            is_active=True,
        )
        session.add(user)
        session.flush()
        org = Organization(id=uuid7(), code=_uniq("O"), name="CLI Org", status="active")
        session.add(org)
        session.flush()
        role = Role(
            id=uuid7(),
            org_id=org.id,
            name=f"r-{uuid7()}",
            description="",
            is_system=False,
            is_active=True,
        )
        session.add(role)
        session.flush()
        codes = frozenset({perms.IMPORTS_RETENTION_MANAGE, perms.IMPORTS_READ})
        for permission in PermissionRepository(session).by_codes(codes):
            session.add(RolePermission(id=uuid7(), role_id=role.id, permission_id=permission.id))
        membership = Membership(id=uuid7(), user_id=user.id, org_id=org.id, is_active=True)
        session.add(membership)
        session.flush()
        session.add(Grant(id=uuid7(), org_id=org.id, membership_id=membership.id, role_id=role.id))
        session.commit()
        return org.id, user.login_identity
    finally:
        session.close()


def _serve(db_settings: Settings):
    config = uvicorn.Config(create_app(db_settings), host="127.0.0.1", port=0, log_level="error")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 30
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.05)
    if not server.started:
        server.should_exit = True
        thread.join(timeout=10)
        raise AssertionError("uvicorn did not start within 30s")
    port = server.servers[0].sockets[0].getsockname()[1]
    return server, thread, f"http://127.0.0.1:{port}"


def test_cli_captures_the_real_set_cookie_and_purges(db_settings, db_engine) -> None:
    org_id, login = _seed_admin(db_engine)
    server, thread, base = _serve(db_settings)
    try:
        opener = CLI.build_opener()
        status, body = CLI._post(
            opener,
            f"{base}/api/v1/auth/login",
            {"login_identity": login, "password": PASSWORD},
            {"Content-Type": "application/json"},
        )
        assert status == 200, body
        payload = json.loads(body)
        # The login body carries csrf_token/user_id/display_name only; the session
        # credential is the Set-Cookie value and works only through token hashing.
        assert "session_id" not in payload
        assert payload.get("csrf_token")
        csrf = payload["csrf_token"]

        status, body = CLI._post(
            opener,
            f"{base}/api/v1/mdm/imports/purge-payloads?org_id={org_id}&older_than_days=30",
            None,
            {"x-csrf-token": csrf, "Content-Type": "application/json"},
        )
        assert status == 200, body
        result = json.loads(body)
        assert result["older_than_days"] == 30
        assert result["abandonment_window_days"] == 90
        assert result["purged_count"] == 0
        assert "jobs_examined" in result
        for key in (
            "abandoned_jobs_examined",
            "abandoned_jobs_skipped",
            "abandoned_jobs_expired",
            "abandoned_rows_cleared",
        ):
            assert key in result
        # No secret material in the response body.
        assert PASSWORD not in body
        assert csrf not in body
    finally:
        server.should_exit = True
        thread.join(timeout=15)


def test_cli_without_a_cookie_is_rejected(db_settings, db_engine) -> None:
    org_id, login = _seed_admin(db_engine)
    server, thread, base = _serve(db_settings)
    try:
        opener = CLI.build_opener()
        status, body = CLI._post(
            opener,
            f"{base}/api/v1/auth/login",
            {"login_identity": login, "password": PASSWORD},
            {"Content-Type": "application/json"},
        )
        assert status == 200
        csrf = json.loads(body)["csrf_token"]
        # A FRESH opener has no cookie: the CSRF token alone must not suffice.
        fresh = CLI.build_opener()
        status, _ = CLI._post(
            fresh,
            f"{base}/api/v1/mdm/imports/purge-payloads?org_id={org_id}&older_than_days=30",
            None,
            {"x-csrf-token": csrf, "Content-Type": "application/json"},
        )
        assert status in (401, 403)
    finally:
        server.should_exit = True
        thread.join(timeout=15)


def test_cli_invalid_credentials_fail_safely(db_settings, db_engine) -> None:
    _org_id, login = _seed_admin(db_engine)
    server, thread, base = _serve(db_settings)
    try:
        opener = CLI.build_opener()
        status, body = CLI._post(
            opener,
            f"{base}/api/v1/auth/login",
            {"login_identity": login, "password": "wrong-password"},
            {"Content-Type": "application/json"},
        )
        assert status in (401, 403)
        assert "wrong-password" not in body
    finally:
        server.should_exit = True
        thread.join(timeout=15)
