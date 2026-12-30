"""Provision least-privilege CI/deployment roles. Run as the OWNER after migrating.

Batch J2. The application under test must not be a superuser and must not own
audit.event, otherwise the append-only guarantee is untested for the real runtime
path. This script is idempotent, operates on current_database(), and requires
operator-provided secrets through PYRB_APP_PASSWORD and PYRB_REPORT_PASSWORD.

No password is embedded, logged, or accepted from a default value. Runtime grants
are explicit per table; reporting grants are read-only and column-scoped for
credential and audit tables.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError

ROLE_ENV_VARS: Mapping[str, str] = {
    "pyrb_app": "PYRB_APP_PASSWORD",
    "pyrb_report": "PYRB_REPORT_PASSWORD",
}
MIN_PASSWORD_LENGTH = 16
TEMPLATE_PLACEHOLDER_PREFIX = "replace-with-"
FORBIDDEN_PASSWORDS = frozenset(
    {
        "pyrb_app",
        "pyrb_report",
        "password",
        "changeme",
        "postgres",
    }
)
SCHEMAS: tuple[str, ...] = (
    "iam",
    "org",
    "fiscal",
    "config",
    "audit",
    "mdm",
    "procurement",
    "inventory",
)

# Explicit runtime DML. audit.event is append-only; permission catalogue is
# seeded by migrations and only read by the application; DELETE is limited to
# the two tables whose application paths actually delete rows.
RUNTIME_TABLE_PRIVILEGES: Mapping[str, str] = {
    "iam.user": "SELECT, INSERT, UPDATE",
    "iam.login_throttle": "SELECT, INSERT, UPDATE, DELETE",
    "iam.session": "SELECT, INSERT, UPDATE",
    "iam.permission": "SELECT",
    "iam.role": "SELECT, INSERT, UPDATE",
    "iam.role_permission": "SELECT, INSERT, DELETE",
    "iam.membership": "SELECT, INSERT, UPDATE",
    "iam.user_branch_assignment": "SELECT, INSERT, UPDATE",
    "iam.grant": "SELECT, INSERT, UPDATE",
    "iam.installation_state": "SELECT, INSERT",
    "org.organization": "SELECT, INSERT, UPDATE",
    "org.branch": "SELECT, INSERT, UPDATE",
    "org.warehouse": "SELECT, INSERT, UPDATE",
    "org.storage_location": "SELECT, INSERT, UPDATE",
    "fiscal.fiscal_year": "SELECT, INSERT, UPDATE",
    "fiscal.fiscal_period": "SELECT, INSERT, UPDATE",
    "config.setting_value": "SELECT, INSERT, UPDATE, DELETE",
    "mdm.party": "SELECT, INSERT, UPDATE",
    "mdm.party_role": "SELECT, INSERT, UPDATE",
    "mdm.party_contact": "SELECT, INSERT, UPDATE",
    "mdm.party_address": "SELECT, INSERT, UPDATE",
    "mdm.product_category": "SELECT, INSERT, UPDATE",
    "mdm.product": "SELECT, INSERT, UPDATE",
    "mdm.product_attribute": "SELECT, INSERT, UPDATE",
    "mdm.product_variant": "SELECT, INSERT, UPDATE",
    "mdm.product_variant_attribute": "SELECT, INSERT, UPDATE",
    "mdm.unit_of_measure": "SELECT, INSERT, UPDATE",
    "mdm.product_unit": "SELECT, INSERT, UPDATE",
    "mdm.product_unit_conversion": "SELECT, INSERT, UPDATE",
    "mdm.import_job": "SELECT, INSERT, UPDATE",
    "mdm.import_row": "SELECT, INSERT, UPDATE",
    "procurement.contract": "SELECT, INSERT, UPDATE",
    "procurement.contract_line": "SELECT, INSERT, UPDATE, DELETE",
    "procurement.contract_revision": "SELECT, INSERT",
    "procurement.purchase_order": "SELECT, INSERT, UPDATE",
    "procurement.purchase_order_line": "SELECT, INSERT, UPDATE, DELETE",
    "procurement.document_sequence": "SELECT, INSERT, UPDATE",
    "procurement.idempotency_record": "SELECT, INSERT",
    "procurement.weighbridge_station": "SELECT, INSERT, UPDATE",
    "procurement.gate_entry": "SELECT, INSERT, UPDATE",
    "procurement.weighbridge_ticket": "SELECT, INSERT, UPDATE",
    "procurement.weighment_event": "SELECT, INSERT, UPDATE",
    "procurement.quality_parameter": "SELECT, INSERT, UPDATE",
    "procurement.deduction_policy": "SELECT, INSERT, UPDATE",
    "procurement.quality_specification": "SELECT, INSERT, UPDATE",
    "procurement.quality_specification_requirement": "SELECT, INSERT, UPDATE, DELETE",
    "procurement.quality_inspection": "SELECT, INSERT, UPDATE",
    "procurement.quality_sample": "SELECT, INSERT",
    "procurement.quality_observation": "SELECT, INSERT, UPDATE",
    "procurement.quality_evaluation": "SELECT, INSERT",
    "procurement.quality_evaluation_deduction": "SELECT, INSERT",
    "procurement.quality_decision": "SELECT, INSERT, UPDATE",
    "procurement.purchase_receipt": "SELECT, INSERT, UPDATE",
    "procurement.reconciliation": "SELECT, INSERT, UPDATE",
    "procurement.reconciliation_calculation": "SELECT, INSERT",
    "procurement.reconciliation_line": "SELECT, INSERT",
    "procurement.reconciliation_receipt": "SELECT, INSERT",
    "procurement.reconciliation_adjustment": "SELECT, INSERT",
    "procurement.reconciliation_discrepancy": "SELECT, INSERT, UPDATE",
    "procurement.settlement_preparation": "SELECT, INSERT, UPDATE",
    "inventory.lot": "SELECT, INSERT",
    "inventory.stock_transaction": "SELECT, INSERT",
    "inventory.stock_movement": "SELECT, INSERT",
    "inventory.stock_balance": "SELECT, INSERT, UPDATE",
    "audit.event": "SELECT, INSERT",
}

# Non-sensitive domain tables readable by the reporting role. Raw import payloads
# (mdm.import_row) and party contact/address PII tables are deliberately excluded;
# add redacted views or an owner-approved reporting need before exposing them.
# config.setting_value is JSONB but the registered catalogue is non-sensitive
# scalar strings; test_reporting_config_grant_is_blocked_if_a_sensitive_key_exists
# forces this grant to be removed or replaced before any sensitive key is added.
REPORT_TABLE_PRIVILEGES: tuple[str, ...] = (
    "org.organization",
    "org.branch",
    "org.warehouse",
    "org.storage_location",
    "fiscal.fiscal_year",
    "fiscal.fiscal_period",
    "config.setting_value",
    "mdm.party",
    "mdm.party_role",
    "mdm.product_category",
    "mdm.product",
    "mdm.product_attribute",
    "mdm.product_variant",
    "mdm.product_variant_attribute",
    "mdm.unit_of_measure",
    "mdm.product_unit",
    "mdm.product_unit_conversion",
    "mdm.import_job",
)

# Sensitive tables use column-level SELECT grants; excluded columns stay
# unreadable even to the reporting login.
REPORT_COLUMN_PRIVILEGES: Mapping[str, tuple[str, ...]] = {
    "iam.user": (
        "id",
        "display_name",
        "is_active",
        "failed_login_count",
        "locked_until",
        "created_at",
        "updated_at",
        "deactivated_at",
    ),
    "iam.session": (
        "user_id",
        "created_at",
        "last_seen_at",
        "absolute_expires_at",
        "idle_expires_at",
        "revoked_at",
    ),
    "iam.permission": (
        "id",
        "code",
        "module",
        "description",
        "is_active",
        "created_at",
    ),
    "iam.role": (
        "id",
        "org_id",
        "name",
        "description",
        "is_system",
        "is_platform",
        "is_active",
        "created_at",
        "updated_at",
        "deactivated_at",
    ),
    "iam.role_permission": ("id", "role_id", "permission_id", "created_at"),
    "iam.membership": (
        "id",
        "user_id",
        "org_id",
        "is_active",
        "created_at",
        "updated_at",
    ),
    "iam.grant": (
        "id",
        "org_id",
        "membership_id",
        "role_id",
        "granted_by_id",
        "created_at",
        "revoked_at",
    ),
    "iam.installation_state": (
        "id",
        "organization_id",
        "admin_user_id",
        "installed_at",
    ),
    "audit.event": (
        "id",
        "occurred_at",
        "persisted_at",
        "actor_type",
        "actor_user_id",
        "actor_display",
        "org_id",
        "branch_id",
        "warehouse_id",
        "category",
        "action",
        "resource_type",
        "resource_id",
        "outcome",
        "severity",
        "schema_version",
    ),
}


class CredentialConfigError(ValueError):
    """Raised when required role-password environment variables are unsafe."""


class RoleAttributeError(RuntimeError):
    """Raised when provisioned roles do not have least-privilege attributes."""


def load_role_passwords(environ: Mapping[str, str] | None = None) -> dict[str, str]:
    """Read role secrets from the environment; reject defaults or weak values."""
    source = os.environ if environ is None else environ
    passwords: dict[str, str] = {}
    for role, env_name in ROLE_ENV_VARS.items():
        value = source.get(env_name, "")
        if not value:
            raise CredentialConfigError(f"{env_name} must be set to a non-empty secret")
        if (
            value in FORBIDDEN_PASSWORDS
            or value == role
            or value.lower().startswith(TEMPLATE_PLACEHOLDER_PREFIX)
        ):
            raise CredentialConfigError(
                f"{env_name} must not use a default or template password"
            )
        if len(value) < MIN_PASSWORD_LENGTH:
            raise CredentialConfigError(
                f"{env_name} must be at least {MIN_PASSWORD_LENGTH} characters"
            )
        passwords[role] = value
    if passwords["pyrb_app"] == passwords["pyrb_report"]:
        raise CredentialConfigError("role passwords must be distinct")
    return passwords


def validate_database_url_secret(url: str) -> None:
    """Reject the template owner password from .env.example before provisioning."""
    try:
        parsed = make_url(url)
    except Exception as exc:  # SQLAlchemy raises ArgumentError for malformed URLs.
        raise CredentialConfigError(
            "PYRB_DATABASE__URL must be a valid database URL"
        ) from exc
    password = parsed.password or ""
    if password.lower().startswith(TEMPLATE_PLACEHOLDER_PREFIX):
        raise CredentialConfigError(
            "PYRB_DATABASE__URL must not use a template placeholder password"
        )


def build_statements() -> tuple[str, ...]:
    """Build idempotent provisioning statements without embedding secrets."""
    statements: list[str] = [
        """
        DO $do$
        DECLARE
            app_pw text := current_setting('pyrb.app_password', true);
            report_pw text := current_setting('pyrb.report_password', true);
        BEGIN
            IF app_pw IS NULL OR length(app_pw) < 16 THEN
                RAISE EXCEPTION 'missing or weak application role password';
            END IF;
            IF report_pw IS NULL OR length(report_pw) < 16 THEN
                RAISE EXCEPTION 'missing or weak reporting role password';
            END IF;
            -- Concatenate quote_literal/quote_ident rather than using format():
            -- raw DDL is sent with an empty param tuple, and psycopg treats
            -- percent-prefixed format specifiers as client placeholders.
            IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'pyrb_app') THEN
                EXECUTE 'CREATE ROLE pyrb_app LOGIN PASSWORD '
                    || quote_literal(app_pw)
                    || ' NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOINHERIT';
            ELSE
                EXECUTE 'ALTER ROLE pyrb_app LOGIN PASSWORD '
                    || quote_literal(app_pw)
                    || ' NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOINHERIT';
            END IF;
            IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'pyrb_report') THEN
                EXECUTE 'CREATE ROLE pyrb_report LOGIN PASSWORD '
                    || quote_literal(report_pw)
                    || ' NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOINHERIT';
            ELSE
                EXECUTE 'ALTER ROLE pyrb_report LOGIN PASSWORD '
                    || quote_literal(report_pw)
                    || ' NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOINHERIT';
            END IF;
        END
        $do$;
        """,
        """
        DO $do$
        BEGIN
            EXECUTE 'GRANT CONNECT ON DATABASE '
                || quote_ident(current_database())
                || ' TO pyrb_app, pyrb_report';
        END
        $do$;
        """,
        "REVOKE CREATE ON SCHEMA public FROM pyrb_app, pyrb_report",
    ]
    for schema in SCHEMAS:
        statements.append(f"REVOKE ALL ON SCHEMA {schema} FROM pyrb_app, pyrb_report")
    statements.append(
        "GRANT USAGE ON SCHEMA public, iam, org, fiscal, config, audit, mdm, "
        "procurement, inventory TO pyrb_app, pyrb_report"
    )
    statements.append(
        "REVOKE ALL PRIVILEGES ON TABLE public.alembic_version FROM pyrb_app, pyrb_report"
    )
    for schema in SCHEMAS:
        statements.append(
            f"REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA {schema} FROM pyrb_app, pyrb_report"
        )
        statements.append(
            f"REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA {schema} FROM pyrb_app, pyrb_report"
        )
    for table, privileges in sorted(RUNTIME_TABLE_PRIVILEGES.items()):
        statements.append(f"GRANT {privileges} ON TABLE {table} TO pyrb_app")
    statements.append(
        "REVOKE UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER "
        "ON TABLE audit.event FROM pyrb_app, pyrb_report"
    )
    for table in REPORT_TABLE_PRIVILEGES:
        statements.append(f"GRANT SELECT ON TABLE {table} TO pyrb_report")
    for table, columns in sorted(REPORT_COLUMN_PRIVILEGES.items()):
        column_list = ", ".join(columns)
        statements.append(
            f"GRANT SELECT ({column_list}) ON TABLE {table} TO pyrb_report"
        )
    # Do not grant future tables implicitly: every new migration must add its
    # explicit runtime grants so privilege review remains visible in the diff.
    for schema in ("iam", "org", "fiscal", "config", "mdm", "procurement", "inventory"):
        statements.append(
            f"ALTER DEFAULT PRIVILEGES IN SCHEMA {schema} "
            "REVOKE ALL ON TABLES FROM pyrb_app"
        )
    return tuple(statements)


def validate_role_attributes(rows: list[Mapping[str, object]]) -> list[str]:
    """Return failures unless both roles exist with least-privilege attributes."""
    failures: list[str] = []
    by_name = {str(row["rolname"]): row for row in rows}
    expected = {"pyrb_app", "pyrb_report"}
    missing = expected - set(by_name)
    if missing:
        failures.append(f"missing roles: {sorted(missing)}")
    unexpected = set(by_name) - expected
    if unexpected:
        failures.append(f"unexpected roles: {sorted(unexpected)}")
    for role in sorted(expected & set(by_name)):
        row = by_name[role]
        for attribute in (
            "rolsuper",
            "rolcreaterole",
            "rolcreatedb",
            "rolbypassrls",
            "rolinherit",
        ):
            if row[attribute]:
                failures.append(f"{role} has forbidden attribute {attribute}=true")
        if not row["rolcanlogin"]:
            failures.append(f"{role} must have LOGIN")
    return failures


_ROLE_QUERY = text(
    "SELECT rolname, rolsuper, rolcreaterole, rolcreatedb, rolbypassrls, "
    "rolinherit, rolcanlogin FROM pg_roles "
    "WHERE rolname IN ('pyrb_app', 'pyrb_report') ORDER BY rolname"
)


def main() -> int:
    url = os.environ.get("PYRB_DATABASE__URL")
    if not url:
        sys.stderr.write("PYRB_DATABASE__URL must be the OWNER connection.\n")
        return 1
    try:
        validate_database_url_secret(url)
        passwords = load_role_passwords()
    except CredentialConfigError as exc:
        sys.stderr.write(f"credential configuration error: {exc}\n")
        return 1
    engine = create_engine(url, hide_parameters=True)
    try:
        try:
            with engine.begin() as conn:
                conn.execute(
                    text("SELECT set_config('pyrb.app_password', :value, true)"),
                    {"value": passwords["pyrb_app"]},
                )
                conn.execute(
                    text("SELECT set_config('pyrb.report_password', :value, true)"),
                    {"value": passwords["pyrb_report"]},
                )
                for stmt in build_statements():
                    conn.exec_driver_sql(stmt)
                rows = conn.execute(_ROLE_QUERY).mappings().all()
                failures = validate_role_attributes(rows)
                if failures:
                    raise RoleAttributeError("; ".join(failures))
        except RoleAttributeError as exc:
            sys.stderr.write(f"role attribute validation failed: {exc}\n")
            return 1
        except SQLAlchemyError as exc:
            state = getattr(getattr(exc, "orig", None), "sqlstate", None)
            suffix = f" (sqlstate {state})" if state else ""
            sys.stderr.write(
                f"provisioning failed{suffix}; credentials are not shown\n"
            )
            return 1
    finally:
        engine.dispose()
    sys.stdout.write("provisioned least-privilege roles: pyrb_app, pyrb_report\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
