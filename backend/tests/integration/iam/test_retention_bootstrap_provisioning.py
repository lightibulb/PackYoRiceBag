"""F04: retention capability must reach a real org admin via the REAL bootstrap.

Every prior retention authorization test constructed AuthorizationContext by
hand. That proves the CHECK, not the GRANT. This test drives the actual
installation bootstrap on a fresh database and resolves permissions through
resolve_permissions, so the positive case is a provisioned grant, not an inserted
row.

It also proves migration 0031 grants NOTHING: at fresh head, before bootstrap,
no role holds the capability.
"""

from __future__ import annotations

import os
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy import func, select

from pyrb.config import DatabaseSettings
from pyrb.modules.iam import AuthorizationDeniedError, resolve_permissions
from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.bootstrap import bootstrap_installation
from pyrb.modules.iam.infrastructure.models import (
    Membership,
    Permission,
    RolePermission,
    User,
)
from pyrb.modules.mdm.application import import_permissions as perms
from pyrb.modules.mdm.application.commands import imports
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.db import create_database_engine, create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = [pytest.mark.db, pytest.mark.security, pytest.mark.timeout(300)]
BACKEND = Path(__file__).resolve().parents[3]
RETENTION = perms.IMPORTS_RETENTION_MANAGE


def _alembic(url: str, *args: str) -> None:
    env = dict(os.environ, PYRB_DATABASE__URL=url)
    subprocess.run(  # noqa: S603 - fixed interpreter, no shell, no untrusted input
        [sys.executable, "-m", "alembic", *args],
        cwd=BACKEND,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )


@contextmanager
def _fresh_db(owner_url: str):
    name = f"pyrb_f04_{uuid7().hex[:12]}"
    admin = sa.create_engine(owner_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(sa.text(f'CREATE DATABASE "{name}"'))
    admin.dispose()
    url = owner_url.rsplit("/", 1)[0] + f"/{name}"
    engine = None
    try:
        _alembic(url, "upgrade", "head")
        engine = create_database_engine(DatabaseSettings(url=url))
        yield create_session_factory(engine)
    finally:
        if engine is not None:
            engine.dispose()
        admin = sa.create_engine(owner_url, isolation_level="AUTOCOMMIT")
        with admin.connect() as conn:
            conn.execute(sa.text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()


def _granted_role_count(session) -> int:
    return int(
        session.execute(
            select(func.count())
            .select_from(RolePermission)
            .join(Permission, Permission.id == RolePermission.permission_id)
            .where(Permission.code == RETENTION)
        ).scalar_one()
    )


def test_migration_grants_nothing_and_bootstrap_provisions_retention(
    privileged_pg_url,
) -> None:
    with _fresh_db(privileged_pg_url) as factory:
        # 1. Fresh head: the capability EXISTS but is granted to NO role.
        session = factory()
        try:
            exists = session.execute(
                select(func.count()).select_from(Permission).where(Permission.code == RETENTION)
            ).scalar_one()
            assert exists == 1, "capability must be registered by migration 0031"
            assert _granted_role_count(session) == 0, (
                "migration must not silently grant retention to any role"
            )
        finally:
            session.close()

        # 2. REAL bootstrap. Kwargs match the existing installation concurrency
        #    test; nothing is inserted by hand.
        login = f"f04-{uuid7()}@example.com"
        org_code = f"F04{uuid7().hex[:8].upper()}"
        bootstrap_installation(
            factory,
            login_identity=login,
            password="f04-bootstrap-password",
            display_name="F04 Owner",
            org_code=org_code,
            org_name="F04 Mill",
        )

        session = factory()
        try:
            admin = session.execute(select(User).where(User.login_identity == login)).scalar_one()
            org = session.execute(
                select(Organization).where(Organization.code == org_code)
            ).scalar_one()

            # 3. Resolution through the REAL authorization implementation.
            caps = resolve_permissions(session, admin.id, org.id)
            assert RETENTION in caps, (
                "org_admin bootstrap did not provision the retention capability"
            )
            assert _granted_role_count(session) >= 1

            # 4. Positive purge uses the RESOLVED caps, not a hand-picked set.
            admin_ctx = AuthorizationContext(user_id=admin.id, org_id=org.id, permissions=caps)
            outcome = imports.handle_purge_import_payloads(session, admin_ctx, older_than_days=30)
            assert outcome.rows_purged == 0  # nothing to purge; authority proven
        finally:
            session.close()


def test_member_without_grant_and_foreign_org_are_denied(privileged_pg_url) -> None:
    with _fresh_db(privileged_pg_url) as factory:
        login = f"f04b-{uuid7()}@example.com"
        org_code = f"F04B{uuid7().hex[:8].upper()}"
        bootstrap_installation(
            factory,
            login_identity=login,
            password="f04-bootstrap-password",
            display_name="F04 Owner",
            org_code=org_code,
            org_name="F04 Mill",
        )
        session = factory()
        try:
            admin = session.execute(select(User).where(User.login_identity == login)).scalar_one()
            org = session.execute(
                select(Organization).where(Organization.code == org_code)
            ).scalar_one()

            # Ordinary member: real membership, NO grant. Absence of a grant is
            # the condition under test, so nothing is inserted to fake success.
            member = User(
                id=uuid7(),
                login_identity=f"f04m-{uuid7()}@example.com",
                password_hash=hash_password("member-password"),
                display_name="Member",
                is_active=True,
            )
            session.add(member)
            session.flush()
            session.add(Membership(id=uuid7(), user_id=member.id, org_id=org.id, is_active=True))
            session.commit()

            member_caps = resolve_permissions(session, member.id, org.id)
            assert RETENTION not in member_caps
            member_ctx = AuthorizationContext(
                user_id=member.id, org_id=org.id, permissions=member_caps
            )
            with pytest.raises(AuthorizationDeniedError):
                imports.handle_purge_import_payloads(session, member_ctx, older_than_days=30)
            session.rollback()

            # Foreign organization: the admin has no authority there.
            other = Organization(
                id=uuid7(),
                code=f"F04X{uuid7().hex[:8].upper()}",
                name="Other Mill",
                status="active",
            )
            session.add(other)
            session.commit()
            foreign_caps = resolve_permissions(session, admin.id, other.id)
            assert RETENTION not in foreign_caps
            foreign_ctx = AuthorizationContext(
                user_id=admin.id, org_id=other.id, permissions=foreign_caps
            )
            with pytest.raises(AuthorizationDeniedError):
                imports.handle_purge_import_payloads(session, foreign_ctx, older_than_days=30)
            session.rollback()
        finally:
            session.close()
