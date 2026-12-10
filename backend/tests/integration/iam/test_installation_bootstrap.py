# P1R-2 P3: one-time, atomic, audited installation. Real PostgreSQL.
# Each test builds its OWN fresh database through the real Alembic chain,
# so pre-install scenarios are deterministic (no skips, no shared-state order).
from __future__ import annotations

import os
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy import select

from pyrb.config import DatabaseSettings
from pyrb.modules.iam.application.authorization import (
    resolve_permissions,
    resolve_platform_permissions,
)
from pyrb.modules.iam.bootstrap import bootstrap_installation, bootstrap_platform_admin
from pyrb.modules.iam.domain.errors import (
    BootstrapStateInvalidError,
    InstallationAlreadyCompleteError,
)
from pyrb.modules.iam.infrastructure.models import InstallationState, Role, User
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.audit.catalogue import IAM_BOOTSTRAP_INSTALLATION
from pyrb.platform.audit.models import AuditEvent
from pyrb.platform.db import create_database_engine, create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = [pytest.mark.db, pytest.mark.timeout(240)]

BACKEND = Path(__file__).resolve().parents[3]


def _alembic(url: str, *args: str) -> None:
    env = dict(os.environ, PYRB_DATABASE__URL=url)
    # Fixed interpreter + module invocation: no shell, no untrusted input.
    subprocess.run(  # noqa: S603
        [sys.executable, "-m", "alembic", *args],
        cwd=BACKEND,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )


@contextmanager
def _fresh_db(owner_url: str):
    name = f"pyrb_install_{uuid7().hex[:12]}"
    admin = sa.create_engine(owner_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(sa.text(f"CREATE DATABASE {name}"))
    admin.dispose()
    url = owner_url.rsplit("/", 1)[0] + f"/{name}"
    engine = None
    try:
        _alembic(url, "upgrade", "head")
        engine = create_database_engine(DatabaseSettings(url=url))
        yield create_session_factory(engine), url
    finally:
        if engine is not None:
            engine.dispose()
        admin = sa.create_engine(owner_url, isolation_level="AUTOCOMMIT")
        with admin.connect() as c:
            c.execute(sa.text(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)"))
        admin.dispose()


def _install(factory, login="owner@example.com", code="MILL01"):
    return bootstrap_installation(
        factory,
        login_identity=login,
        password="install-password",
        display_name="Owner",
        org_code=code,
        org_name="My Mill",
    )


def test_first_installation_succeeds_and_is_audited(privileged_pg_url) -> None:
    with _fresh_db(privileged_pg_url) as (factory, _url):
        assert _install(factory) == "installation ready"
        s = factory()
        try:
            state = s.get(InstallationState, 1)
            assert state is not None
            assert resolve_platform_permissions(s, state.admin_user_id)
            assert resolve_permissions(s, state.admin_user_id, state.organization_id)
            events = (
                s.execute(
                    select(AuditEvent).where(
                        AuditEvent.action == IAM_BOOTSTRAP_INSTALLATION,
                        AuditEvent.org_id == state.organization_id,
                    )
                )
                .scalars()
                .all()
            )
            assert len(events) == 1
            assert events[0].actor_type == "system"
            assert "password" not in str(events[0].metadata_)
        finally:
            s.close()


def test_repeat_same_login_is_strict_noop(privileged_pg_url) -> None:
    with _fresh_db(privileged_pg_url) as (factory, _url):
        _install(factory)
        assert _install(factory) == "already installed"


def test_repeat_different_login_refused(privileged_pg_url) -> None:
    with _fresh_db(privileged_pg_url) as (factory, _url):
        _install(factory)
        with pytest.raises(InstallationAlreadyCompleteError):
            _install(factory, login=f"evil-{uuid7()}@example.com")
        s = factory()
        try:
            users = s.execute(select(User)).scalars().all()
            assert len(users) == 1
        finally:
            s.close()


def test_existing_org_without_state_refused(privileged_pg_url) -> None:
    with _fresh_db(privileged_pg_url) as (factory, _url):
        s = factory()
        try:
            s.add(Organization(id=uuid7(), code="LEG", name="Legacy", status="active"))
            s.commit()
        finally:
            s.close()
        with pytest.raises(BootstrapStateInvalidError):
            _install(factory, code="LEG")


def test_existing_user_without_state_refused(privileged_pg_url) -> None:
    from pyrb.modules.iam.application.auth_service import hash_password

    with _fresh_db(privileged_pg_url) as (factory, _url):
        s = factory()
        try:
            s.add(
                User(
                    id=uuid7(),
                    login_identity="owner@example.com",
                    password_hash=hash_password("x-password"),
                    display_name="Legacy",
                    is_active=True,
                )
            )
            s.commit()
        finally:
            s.close()
        with pytest.raises(BootstrapStateInvalidError):
            _install(factory)


def test_role_with_wrong_flags_refused(privileged_pg_url) -> None:
    with _fresh_db(privileged_pg_url) as (factory, _url):
        s = factory()
        try:
            s.add(
                Role(
                    id=uuid7(),
                    org_id=None,
                    name="org_admin",
                    description="",
                    is_system=False,
                    is_platform=False,
                    is_active=True,
                )
            )
            s.commit()
        finally:
            s.close()
        with pytest.raises(BootstrapStateInvalidError):
            _install(factory)


def test_missing_permission_fails_and_rolls_back_everything(privileged_pg_url, monkeypatch) -> None:
    from pyrb.modules.iam.infrastructure.authorization_repositories import PermissionRepository

    original = PermissionRepository.by_codes

    def partial(self, codes):
        return original(self, frozenset(list(codes)[:-1])) if codes else []

    with _fresh_db(privileged_pg_url) as (factory, _url):
        monkeypatch.setattr(PermissionRepository, "by_codes", partial)
        with pytest.raises(BootstrapStateInvalidError):
            _install(factory)
        monkeypatch.undo()
        s = factory()
        try:
            assert s.execute(select(Organization)).scalars().all() == []
            assert s.get(InstallationState, 1) is None
        finally:
            s.close()


def test_audit_failure_rolls_back_and_retry_succeeds(privileged_pg_url, monkeypatch) -> None:
    from pyrb.platform.audit.service import AuditRecorder

    def boom(self, spec):
        raise RuntimeError("injected audit failure")

    with _fresh_db(privileged_pg_url) as (factory, _url):
        monkeypatch.setattr(AuditRecorder, "record", boom)
        with pytest.raises(RuntimeError):
            _install(factory)
        monkeypatch.undo()
        s = factory()
        try:
            assert s.execute(select(Organization)).scalars().all() == []
            assert s.get(InstallationState, 1) is None
        finally:
            s.close()
        assert _install(factory) == "installation ready"


def test_post_install_platform_extension_requires_confirmation(privileged_pg_url) -> None:
    with _fresh_db(privileged_pg_url) as (factory, _url):
        _install(factory)
        s = factory()
        try:
            org_id = s.get(InstallationState, 1).organization_id
        finally:
            s.close()
        login = f"extra-{uuid7()}@example.com"
        with pytest.raises(InstallationAlreadyCompleteError):
            bootstrap_platform_admin(
                factory,
                login_identity=login,
                password="pw12345678",
                display_name="Extra",
                org_id=org_id,
            )
        assert (
            bootstrap_platform_admin(
                factory,
                login_identity=login,
                password="pw12345678",
                display_name="Extra",
                org_id=org_id,
                confirm_extension=True,
            )
            == "platform admin ready"
        )
