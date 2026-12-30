"""Unit tests for least-privilege role provisioning (no database)."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest

SCRIPT = Path(__file__).resolve().parents[4] / "scripts" / "provision_ci_roles.py"


def _load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("provision_ci_roles", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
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
    assert "PASSWORD" not in joined
    assert "CREATE ROLE" not in joined
    assert "ALTER ROLE" not in joined
    assert "GRANT SELECT ON ALL TABLES" not in joined
    assert "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES" not in joined
    assert "%" not in joined
    assert "GRANT SELECT, INSERT ON TABLE audit.event TO pyrb_app" in joined
    assert "ALTER DEFAULT PRIVILEGES IN SCHEMA" in joined
    assert "REVOKE ALL ON TABLES FROM pyrb_app" in joined
    assert "REVOKE ALL ON TABLES FROM pyrb_report" in joined
    assert "GRANT SELECT, INSERT, UPDATE ON TABLES TO pyrb_app" not in joined
    assert "REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA" in joined


def test_role_identity_steps_do_not_reapply_superuser_attributes_on_update(
    provision_script: ModuleType,
) -> None:
    password = "a" * 24
    create = provision_script.build_role_identity_step("pyrb_app", password, exists=False)
    assert create.phase == "role_create"
    assert create.operation == "create_least_privilege_role"
    for attribute in (
        "NOSUPERUSER",
        "NOCREATEDB",
        "NOCREATEROLE",
        "NOBYPASSRLS",
        "NOINHERIT",
    ):
        assert attribute in create.sql
    assert password not in create.sql
    assert "SCRAM-SHA-256$" in create.sql

    update = provision_script.build_role_identity_step("pyrb_app", password, exists=True)
    assert update.phase == "role_update"
    assert update.operation == "rotate_existing_role_password"
    assert update.sql.startswith("ALTER ROLE pyrb_app LOGIN PASSWORD 'SCRAM-SHA-256$")
    for forbidden in (
        "NOSUPERUSER",
        "NOCREATEDB",
        "NOCREATEROLE",
        "NOBYPASSRLS",
        "NOINHERIT",
    ):
        assert forbidden not in update.sql
    assert password not in update.sql
    assert "%" not in update.sql


def test_role_identity_rejects_invalid_role_identifier(
    provision_script: ModuleType,
) -> None:
    with pytest.raises(provision_script.ProvisioningError) as caught:
        provision_script.build_role_identity_step(
            "pyrb_app; DROP ROLE other", "a" * 24, exists=True
        )
    assert caught.value.phase == "configuration"
    assert caught.value.operation == "validate_role_name"


def test_scram_verifier_has_postgres_format_and_contains_no_plaintext(
    provision_script: ModuleType,
) -> None:
    password = "correct-horse-battery-staple"
    verifier = provision_script.scram_sha256_verifier(
        password, salt=bytes(range(16)), iterations=4096
    )
    assert verifier.startswith("SCRAM-SHA-256$4096:AAECAwQFBgcICQoLDA0ODw==$")
    assert password not in verifier
    assert verifier.count("$") == 2
    assert ":" in verifier.split("$")[2]
    assert verifier == provision_script.scram_sha256_verifier(
        password, salt=bytes(range(16)), iterations=4096
    )


def test_diagnostics_report_phase_sqlstate_and_redact_secrets(
    provision_script: ModuleType,
) -> None:
    raw = (
        "password='super-secret-value' "
        "postgresql+psycopg://owner:owner-secret@db.example:5432/pyrb "
        "SCRAM-SHA-256$4096:c2FsdA==$c3RvcmVk:c2VydmVy"
    )
    sanitized = provision_script._sanitize_diagnostic(raw)
    assert sanitized is not None
    assert "super-secret-value" not in sanitized
    assert "owner-secret" not in sanitized
    assert "SCRAM-SHA-256$" not in sanitized
    assert "<redacted>" in sanitized
    assert "<redacted-url>" in sanitized
    assert "<redacted-credential>" in sanitized

    class _Diag:
        message_primary = "permission denied to alter role"
        message_detail = "Only roles with SUPERUSER may change password='hidden-value'"

    class _Orig:
        diag = _Diag()

    class _Exc(Exception):
        orig = _Orig()

    detail = provision_script._database_error_detail(_Exc())
    assert "permission denied to alter role" in detail
    assert "hidden-value" not in detail
    rendered = provision_script.ProvisioningError(
        phase="role_update",
        operation="rotate_existing_role_password",
        sqlstate="42501",
        detail=detail,
    ).render()
    assert "phase=role_update" in rendered
    assert "operation=rotate_existing_role_password" in rendered
    assert "sqlstate=42501" in rendered
    assert "hidden-value" not in rendered


def test_main_reports_phase_and_never_prints_credentials(
    provision_script: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    class _FakeConnection:
        def __enter__(self):
            return object()

        def __exit__(self, exc_type, exc, tb) -> bool:
            return False

    class _FakeEngine:
        def begin(self):
            return _FakeConnection()

        def dispose(self) -> None:
            pass

    app_pw = "app-" + "a" * 24
    report_pw = "report-" + "b" * 24
    monkeypatch.setenv(
        "PYRB_DATABASE__URL",
        "postgresql+psycopg://owner:owner-secret@db.internal:5432/pyrb",
    )
    monkeypatch.setenv("PYRB_APP_PASSWORD", app_pw)
    monkeypatch.setenv("PYRB_REPORT_PASSWORD", report_pw)
    monkeypatch.setattr(provision_script, "create_engine", lambda *args, **kwargs: _FakeEngine())

    def _fail(conn, **kwargs):
        detail = provision_script._sanitize_diagnostic(
            "permission denied to alter role password='leaked-password'"
        )
        raise provision_script.ProvisioningError(
            phase="role_update",
            operation="rotate_existing_role_password",
            sqlstate="42501",
            detail=detail or "database error",
        )

    monkeypatch.setattr(provision_script, "provision_roles", _fail)
    assert provision_script.main() == 1
    error_output = capsys.readouterr().err
    assert "provisioning failed phase=role_update" in error_output
    assert "operation=rotate_existing_role_password" in error_output
    assert "sqlstate=42501" in error_output
    assert "credentials are not shown" in error_output
    for secret in (app_pw, report_pw, "owner-secret", "leaked-password"):
        assert secret not in error_output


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
