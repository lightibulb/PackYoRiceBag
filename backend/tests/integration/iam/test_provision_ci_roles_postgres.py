"""PostgreSQL proof for repeatable least-privilege role provisioning.

These tests run against real PostgreSQL with the same non-superuser constraints
as Render-managed PostgreSQL: the provisioning identity has CREATEROLE but not
SUPERUSER, and repeated deploys must update passwords without trying to change
superuser-only role attributes.
"""

from __future__ import annotations

import importlib.util
import secrets
import sys
import uuid
from pathlib import Path
from types import ModuleType

import pytest
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url

from pyrb.config import DatabaseSettings
from pyrb.platform.db import create_database_engine

SCRIPT = Path(__file__).resolve().parents[4] / "scripts" / "provision_ci_roles.py"
pytestmark = [pytest.mark.db, pytest.mark.timeout(120)]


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


def _unique_role(prefix: str = "pyrb_prov") -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def _password() -> str:
    return secrets.token_urlsafe(24)


def _create_role(
    engine: Engine,
    role: str,
    password: str,
    *,
    attributes: str = "LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOINHERIT",
) -> None:
    literal = "'" + password.replace("'", "''") + "'"
    with engine.begin() as conn:
        conn.exec_driver_sql(f"CREATE ROLE {role} PASSWORD {literal} {attributes}")


def _drop_roles(engine: Engine, *roles: str) -> None:
    with engine.begin() as conn:
        for role in roles:
            exists = conn.execute(
                text("SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :name)"),
                {"name": role},
            ).scalar_one()
            if exists:
                conn.exec_driver_sql(f'DROP ROLE "{role}"')


def _role_attributes(engine: Engine, role: str) -> dict[str, object]:
    with engine.connect() as conn:
        row = (
            conn.execute(
                text(
                    "SELECT rolsuper, rolcreatedb, rolcreaterole, rolbypassrls, "
                    "rolinherit, rolcanlogin FROM pg_roles WHERE rolname = :name"
                ),
                {"name": role},
            )
            .mappings()
            .one()
        )
        return dict(row)


def _engine_for_role(privileged_pg_url: str, role: str, password: str) -> Engine:
    url = make_url(privileged_pg_url).set(
        drivername="postgresql+psycopg",
        username=role,
        password=password,
    )
    return create_engine(url, hide_parameters=True)


def _role_exists(engine: Engine, role: str) -> bool:
    with engine.connect() as conn:
        return bool(
            conn.execute(
                text("SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :name)"),
                {"name": role},
            ).scalar_one()
        )


@pytest.mark.db
def test_fresh_and_repeated_provisioning_as_non_superuser_createrole(
    privileged_engine: Engine,
    privileged_pg_url: str,
    provision_script: ModuleType,
) -> None:
    owner_role = _unique_role("pyrb_owner_sim")
    app_role = _unique_role("pyrb_app_sim")
    report_role = _unique_role("pyrb_report_sim")
    owner_pw = _password()
    app_pw = _password()
    report_pw = _password()
    owner_engine: Engine | None = None
    app_engine: Engine | None = None
    report_engine: Engine | None = None
    try:
        _create_role(
            privileged_engine,
            owner_role,
            owner_pw,
            attributes=("LOGIN NOSUPERUSER NOCREATEDB CREATEROLE NOBYPASSRLS NOINHERIT"),
        )
        owner_engine = _engine_for_role(privileged_pg_url, owner_role, owner_pw)

        with owner_engine.begin() as conn:
            provision_script.provision_role_identities(
                conn,
                app_password=app_pw,
                report_password=report_pw,
                app_role=app_role,
                report_role=report_role,
            )
        for role in (app_role, report_role):
            attrs = _role_attributes(privileged_engine, role)
            assert attrs == {
                "rolsuper": False,
                "rolcreatedb": False,
                "rolcreaterole": False,
                "rolbypassrls": False,
                "rolinherit": False,
                "rolcanlogin": True,
            }

        # This second run is the exact deployment path that failed with
        # SQLSTATE 42501 on Render before the fix.
        with owner_engine.begin() as conn:
            provision_script.provision_role_identities(
                conn,
                app_password=app_pw,
                report_password=report_pw,
                app_role=app_role,
                report_role=report_role,
            )

        app_engine = _engine_for_role(privileged_pg_url, app_role, app_pw)
        with app_engine.connect() as conn:
            assert conn.execute(text("SELECT current_user")).scalar_one() == app_role
        report_engine = _engine_for_role(privileged_pg_url, report_role, report_pw)
        with report_engine.connect() as conn:
            assert conn.execute(text("SELECT current_user")).scalar_one() == report_role
    finally:
        for engine in (app_engine, report_engine, owner_engine):
            if engine is not None:
                engine.dispose()
        _drop_roles(privileged_engine, app_role, report_role, owner_role)


@pytest.mark.db
def test_existing_role_with_forbidden_attribute_is_rejected_before_mutation(
    privileged_engine: Engine,
    provision_script: ModuleType,
) -> None:
    app_role = _unique_role("pyrb_bad_app")
    report_role = _unique_role("pyrb_bad_report")
    password = _password()
    try:
        _create_role(
            privileged_engine,
            app_role,
            password,
            attributes=("LOGIN NOSUPERUSER CREATEDB NOCREATEROLE NOBYPASSRLS NOINHERIT"),
        )
        with (
            pytest.raises(provision_script.ProvisioningError) as caught,
            privileged_engine.begin() as conn,
        ):
            provision_script.provision_role_identities(
                conn,
                app_password=_password(),
                report_password=_password(),
                app_role=app_role,
                report_role=report_role,
            )
        error = caught.value
        assert error.phase == "role_preflight"
        assert error.operation == "validate_existing_role_attributes"
        assert "CREATEDB" in error.detail
        assert password not in str(error)
        assert not _role_exists(privileged_engine, report_role)
        assert _role_attributes(privileged_engine, app_role)["rolcreatedb"] is True
    finally:
        _drop_roles(privileged_engine, app_role, report_role)


@pytest.mark.db
def test_existing_role_without_admin_option_is_rejected_before_mutation(
    privileged_engine: Engine,
    privileged_pg_url: str,
    provision_script: ModuleType,
) -> None:
    owner_role = _unique_role("pyrb_owner_no_admin")
    app_role = _unique_role("pyrb_unowned_app")
    report_role = _unique_role("pyrb_unowned_report")
    owner_pw = _password()
    owner_engine: Engine | None = None
    try:
        _create_role(
            privileged_engine,
            owner_role,
            owner_pw,
            attributes=("LOGIN NOSUPERUSER NOCREATEDB CREATEROLE NOBYPASSRLS NOINHERIT"),
        )
        _create_role(privileged_engine, app_role, _password())
        owner_engine = _engine_for_role(privileged_pg_url, owner_role, owner_pw)
        with (
            pytest.raises(provision_script.ProvisioningError) as caught,
            owner_engine.begin() as conn,
        ):
            provision_script.provision_role_identities(
                conn,
                app_password=_password(),
                report_password=_password(),
                app_role=app_role,
                report_role=report_role,
            )
        error = caught.value
        assert error.phase == "role_preflight"
        assert error.operation == "verify_role_admin_option"
        assert app_role in error.detail
        assert not _role_exists(privileged_engine, report_role)
    finally:
        if owner_engine is not None:
            owner_engine.dispose()
        _drop_roles(privileged_engine, app_role, report_role, owner_role)


@pytest.mark.db
def test_insufficient_privilege_reports_phase_sqlstate_and_no_credentials(
    privileged_engine: Engine,
    privileged_pg_url: str,
    provision_script: ModuleType,
) -> None:
    owner_role = _unique_role("pyrb_no_createrole")
    app_role = _unique_role("pyrb_no_priv_app")
    report_role = _unique_role("pyrb_no_priv_report")
    owner_pw = _password()
    app_pw = _password()
    report_pw = _password()
    owner_engine: Engine | None = None
    try:
        _create_role(
            privileged_engine,
            owner_role,
            owner_pw,
            attributes=("LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOINHERIT"),
        )
        owner_engine = _engine_for_role(privileged_pg_url, owner_role, owner_pw)
        with (
            pytest.raises(provision_script.ProvisioningError) as caught,
            owner_engine.begin() as conn,
        ):
            provision_script.provision_role_identities(
                conn,
                app_password=app_pw,
                report_password=report_pw,
                app_role=app_role,
                report_role=report_role,
            )
        error = caught.value
        assert error.phase == "role_create"
        assert error.operation == "create_least_privilege_role"
        assert error.sqlstate == "42501"
        assert "permission denied" in error.detail.lower()
        rendered = error.render()
        assert app_pw not in rendered
        assert report_pw not in rendered
        assert "PASSWORD" not in rendered
        assert not _role_exists(privileged_engine, app_role)
        assert not _role_exists(privileged_engine, report_role)
    finally:
        if owner_engine is not None:
            owner_engine.dispose()
        _drop_roles(privileged_engine, app_role, report_role, owner_role)


@pytest.mark.db
def test_existing_role_owning_managed_object_is_rejected(
    privileged_engine: Engine,
    provision_script: ModuleType,
) -> None:
    app_role = _unique_role("pyrb_owner_app")
    report_role = _unique_role("pyrb_owner_report")
    table = f"public.pyrb_prov_owned_{uuid.uuid4().hex[:10]}"
    try:
        _create_role(privileged_engine, app_role, _password())
        with privileged_engine.begin() as conn:
            conn.exec_driver_sql(f"CREATE TABLE {table} (id integer)")
            conn.exec_driver_sql(f"ALTER TABLE {table} OWNER TO {app_role}")
        with (
            pytest.raises(provision_script.ProvisioningError) as caught,
            privileged_engine.begin() as conn,
        ):
            provision_script.provision_role_identities(
                conn,
                app_password=_password(),
                report_password=_password(),
                app_role=app_role,
                report_role=report_role,
            )
        error = caught.value
        assert error.phase == "role_preflight"
        assert error.operation == "validate_role_object_ownership"
        assert not _role_exists(privileged_engine, report_role)
    finally:
        with privileged_engine.begin() as conn:
            conn.exec_driver_sql(f"DROP TABLE IF EXISTS {table}")
        _drop_roles(privileged_engine, app_role, report_role)


@pytest.mark.db
def test_partial_provisioning_failure_rolls_back_roles_and_reports_phase(
    privileged_engine: Engine,
    privileged_pg_url: str,
    provision_script: ModuleType,
) -> None:
    database = f"pyrb_prov_partial_{uuid.uuid4().hex[:10]}"
    app_role = _unique_role("pyrb_partial_app")
    report_role = _unique_role("pyrb_partial_report")
    app_pw = _password()
    report_pw = _password()
    admin_url = make_url(privileged_pg_url).set(database="postgres")
    admin_engine = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    temp_engine: Engine | None = None
    try:
        with admin_engine.connect() as conn:
            conn.exec_driver_sql(f'CREATE DATABASE "{database}"')
        temp_url = make_url(privileged_pg_url).set(
            drivername="postgresql+psycopg",
            database=database,
        )
        temp_engine = create_database_engine(
            DatabaseSettings(url=temp_url.render_as_string(hide_password=False))
        )
        with (
            pytest.raises(provision_script.ProvisioningError) as caught,
            temp_engine.begin() as conn,
        ):
            provision_script.provision_roles(
                conn,
                app_password=app_pw,
                report_password=report_pw,
                app_role=app_role,
                report_role=report_role,
            )
        error = caught.value
        assert error.phase == "schema_privileges"
        assert error.operation == "revoke_schema_all"
        assert error.sqlstate is not None
        assert error.sqlstate != "42501"
        assert app_pw not in error.render()
        assert report_pw not in error.render()
        assert not _role_exists(privileged_engine, app_role)
        assert not _role_exists(privileged_engine, report_role)
    finally:
        if temp_engine is not None:
            temp_engine.dispose()
        with admin_engine.connect() as conn:
            conn.exec_driver_sql(f'DROP DATABASE IF EXISTS "{database}"')
        admin_engine.dispose()
        _drop_roles(privileged_engine, app_role, report_role)
