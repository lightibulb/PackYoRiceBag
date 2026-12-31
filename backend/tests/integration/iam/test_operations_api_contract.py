"""Operations status API contract and authorization test (real PostgreSQL)."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session as SASession

from pyrb.config import Settings
from pyrb.main import create_app
from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.application.permissions import USERS_READ
from pyrb.modules.iam.infrastructure.authorization_repositories import PermissionRepository
from pyrb.modules.iam.infrastructure.models import (
    Grant,
    Membership,
    Role,
    RolePermission,
    User,
)
from pyrb.modules.mdm.application.import_permissions import IMPORTS_RETENTION_MANAGE
from pyrb.modules.org.infrastructure.models import Branch, Organization
from pyrb.platform.audit.permissions import AUDIT_EVENTS_READ
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = [pytest.mark.db, pytest.mark.timeout(120)]
PASSWORD = "operations-api-password"
CHECK_KEYS = {
    "key",
    "label",
    "state",
    "fresh_for_hours",
    "policy",
    "last_action",
    "last_outcome",
    "last_occurred_at",
    "age_hours",
    "last_actor",
    "detail",
    "metadata",
}


def _user_with_role(
    session: SASession,
    org_id: uuid.UUID,
    codes: frozenset[str],
    *,
    label: str,
) -> User:
    user = User(
        id=uuid7(),
        login_identity=f"ops-api-{label}-{uuid7()}@example.com",
        password_hash=hash_password(PASSWORD),
        display_name=f"Ops API {label}",
        is_active=True,
    )
    session.add(user)
    session.flush()
    role = Role(
        id=uuid7(),
        org_id=org_id,
        name=f"r-{uuid7()}",
        description="",
        is_system=False,
        is_active=True,
    )
    session.add(role)
    session.flush()
    for permission in PermissionRepository(session).by_codes(codes):
        session.add(RolePermission(id=uuid7(), role_id=role.id, permission_id=permission.id))
    membership = Membership(id=uuid7(), user_id=user.id, org_id=org_id, is_active=True)
    session.add(membership)
    session.flush()
    session.add(Grant(id=uuid7(), org_id=org_id, membership_id=membership.id, role_id=role.id))
    session.commit()
    return user


def _seed(db_engine: Engine) -> tuple[uuid.UUID, str, str, str]:
    session = create_session_factory(db_engine)()
    try:
        org = Organization(
            id=uuid7(),
            code=f"OPSA{uuid7().hex[-8:].upper()}",
            name="Ops API Org",
            status="active",
        )
        session.add(org)
        session.flush()
        session.add(
            Branch(
                id=uuid7(),
                organization_id=org.id,
                code=f"B{uuid7().hex[-8:].upper()}",
                name="Main",
                status="active",
            )
        )
        session.commit()
        authorized = _user_with_role(
            session,
            org.id,
            frozenset({AUDIT_EVENTS_READ}),
            label="authorized",
        )
        unauthorized = _user_with_role(
            session,
            org.id,
            frozenset({USERS_READ}),
            label="unauthorized",
        )
        retention = _user_with_role(
            session,
            org.id,
            frozenset({IMPORTS_RETENTION_MANAGE}),
            label="retention",
        )
        return (
            org.id,
            authorized.login_identity,
            unauthorized.login_identity,
            retention.login_identity,
        )
    finally:
        session.close()


def _login(client: TestClient, login_identity: str) -> dict[str, Any]:
    response = client.post(
        "/api/v1/auth/login",
        json={"login_identity": login_identity, "password": PASSWORD},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_operations_status_requires_authentication_and_permission(
    db_settings: Settings, db_engine: Engine
) -> None:
    org_id, _authorized_login, unauthorized_login, _retention_login = _seed(db_engine)
    params = {"org_id": str(org_id)}
    app = create_app(db_settings)
    with TestClient(app) as anonymous:
        response = anonymous.get("/api/v1/operations/status", params=params)
        assert response.status_code == 401
        assert "retention" not in response.json()

    with TestClient(app) as client:
        _login(client, unauthorized_login)
        denied = client.get("/api/v1/operations/status", params=params)
        assert denied.status_code == 403
        assert "retention" not in denied.json()


def test_operations_status_matches_frontend_contract_and_org_scope(
    db_settings: Settings, db_engine: Engine
) -> None:
    org_id, authorized_login, _unauthorized_login, _retention_login = _seed(db_engine)
    app = create_app(db_settings)
    with TestClient(app) as client:
        _login(client, authorized_login)
        response = client.get("/api/v1/operations/status", params={"org_id": str(org_id)})
        assert response.status_code == 200, response.text
        body = response.json()
        assert set(body) == {
            "generated_at",
            "environment",
            "app_version",
            "database",
            "pg_stat_statements",
            "shared_preload_libraries",
            "retention",
            "backup",
            "restore_drill",
            "ingress",
            "branch_authorization",
        }
        assert body["environment"] == "test"
        assert body["database"] == "ok"
        assert isinstance(body["pg_stat_statements"], bool)
        assert isinstance(body["shared_preload_libraries"], str)
        assert body["shared_preload_libraries"] == ""
        for key in ("retention", "backup", "restore_drill", "ingress"):
            check = body[key]
            assert set(check) == CHECK_KEYS
            assert check["key"] == key
            assert check["state"] in {"fresh", "stale", "failed", "never"}
            assert isinstance(check["fresh_for_hours"], int)
            assert isinstance(check["policy"], dict)
            assert check["metadata"] is None or isinstance(check["metadata"], dict)
        posture = body["branch_authorization"]
        assert set(posture) == {
            "active_branch_count",
            "mode",
            "warning",
            "note",
        }
        assert posture["active_branch_count"] == 1
        assert posture["mode"] == "organization_scoped_deferral"
        assert posture["warning"] is False
        assert isinstance(posture["note"], str)

        foreign = client.get("/api/v1/operations/status", params={"org_id": str(uuid.uuid4())})
        assert foreign.status_code == 403
        assert "retention" not in foreign.json()


def test_retention_heartbeat_route_requires_retention_permission_and_records_evidence(
    db_settings: Settings, db_engine: Engine
) -> None:
    org_id, authorized_login, unauthorized_login, retention_login = _seed(db_engine)
    params = {"org_id": str(org_id)}
    app = create_app(db_settings)
    payload = {
        "kind": "retention",
        "outcome": "success",
        "detail": "scheduled retention completed in API contract test",
    }
    with TestClient(app) as anonymous:
        response = anonymous.post("/api/v1/operations/heartbeat", params=params, json=payload)
        assert response.status_code == 401

    with TestClient(app) as client:
        login = _login(client, unauthorized_login)
        denied = client.post(
            "/api/v1/operations/heartbeat",
            params=params,
            json=payload,
            headers={"x-csrf-token": login["csrf_token"]},
        )
        assert denied.status_code == 403

    with TestClient(app) as client:
        login = _login(client, retention_login)
        heartbeat_headers = {"x-csrf-token": login["csrf_token"]}
        recorded = client.post(
            "/api/v1/operations/heartbeat",
            params=params,
            json=payload,
            headers=heartbeat_headers,
        )
        assert recorded.status_code == 201, recorded.text
        body = recorded.json()
        assert set(body) == {"event_id", "kind", "outcome", "org_id"}
        assert body["kind"] == "retention"
        assert body["outcome"] == "success"
        assert body["org_id"] == str(org_id)

        # Only retention heartbeats may be generated through this automation
        # route; backup/restore/ingress evidence stays operator/CLI-only.
        forbidden_kind = client.post(
            "/api/v1/operations/heartbeat",
            params=params,
            json={"kind": "ingress", "outcome": "success"},
            headers=heartbeat_headers,
        )
        assert forbidden_kind.status_code == 422

        failed = client.post(
            "/api/v1/operations/heartbeat",
            params=params,
            json={
                "kind": "retention",
                "outcome": "failed",
                "detail": "scheduled retention failed: purge http_status=500",
            },
            headers=heartbeat_headers,
        )
        assert failed.status_code == 201
        assert failed.json()["outcome"] == "failed"

    with TestClient(app) as client:
        _login(client, authorized_login)
        status_response = client.get("/api/v1/operations/status", params=params)
        assert status_response.status_code == 200
        retention = status_response.json()["retention"]
        assert retention["state"] == "failed"
        assert retention["last_outcome"] == "failed"
        assert "purge http_status=500" in retention["detail"]
