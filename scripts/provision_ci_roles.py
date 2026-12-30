"""Provision least-privilege CI/deployment roles. Run as the OWNER after migrating.

Batch J2. The application under test must not be a superuser and must not own
audit.event, otherwise the append-only guarantee is untested for the real runtime
path. This script is idempotent, operates on current_database(), and requires
operator-provided secrets through PYRB_APP_PASSWORD and PYRB_REPORT_PASSWORD.

No password is embedded, logged, or accepted from a default value. Runtime grants
are explicit per table; reporting grants are read-only and column-scoped for
credential and audit tables.

Managed-PostgreSQL compatibility: existing roles are validated before any change
and only LOGIN/PASSWORD are altered on reruns. PostgreSQL requires SUPERUSER to
change SUPERUSER/BYPASSRLS attributes, which Render-managed PostgreSQL does not
grant. Passwords are sent as client-side SCRAM-SHA-256 verifiers so failed DDL
never writes plaintext credentials to PostgreSQL logs. Failures report phase,
operation category, SQLSTATE, and a safely redacted database detail.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re
import secrets
import sys
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection, make_url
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


class ProvisioningError(RuntimeError):
    """A phase-tagged, safely redacted provisioning failure."""

    def __init__(
        self,
        *,
        phase: str,
        operation: str,
        detail: str,
        sqlstate: str | None = None,
    ) -> None:
        self.phase = phase
        self.operation = operation
        self.detail = detail
        self.sqlstate = sqlstate
        super().__init__(self.render())

    def render(self) -> str:
        return (
            f"phase={self.phase} operation={self.operation} "
            f"sqlstate={self.sqlstate or 'none'} detail={self.detail}"
        )


@dataclass(frozen=True)
class ProvisioningStep:
    phase: str
    operation: str
    sql: str


@dataclass(frozen=True)
class RoleSnapshot:
    name: str
    exists: bool
    rolsuper: bool = False
    rolcreatedb: bool = False
    rolcreaterole: bool = False
    rolbypassrls: bool = False
    rolinherit: bool = True
    rolcanlogin: bool = False

    @property
    def forbidden_attributes(self) -> tuple[str, ...]:
        forbidden: list[str] = []
        if self.rolsuper:
            forbidden.append("SUPERUSER")
        if self.rolcreatedb:
            forbidden.append("CREATEDB")
        if self.rolcreaterole:
            forbidden.append("CREATEROLE")
        if self.rolbypassrls:
            forbidden.append("BYPASSRLS")
        if self.rolinherit:
            forbidden.append("INHERIT")
        return tuple(forbidden)


ROLE_NAME_PATTERN = re.compile(r"^[a-z_][a-z0-9_]{0,62}$")
SCRAM_ITERATIONS = 4096
DEFAULT_APP_ROLE = "pyrb_app"
DEFAULT_REPORT_ROLE = "pyrb_report"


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


def _validate_role_name(role_name: str, *, label: str) -> str:
    if not ROLE_NAME_PATTERN.match(role_name):
        raise ProvisioningError(
            phase="configuration",
            operation="validate_role_name",
            detail=f"{label} must be a lowercase SQL identifier (1-63 chars)",
        )
    return role_name


def _b64(value: bytes) -> str:
    return base64.b64encode(value).decode("ascii")


def scram_sha256_verifier(
    password: str,
    *,
    salt: bytes | None = None,
    iterations: int = SCRAM_ITERATIONS,
) -> str:
    """Build a client-side SCRAM-SHA-256 verifier accepted as a PASSWORD value.

    PostgreSQL stores a pre-encrypted SCRAM verifier as-is. This keeps plaintext
    role passwords out of SQL text, SQLAlchemy parameters, and PostgreSQL logs.
    """
    if not password:
        raise ValueError("password must not be empty")
    effective_salt = secrets.token_bytes(16) if salt is None else salt
    if len(effective_salt) < 16:
        raise ValueError("SCRAM salt must be at least 16 bytes")
    normalized = unicodedata.normalize("NFKC", password)
    salted = hashlib.pbkdf2_hmac(
        "sha256", normalized.encode("utf-8"), effective_salt, iterations
    )
    client_key = hmac.new(salted, b"Client Key", hashlib.sha256).digest()
    stored_key = hashlib.sha256(client_key).digest()
    server_key = hmac.new(salted, b"Server Key", hashlib.sha256).digest()
    return (
        f"SCRAM-SHA-256${iterations}:{_b64(effective_salt)}"
        f"${_b64(stored_key)}:{_b64(server_key)}"
    )


def _sql_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _sanitize_diagnostic(value: str | None) -> str | None:
    if not value:
        return None
    cleaned = " ".join(value.split())
    cleaned = re.sub(
        r"postgres(?:ql)?(?:\+[a-z0-9]+)?://[^\s]+",
        "<redacted-url>",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"""(?i)(password\s*[:=]?\s*)('(?:[^']|'')*'|"[^"]*"|\S+)""",
        r"\1<redacted>",
        cleaned,
    )
    cleaned = re.sub(r"SCRAM-SHA-256\$[^\s']+", "<redacted-credential>", cleaned)
    return cleaned[:400]


def _database_error_detail(exc: SQLAlchemyError) -> str:
    orig = getattr(exc, "orig", None)
    diag = getattr(orig, "diag", None)
    primary = getattr(diag, "message_primary", None)
    detail = getattr(diag, "message_detail", None)
    if not primary:
        primary = type(orig).__name__ if orig is not None else type(exc).__name__
    parts = [
        part
        for part in (_sanitize_diagnostic(primary), _sanitize_diagnostic(detail))
        if part
    ]
    return ": ".join(parts) if parts else "database error"


def _sqlstate(exc: SQLAlchemyError) -> str | None:
    orig = getattr(exc, "orig", None)
    state = getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)
    return str(state) if state else None


def _execute_step(conn: Connection, step: ProvisioningStep) -> None:
    try:
        conn.exec_driver_sql(step.sql)
    except SQLAlchemyError as exc:
        raise ProvisioningError(
            phase=step.phase,
            operation=step.operation,
            sqlstate=_sqlstate(exc),
            detail=_database_error_detail(exc),
        ) from exc


def build_role_identity_step(
    role_name: str,
    password: str,
    *,
    exists: bool,
) -> ProvisioningStep:
    """Return a role create/update step that never embeds the plaintext password.

    Existing roles intentionally update only LOGIN and PASSWORD. Re-specifying
    SUPERUSER/NOSUPERUSER or BYPASSRLS/NOBYPASSRLS on ALTER ROLE requires a
    superuser in PostgreSQL, which managed providers such as Render do not
    grant. Least-privilege attributes are validated separately before and after.
    """
    _validate_role_name(role_name, label="role_name")
    verifier = scram_sha256_verifier(password)
    literal = _sql_literal(verifier)
    if exists:
        return ProvisioningStep(
            phase="role_update",
            operation="rotate_existing_role_password",
            sql=f"ALTER ROLE {role_name} LOGIN PASSWORD {literal}",
        )
    return ProvisioningStep(
        phase="role_create",
        operation="create_least_privilege_role",
        sql=(
            f"CREATE ROLE {role_name} LOGIN PASSWORD {literal} "
            "NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOINHERIT"
        ),
    )


def build_steps(
    app_role: str = DEFAULT_APP_ROLE,
    report_role: str = DEFAULT_REPORT_ROLE,
) -> tuple[ProvisioningStep, ...]:
    """Build idempotent grant/revoke steps without embedding credentials."""
    _validate_role_name(app_role, label="app_role")
    _validate_role_name(report_role, label="report_role")
    if app_role == report_role:
        raise ProvisioningError(
            phase="configuration",
            operation="validate_role_names",
            detail="application and reporting role names must be distinct",
        )
    steps: list[ProvisioningStep] = [
        ProvisioningStep(
            phase="database_privileges",
            operation="grant_connect",
            sql=(
                "DO $do$\n"
                "BEGIN\n"
                "    EXECUTE 'GRANT CONNECT ON DATABASE '\n"
                "        || quote_ident(current_database())\n"
                f"        || ' TO {app_role}, {report_role}';\n"
                "END\n"
                "$do$;"
            ),
        ),
        ProvisioningStep(
            phase="schema_privileges",
            operation="revoke_public_create",
            sql=f"REVOKE CREATE ON SCHEMA public FROM {app_role}, {report_role}",
        ),
    ]
    for schema in SCHEMAS:
        steps.append(
            ProvisioningStep(
                phase="schema_privileges",
                operation="revoke_schema_all",
                sql=f"REVOKE ALL ON SCHEMA {schema} FROM {app_role}, {report_role}",
            )
        )
    steps.append(
        ProvisioningStep(
            phase="schema_privileges",
            operation="grant_schema_usage",
            sql=(
                "GRANT USAGE ON SCHEMA public, iam, org, fiscal, config, audit, mdm, "
                f"procurement, inventory TO {app_role}, {report_role}"
            ),
        )
    )
    steps.append(
        ProvisioningStep(
            phase="table_privileges",
            operation="revoke_alembic_version",
            sql=(
                "REVOKE ALL PRIVILEGES ON TABLE public.alembic_version "
                f"FROM {app_role}, {report_role}"
            ),
        )
    )
    for schema in SCHEMAS:
        steps.append(
            ProvisioningStep(
                phase="table_privileges",
                operation="revoke_schema_tables",
                sql=(
                    f"REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA {schema} "
                    f"FROM {app_role}, {report_role}"
                ),
            )
        )
        steps.append(
            ProvisioningStep(
                phase="table_privileges",
                operation="revoke_schema_sequences",
                sql=(
                    f"REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA {schema} "
                    f"FROM {app_role}, {report_role}"
                ),
            )
        )
    for table, privileges in sorted(RUNTIME_TABLE_PRIVILEGES.items()):
        steps.append(
            ProvisioningStep(
                phase="table_privileges",
                operation="grant_runtime_table",
                sql=f"GRANT {privileges} ON TABLE {table} TO {app_role}",
            )
        )
    steps.append(
        ProvisioningStep(
            phase="table_privileges",
            operation="revoke_audit_mutation",
            sql=(
                "REVOKE UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER "
                f"ON TABLE audit.event FROM {app_role}, {report_role}"
            ),
        )
    )
    for table in REPORT_TABLE_PRIVILEGES:
        steps.append(
            ProvisioningStep(
                phase="reporting_privileges",
                operation="grant_report_table",
                sql=f"GRANT SELECT ON TABLE {table} TO {report_role}",
            )
        )
    for table, columns in sorted(REPORT_COLUMN_PRIVILEGES.items()):
        column_list = ", ".join(columns)
        steps.append(
            ProvisioningStep(
                phase="reporting_privileges",
                operation="grant_report_columns",
                sql=(f"GRANT SELECT ({column_list}) ON TABLE {table} TO {report_role}"),
            )
        )
    # Do not grant future tables implicitly to either role: every new migration
    # must add its explicit grants so privilege review remains visible in diff.
    for schema in ("iam", "org", "fiscal", "config", "mdm", "procurement", "inventory"):
        for role in (app_role, report_role):
            steps.append(
                ProvisioningStep(
                    phase="default_privileges",
                    operation="revoke_future_table_defaults",
                    sql=(
                        f"ALTER DEFAULT PRIVILEGES IN SCHEMA {schema} "
                        f"REVOKE ALL ON TABLES FROM {role}"
                    ),
                )
            )
    return tuple(steps)


def build_statements(
    app_role: str = DEFAULT_APP_ROLE,
    report_role: str = DEFAULT_REPORT_ROLE,
) -> tuple[str, ...]:
    """Return grant/revoke SQL strings for existing provisioning tests."""
    return tuple(step.sql for step in build_steps(app_role, report_role))


def validate_role_attributes(
    rows: list[Mapping[str, object]],
    *,
    expected_roles: Sequence[str] = (DEFAULT_APP_ROLE, DEFAULT_REPORT_ROLE),
) -> list[str]:
    """Return failures unless both roles exist with least-privilege attributes."""
    failures: list[str] = []
    by_name = {str(row["rolname"]): row for row in rows}
    expected = set(expected_roles)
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


_ROLE_SELECT = text(
    "SELECT rolname, rolsuper, rolcreatedb, rolcreaterole, rolbypassrls, "
    "rolinherit, rolcanlogin FROM pg_roles WHERE rolname = :name"
)
_CURRENT_USER_QUERY = text("SELECT current_user")
_ADMIN_OPTION_QUERY = text(
    "SELECT EXISTS ("
    "  SELECT 1 FROM pg_auth_members am"
    "  JOIN pg_roles r ON r.oid = am.roleid"
    "  JOIN pg_roles m ON m.oid = am.member"
    "  WHERE r.rolname = :role AND m.rolname = current_user"
    "    AND am.admin_option"
    ")"
)


def _role_snapshot(conn: Connection, role_name: str) -> RoleSnapshot:
    row = conn.execute(_ROLE_SELECT, {"name": role_name}).mappings().first()
    if row is None:
        return RoleSnapshot(name=role_name, exists=False)
    return RoleSnapshot(
        name=role_name,
        exists=True,
        rolsuper=bool(row["rolsuper"]),
        rolcreatedb=bool(row["rolcreatedb"]),
        rolcreaterole=bool(row["rolcreaterole"]),
        rolbypassrls=bool(row["rolbypassrls"]),
        rolinherit=bool(row["rolinherit"]),
        rolcanlogin=bool(row["rolcanlogin"]),
    )


def _current_role_snapshot(conn: Connection) -> RoleSnapshot:
    current_name = str(conn.execute(_CURRENT_USER_QUERY).scalar_one())
    snapshot = _role_snapshot(conn, current_name)
    if not snapshot.exists:
        raise ProvisioningError(
            phase="role_preflight",
            operation="inspect_current_role",
            detail="current database role snapshot unavailable",
        )
    return snapshot


def _has_admin_option(conn: Connection, target_role: str) -> bool:
    return bool(conn.execute(_ADMIN_OPTION_QUERY, {"role": target_role}).scalar_one())


def _roles_own_managed_objects(conn: Connection, roles: Sequence[str]) -> bool:
    if not roles:
        return False
    role_literals = ", ".join(_sql_literal(role) for role in roles)
    schema_literals = ", ".join(_sql_literal(schema) for schema in ("public", *SCHEMAS))
    owns = conn.execute(
        text(
            "SELECT EXISTS ("
            "  SELECT 1 FROM pg_class c"
            "  JOIN pg_namespace n ON n.oid = c.relnamespace"
            "  JOIN pg_roles r ON r.oid = c.relowner"
            f"  WHERE r.rolname IN ({role_literals})"
            f"    AND n.nspname IN ({schema_literals})"
            ") OR EXISTS ("
            "  SELECT 1 FROM pg_namespace n"
            "  JOIN pg_roles r ON r.oid = n.nspowner"
            f"  WHERE r.rolname IN ({role_literals})"
            f"    AND n.nspname IN ({schema_literals})"
            ")"
        )
    ).scalar_one()
    return bool(owns)


def _role_rows(conn: Connection, roles: Sequence[str]) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for role in roles:
        row = conn.execute(_ROLE_SELECT, {"name": role}).mappings().first()
        if row is not None:
            rows.append(dict(row))
    return rows


def provision_role_identities(
    conn: Connection,
    *,
    app_password: str,
    report_password: str,
    app_role: str = DEFAULT_APP_ROLE,
    report_role: str = DEFAULT_REPORT_ROLE,
) -> None:
    """Create or update only role identity/password fields with safe diagnostics."""
    _validate_role_name(app_role, label="app_role")
    _validate_role_name(report_role, label="report_role")
    if app_role == report_role:
        raise ProvisioningError(
            phase="configuration",
            operation="validate_role_names",
            detail="application and reporting role names must be distinct",
        )
    if not app_password:
        raise CredentialConfigError(
            "app role password must be set to a non-empty secret"
        )
    if not report_password:
        raise CredentialConfigError(
            "reporting role password must be set to a non-empty secret"
        )
    try:
        current = _current_role_snapshot(conn)
        snapshots = {
            app_role: _role_snapshot(conn, app_role),
            report_role: _role_snapshot(conn, report_role),
        }
        existing_names = [
            name for name, snapshot in snapshots.items() if snapshot.exists
        ]
        for role_name in existing_names:
            snapshot = snapshots[role_name]
            forbidden = snapshot.forbidden_attributes
            if forbidden:
                raise ProvisioningError(
                    phase="role_preflight",
                    operation="validate_existing_role_attributes",
                    detail=(
                        f"existing role {role_name} has forbidden attributes: "
                        + ", ".join(forbidden)
                        + "; refusing to modify"
                    ),
                )
        if existing_names and not current.rolsuper:
            for role_name in existing_names:
                if not _has_admin_option(conn, role_name):
                    raise ProvisioningError(
                        phase="role_preflight",
                        operation="verify_role_admin_option",
                        detail=(
                            f"current role {current.name} lacks ADMIN OPTION on "
                            f"existing role {role_name}; no changes made"
                        ),
                    )
        if existing_names and _roles_own_managed_objects(conn, existing_names):
            raise ProvisioningError(
                phase="role_preflight",
                operation="validate_role_object_ownership",
                detail=(
                    "existing application/reporting role owns managed database "
                    "objects; refusing to modify"
                ),
            )
    except ProvisioningError:
        raise
    except SQLAlchemyError as exc:
        raise ProvisioningError(
            phase="role_preflight",
            operation="inspect_existing_roles",
            sqlstate=_sqlstate(exc),
            detail=_database_error_detail(exc),
        ) from exc

    credentials = (
        (app_role, app_password),
        (report_role, report_password),
    )
    for role_name, password in credentials:
        step = build_role_identity_step(
            role_name,
            password,
            exists=snapshots[role_name].exists,
        )
        _execute_step(conn, step)

    try:
        rows = _role_rows(conn, (app_role, report_role))
    except SQLAlchemyError as exc:
        raise ProvisioningError(
            phase="role_validation",
            operation="inspect_provisioned_roles",
            sqlstate=_sqlstate(exc),
            detail=_database_error_detail(exc),
        ) from exc
    failures = validate_role_attributes(rows, expected_roles=(app_role, report_role))
    if failures:
        raise ProvisioningError(
            phase="role_validation",
            operation="verify_least_privilege_attributes",
            detail="; ".join(failures),
        )


def provision_roles(
    conn: Connection,
    *,
    app_password: str,
    report_password: str,
    app_role: str = DEFAULT_APP_ROLE,
    report_role: str = DEFAULT_REPORT_ROLE,
    apply_grants: bool = True,
) -> None:
    """Provision role identities and object privileges atomically in caller's transaction."""
    provision_role_identities(
        conn,
        app_password=app_password,
        report_password=report_password,
        app_role=app_role,
        report_role=report_role,
    )
    if not apply_grants:
        return
    for step in build_steps(app_role, report_role):
        _execute_step(conn, step)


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
                provision_roles(
                    conn,
                    app_password=passwords["pyrb_app"],
                    report_password=passwords["pyrb_report"],
                )
        except ProvisioningError as exc:
            sys.stderr.write(
                f"provisioning failed {exc.render()}; credentials are not shown\n"
            )
            return 1
        except SQLAlchemyError as exc:
            failure = ProvisioningError(
                phase="connection",
                operation="connect_or_transaction",
                sqlstate=_sqlstate(exc),
                detail=_database_error_detail(exc),
            )
            sys.stderr.write(
                f"provisioning failed {failure.render()}; credentials are not shown\n"
            )
            return 1
    finally:
        engine.dispose()
    sys.stdout.write("provisioned least-privilege roles: pyrb_app, pyrb_report\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
