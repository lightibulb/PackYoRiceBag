"""Unit tests for least-privilege role provisioning (no database)."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

SCRIPT = Path(__file__).resolve().parents[4] / "scripts" / "provision_ci_roles.py"


def _load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("provision_ci_roles", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def provision_script() -> ModuleType:
    return _load_script()


def test_required_password_environment(provision_script: ModuleType) -> None:
    with pytest.raises(provision_script.CredentialConfigError):
        provision_script.load_role_passwords({})
    with pytest.raises(provision_script.CredentialConfigError):
        provision_script.load_role_passwords({"PYRB_APP_PASSWORD": "a" * 24})


def test_default_weak_and_duplicate_passwords_rejected(provision_script: ModuleType) -> None:
    for bad in ("pyrb_app", "pyrb_report", "password", "changeme", "short"):
        with pytest.raises(provision_script.CredentialConfigError):
            provision_script.load_role_passwords(
                {"PYRB_APP_PASSWORD": bad, "PYRB_REPORT_PASSWORD": "b" * 24}
            )
    with pytest.raises(provision_script.CredentialConfigError):
        provision_script.load_role_passwords(
            {"PYRB_APP_PASSWORD": "a" * 24, "PYRB_REPORT_PASSWORD": "a" * 24}
        )


def test_template_placeholder_passwords_and_database_url_are_rejected(
    provision_script: ModuleType,
) -> None:
    for env_name in ("PYRB_APP_PASSWORD", "PYRB_REPORT_PASSWORD"):
        credentials = {
            "PYRB_APP_PASSWORD": "a" * 24,
            "PYRB_REPORT_PASSWORD": "b" * 24,
        }
        credentials[env_name] = f"replace-with-strong-url-safe-{env_name.lower()}"
        with pytest.raises(provision_script.CredentialConfigError):
            provision_script.load_role_passwords(credentials)
    with pytest.raises(provision_script.CredentialConfigError):
        provision_script.validate_database_url_secret(
            "postgresql+psycopg://pyrb_owner:"
            "replace-with-strong-url-safe-owner-password@postgres:5432/pyrb"
        )
    provision_script.validate_database_url_secret(
        "postgresql+psycopg://pyrb_owner:real-owner-secret@postgres:5432/pyrb"
    )


def test_strong_distinct_passwords_accepted(provision_script: ModuleType) -> None:
    passwords = provision_script.load_role_passwords(
        {"PYRB_APP_PASSWORD": "a" * 24, "PYRB_REPORT_PASSWORD": "b" * 24}
    )
    assert passwords == {"pyrb_app": "a" * 24, "pyrb_report": "b" * 24}


def test_role_attribute_validation_requires_least_privilege(
    provision_script: ModuleType,
) -> None:
    good = [
        {
            "rolname": "pyrb_app",
            "rolsuper": False,
            "rolcreaterole": False,
            "rolcreatedb": False,
            "rolbypassrls": False,
            "rolinherit": False,
            "rolcanlogin": True,
        },
        {
            "rolname": "pyrb_report",
            "rolsuper": False,
            "rolcreaterole": False,
            "rolcreatedb": False,
            "rolbypassrls": False,
            "rolinherit": False,
            "rolcanlogin": True,
        },
    ]
    assert provision_script.validate_role_attributes(good) == []
    for attribute in (
        "rolsuper",
        "rolcreaterole",
        "rolcreatedb",
        "rolbypassrls",
        "rolinherit",
    ):
        bad = [dict(row) for row in good]
        bad[0][attribute] = True
        assert provision_script.validate_role_attributes(bad)
    no_login = [dict(row) for row in good]
    no_login[1]["rolcanlogin"] = False
    assert provision_script.validate_role_attributes(no_login)
    assert provision_script.validate_role_attributes(good[:1])


def test_statements_are_table_scoped_and_never_embed_credentials(
    provision_script: ModuleType,
) -> None:
    statements = provision_script.build_statements()
    joined = "\n".join(statements)
    assert "PASSWORD 'pyrb_app'" not in joined
    assert "PASSWORD 'pyrb_report'" not in joined
    assert "GRANT SELECT ON ALL TABLES" not in joined
    assert "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES" not in joined
    assert "%" not in joined
    assert "quote_literal(app_pw)" in joined
    assert "quote_literal(report_pw)" in joined
    assert "GRANT SELECT, INSERT ON TABLE audit.event TO pyrb_app" in joined
    assert "ALTER DEFAULT PRIVILEGES IN SCHEMA" in joined
    assert "GRANT SELECT, INSERT, UPDATE ON TABLES TO pyrb_app" not in joined
    assert "REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA" in joined


def test_sensitive_columns_are_excluded_from_reporting_and_runtime(
    provision_script: ModuleType,
) -> None:
    report_columns = provision_script.REPORT_COLUMN_PRIVILEGES
    assert "password_hash" not in report_columns["iam.user"]
    assert "login_identity" not in report_columns["iam.user"]
    for excluded in ("id", "token_hash", "csrf_token_hash", "user_agent", "ip_address"):
        assert excluded not in report_columns["iam.session"]
    for excluded in ("metadata", "client_ip", "request_id", "correlation_id", "source"):
        assert excluded not in report_columns["audit.event"]
    runtime = provision_script.RUNTIME_TABLE_PRIVILEGES
    assert runtime["audit.event"] == "SELECT, INSERT"
    assert runtime["iam.permission"] == "SELECT"
    assert "DELETE" not in runtime["iam.user"]
    assert "DELETE" not in runtime["iam.session"]
    assert runtime["iam.user_branch_assignment"] == "SELECT, INSERT, UPDATE"
    assert runtime["iam.login_throttle"] == "SELECT, INSERT, UPDATE, DELETE"
    assert "procurement" in provision_script.SCHEMAS
    assert runtime["procurement.contract"] == "SELECT, INSERT, UPDATE"
    assert runtime["procurement.contract_line"] == "SELECT, INSERT, UPDATE, DELETE"
    assert runtime["procurement.contract_revision"] == "SELECT, INSERT"
    assert runtime["procurement.purchase_order"] == "SELECT, INSERT, UPDATE"
    assert runtime["procurement.purchase_order_line"] == "SELECT, INSERT, UPDATE, DELETE"
    assert runtime["procurement.weighbridge_station"] == "SELECT, INSERT, UPDATE"
    assert runtime["procurement.gate_entry"] == "SELECT, INSERT, UPDATE"
    assert runtime["procurement.weighbridge_ticket"] == "SELECT, INSERT, UPDATE"
    assert runtime["procurement.weighment_event"] == "SELECT, INSERT, UPDATE"
    assert runtime["procurement.document_sequence"] == "SELECT, INSERT, UPDATE"
    assert runtime["procurement.idempotency_record"] == "SELECT, INSERT"
    assert runtime["procurement.purchase_receipt"] == "SELECT, INSERT, UPDATE"
    assert runtime["inventory.lot"] == "SELECT, INSERT"
    assert runtime["inventory.stock_transaction"] == "SELECT, INSERT"
    assert runtime["inventory.stock_movement"] == "SELECT, INSERT"
    assert runtime["inventory.stock_balance"] == "SELECT, INSERT, UPDATE"
    assert "inventory" in provision_script.SCHEMAS
    assert "DELETE" in runtime["config.setting_value"]
    assert "DELETE" in runtime["iam.role_permission"]
    for table in report_columns:
        assert table in runtime
    assert "iam.login_throttle" not in report_columns
    assert "iam.login_throttle" not in provision_script.REPORT_TABLE_PRIVILEGES
    for excluded_table in (
        "mdm.import_row",
        "mdm.party_contact",
        "mdm.party_address",
    ):
        assert excluded_table not in provision_script.REPORT_TABLE_PRIVILEGES
        assert excluded_table not in report_columns


def test_reporting_config_grant_is_blocked_if_a_sensitive_key_exists(
    provision_script: ModuleType,
) -> None:
    """Workstream 3 review guardrail: setting_value JSON is only report-readable
    while the registered catalogue contains no sensitive key. Adding one must
    remove the table grant (or replace it with a safe view) first."""
    from pyrb.modules.config.application.registry import definitions

    sensitive = [defn.key for defn in definitions() if defn.sensitive]
    grant = "config.setting_value" in provision_script.REPORT_TABLE_PRIVILEGES
    if sensitive:
        assert not grant, (
            "sensitive settings exist but pyrb_report still has SELECT on "
            f"config.setting_value: {sorted(sensitive)}"
        )
