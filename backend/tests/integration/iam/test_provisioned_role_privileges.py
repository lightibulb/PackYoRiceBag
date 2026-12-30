"""DB proof that the provisioned reporting role cannot read credentials.

Requires PostgreSQL after scripts/provision_ci_roles.py has been run as owner.
"""

from __future__ import annotations

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError

pytestmark = [pytest.mark.db]


def _sqlstate(exc: DBAPIError) -> str | None:
    return getattr(exc.orig, "sqlstate", None)


def _select_as(engine: Engine, role: str, query: str):
    with engine.begin() as conn:
        conn.execute(text(f'SET LOCAL ROLE "{role}"'))
        return conn.execute(text(query)).all()


def _assert_denied(engine: Engine, role: str, query: str) -> None:
    with pytest.raises(DBAPIError) as caught:
        _select_as(engine, role, query)
    state = _sqlstate(caught.value)
    assert state == "42501", f"expected insufficient privilege for {query!r}, got {state}"


@pytest.mark.db
def test_report_role_cannot_read_credentials_or_sensitive_audit_columns(
    privileged_engine: Engine,
) -> None:
    for query in (
        "SELECT id FROM iam.session LIMIT 1",
        "SELECT token_hash FROM iam.session LIMIT 1",
        "SELECT csrf_token_hash FROM iam.session LIMIT 1",
        "SELECT user_agent FROM iam.session LIMIT 1",
        "SELECT ip_address FROM iam.session LIMIT 1",
        "SELECT password_hash FROM iam.user LIMIT 1",
        "SELECT login_identity FROM iam.user LIMIT 1",
        "SELECT metadata FROM audit.event LIMIT 1",
        "SELECT client_ip FROM audit.event LIMIT 1",
        "SELECT request_id FROM audit.event LIMIT 1",
        "SELECT correlation_id FROM audit.event LIMIT 1",
        "SELECT source_hash FROM iam.login_throttle LIMIT 1",
        "SELECT id FROM mdm.import_row LIMIT 1",
        "SELECT id FROM mdm.party_contact LIMIT 1",
        "SELECT id FROM mdm.party_address LIMIT 1",
    ):
        _assert_denied(privileged_engine, "pyrb_report", query)


@pytest.mark.db
def test_report_role_can_read_only_narrow_allowed_projections(
    privileged_engine: Engine,
) -> None:
    for query in (
        "SELECT display_name FROM iam.user LIMIT 1",
        "SELECT user_id, created_at FROM iam.session LIMIT 1",
        "SELECT action, outcome FROM audit.event LIMIT 1",
        "SELECT id, code FROM org.organization LIMIT 1",
        "SELECT id, display_name FROM mdm.party LIMIT 1",
        "SELECT key, value FROM config.setting_value LIMIT 1",
    ):
        _select_as(privileged_engine, "pyrb_report", query)


@pytest.mark.db
def test_report_role_is_read_only(privileged_engine: Engine) -> None:
    install = (
        "INSERT INTO iam.permission (id, code, module, description, is_active) "
        "VALUES (gen_random_uuid(), 'x:y', 'x', 'probe', true)"
    )
    with (
        pytest.raises(DBAPIError) as caught,
        privileged_engine.begin() as conn,
    ):
        conn.execute(text('SET LOCAL ROLE "pyrb_report"'))
        conn.execute(text(install))
    assert _sqlstate(caught.value) == "42501"
