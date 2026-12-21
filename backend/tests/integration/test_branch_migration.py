"""D12 B4: migration 0033 preserves organization authority without widening.

Real PostgreSQL. Owner role is needed only to create/drop the scratch databases.
Covers:
- Fresh database: 0033 creates branch schema with no implicit branch authority.
- Populated 0032 database: upgrade to head leaves every existing grant
  organization-scoped (branch_id NULL), resolves the exact same organization
  permission set, and never turns org-scoped grants into branch authority.
"""

from __future__ import annotations

import os
import subprocess
import sys
import uuid
from contextlib import contextmanager
from pathlib import Path

import pytest
import sqlalchemy as sa

from pyrb.config import DatabaseSettings
from pyrb.modules.iam.application.authorization import (
    authorize_branch,
    resolve_branch_permissions,
    resolve_permissions,
)
from pyrb.modules.iam.domain.errors import AuthorizationDeniedError
from pyrb.modules.iam.infrastructure.authorization_repositories import PermissionRepository
from pyrb.modules.iam.infrastructure.models import (
    Grant,
    Membership,
    Role,
    RolePermission,
    User,
    UserBranchAssignment,
)
from pyrb.modules.org.infrastructure.models import Branch, Organization
from pyrb.platform.db import create_database_engine, create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = [pytest.mark.db, pytest.mark.legacy_upgrade, pytest.mark.timeout(300)]

BACKEND = Path(__file__).resolve().parents[2]
DB_NAME = "pyrb_branch_migration_check"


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
def _scratch_database(privileged_pg_url: str):
    owner = sa.create_engine(privileged_pg_url, isolation_level="AUTOCOMMIT")
    with owner.connect() as c:
        c.execute(sa.text(f"DROP DATABASE IF EXISTS {DB_NAME} WITH (FORCE)"))
        c.execute(sa.text(f"CREATE DATABASE {DB_NAME}"))
    owner.dispose()
    url = privileged_pg_url.rsplit("/", 1)[0] + f"/{DB_NAME}"
    try:
        yield url
    finally:
        owner = sa.create_engine(privileged_pg_url, isolation_level="AUTOCOMMIT")
        with owner.connect() as c:
            c.execute(sa.text(f"DROP DATABASE IF EXISTS {DB_NAME} WITH (FORCE)"))
        owner.dispose()


def _session(url: str):
    engine = create_database_engine(DatabaseSettings(url=url))
    factory = create_session_factory(engine)
    return engine, factory()


def test_fresh_database_0033_creates_branch_schema_without_branch_authority(
    privileged_pg_url,
) -> None:
    with _scratch_database(privileged_pg_url) as url:
        _alembic(url, "upgrade", "0033")

        engine = sa.create_engine(url)
        try:
            with engine.connect() as c:
                assert (
                    c.execute(sa.text("SELECT version_num FROM alembic_version")).scalar_one()
                    == "0033"
                )
                assert (
                    c.execute(
                        sa.text(
                            "SELECT count(*) FROM information_schema.tables "
                            "WHERE table_schema = 'iam' AND table_name = 'user_branch_assignment'"
                        )
                    ).scalar_one()
                    == 1
                )
                assert (
                    c.execute(
                        sa.text(
                            "SELECT is_nullable FROM information_schema.columns "
                            "WHERE table_schema = 'iam' AND table_name = 'grant' "
                            "AND column_name = 'branch_id'"
                        )
                    ).scalar_one()
                    == "YES"
                )
                constraints = {
                    r[0]
                    for r in c.execute(
                        sa.text(
                            "SELECT conname FROM pg_constraint WHERE conname IN ("
                            "'fk_grant_branch_org','fk_user_branch_assignment_branch_org')"
                        )
                    ).all()
                }
                assert constraints == {
                    "fk_grant_branch_org",
                    "fk_user_branch_assignment_branch_org",
                }
                indexes = {
                    r[0]
                    for r in c.execute(
                        sa.text(
                            "SELECT indexname FROM pg_indexes WHERE schemaname = 'iam' "
                            "AND indexname IN ('uq_grant_active_branch',"
                            "'uq_user_branch_assignment_active')"
                        )
                    ).all()
                }
                assert indexes == {
                    "uq_grant_active_branch",
                    "uq_user_branch_assignment_active",
                }
                assert (
                    c.execute(
                        sa.text("SELECT count(*) FROM iam.user_branch_assignment")
                    ).scalar_one()
                    == 0
                )
                assert (
                    c.execute(
                        sa.text("SELECT count(*) FROM iam.grant WHERE branch_id IS NOT NULL")
                    ).scalar_one()
                    == 0
                )
                branch_codes = {
                    r[0]
                    for r in c.execute(
                        sa.text(
                            "SELECT code FROM iam.permission WHERE code IN ("
                            "'iam:branches.assign','iam:branches.revoke',"
                            "'config:branch.read','config:branch.update')"
                        )
                    ).all()
                }
                assert branch_codes == {
                    "iam:branches.assign",
                    "iam:branches.revoke",
                    "config:branch.read",
                    "config:branch.update",
                }
        finally:
            engine.dispose()

        engine, session = _session(url)
        try:
            org = Organization(id=uuid7(), code=f"o-{uuid7()}", name="Org")
            branch = Branch(
                id=uuid7(),
                organization_id=org.id,
                code=f"b-{uuid7()}",
                name="Branch",
                status="active",
            )
            user = User(
                id=uuid7(),
                login_identity=f"u-{uuid7()}@example.com",
                password_hash="x",
                display_name="User",
                is_active=True,
            )
            role = Role(
                id=uuid7(),
                org_id=org.id,
                name=f"r-{uuid7()}",
                description="org role with branch capability codes",
                is_system=False,
                is_platform=False,
                is_active=True,
            )
            membership = Membership(id=uuid7(), user_id=user.id, org_id=org.id, is_active=True)
            session.add(org)
            session.flush()
            session.add_all([branch, user])
            session.flush()
            session.add_all([role, membership])
            session.flush()
            perms = PermissionRepository(session).by_codes(
                frozenset({"config:branch.read", "config:branch.update"})
            )
            assert len(perms) == 2
            session.add_all(
                RolePermission(id=uuid7(), role_id=role.id, permission_id=p.id) for p in perms
            )
            # Organization-scoped grant (branch_id NULL) holding branch capability codes.
            session.add(
                Grant(
                    id=uuid7(),
                    org_id=org.id,
                    membership_id=membership.id,
                    role_id=role.id,
                    branch_id=None,
                )
            )
            session.commit()

            assert resolve_permissions(session, user.id, org.id) == frozenset(
                {"config:branch.read", "config:branch.update"}
            )
            assert resolve_branch_permissions(session, user.id, org.id, branch.id) == frozenset()
            with pytest.raises(AuthorizationDeniedError):
                authorize_branch(
                    session,
                    user_id=user.id,
                    org_id=org.id,
                    branch_id=branch.id,
                    permission="config:branch.read",
                )

            # Even with an active assignment, org-scoped grants never confer branch scope.
            session.add(
                UserBranchAssignment(
                    id=uuid7(),
                    user_id=user.id,
                    branch_id=branch.id,
                    org_id=org.id,
                    is_active=True,
                )
            )
            session.commit()
            assert resolve_branch_permissions(session, user.id, org.id, branch.id) == frozenset()
            with pytest.raises(AuthorizationDeniedError):
                authorize_branch(
                    session,
                    user_id=user.id,
                    org_id=org.id,
                    branch_id=branch.id,
                    permission="config:branch.read",
                )
        finally:
            session.close()
            engine.dispose()


def test_populated_0032_upgrade_preserves_org_authority_without_branch_widening(
    privileged_pg_url,
) -> None:
    with _scratch_database(privileged_pg_url) as url:
        _alembic(url, "upgrade", "0032")
        engine = sa.create_engine(url)
        ids = {
            k: str(uuid.uuid4())
            for k in (
                "u1",
                "u2",
                "org",
                "br",
                "r_org",
                "r_sys",
                "r_plat",
                "m1",
                "g_org",
                "g_sys",
                "g_plat",
            )
        }
        try:
            with engine.begin() as c:
                c.execute(
                    sa.text(
                        "INSERT INTO iam.user (id, login_identity, password_hash, display_name, "
                        "is_active) VALUES (:id, :li, 'x', 'U', true), (:id2, :li2, 'x', 'U', true)"
                    ),
                    {
                        "id": ids["u1"],
                        "li": "b4a@example.com",
                        "id2": ids["u2"],
                        "li2": "b4b@example.com",
                    },
                )
                c.execute(
                    sa.text(
                        "INSERT INTO org.organization (id, code, name) VALUES (:id, 'B4', 'B4')"
                    ),
                    {"id": ids["org"]},
                )
                c.execute(
                    sa.text(
                        "INSERT INTO org.branch (id, organization_id, code, name) "
                        "VALUES (:id, :o, 'B4-B1', 'B4 Branch')"
                    ),
                    {"id": ids["br"], "o": ids["org"]},
                )
                # Custom org role holding organization + branch capability codes.
                c.execute(
                    sa.text(
                        "INSERT INTO iam.role (id, org_id, name, is_system, is_platform) "
                        "VALUES (:id, :o, 'legacy_config_role', false, false)"
                    ),
                    {"id": ids["r_org"], "o": ids["org"]},
                )
                # System org role mirroring bootstrap's org_admin scope (non-platform).
                c.execute(
                    sa.text(
                        "INSERT INTO iam.role (id, org_id, name, is_system, is_platform) "
                        "VALUES (:id, NULL, 'legacy_org_admin', true, false)"
                    ),
                    {"id": ids["r_sys"]},
                )
                # Platform role must remain platform-only after upgrade.
                c.execute(
                    sa.text(
                        "INSERT INTO iam.role (id, org_id, name, is_system, is_platform) "
                        "VALUES (:id, NULL, 'legacy_platform_admin', true, true)"
                    ),
                    {"id": ids["r_plat"]},
                )
                role_perms = {
                    "r_org": (
                        "config:branch.read",
                        "config:branch.update",
                        "config:organization.read",
                        "iam:users.read",
                    ),
                    "r_sys": (
                        "config:branch.read",
                        "config:branch.update",
                        "config:organization.read",
                    ),
                    "r_plat": ("iam:platform.users.deactivate",),
                }
                role_ids = {"r_org": ids["r_org"], "r_sys": ids["r_sys"], "r_plat": ids["r_plat"]}
                for rkey, codes in role_perms.items():
                    for code in codes:
                        perm_id = c.execute(
                            sa.text("SELECT id FROM iam.permission WHERE code = :c"),
                            {"c": code},
                        ).scalar_one()
                        c.execute(
                            sa.text(
                                "INSERT INTO iam.role_permission (id, role_id, permission_id) "
                                "VALUES (:id, :r, :p)"
                            ),
                            {"id": str(uuid.uuid4()), "r": role_ids[rkey], "p": str(perm_id)},
                        )
                c.execute(
                    sa.text(
                        "INSERT INTO iam.membership (id, user_id, org_id) VALUES (:id, :u, :o)"
                    ),
                    {"id": ids["m1"], "u": ids["u1"], "o": ids["org"]},
                )
                for gkey, rkey in (
                    ("g_org", "r_org"),
                    ("g_sys", "r_sys"),
                    ("g_plat", "r_plat"),
                ):
                    c.execute(
                        sa.text(
                            "INSERT INTO iam.grant (id, org_id, membership_id, role_id) "
                            "VALUES (:id, :o, :m, :r)"
                        ),
                        {
                            "id": ids[gkey],
                            "o": ids["org"],
                            "m": ids["m1"],
                            "r": ids[rkey],
                        },
                    )
                c.execute(
                    sa.text(
                        "INSERT INTO config.setting_value "
                        "(id, key, scope, organization_id, branch_id, value, version) VALUES "
                        "(:id1, 'org.default_timezone', 'branch', :o, :b, "
                        "CAST(:v1 AS jsonb), 1), "
                        "(:id2, 'org.default_currency', 'organization', :o, NULL, "
                        "CAST(:v2 AS jsonb), 2)"
                    ),
                    {
                        "id1": str(uuid.uuid4()),
                        "id2": str(uuid.uuid4()),
                        "o": ids["org"],
                        "b": ids["br"],
                        "v1": '"Asia/Dubai"',
                        "v2": '"USD"',
                    },
                )

                expected_org_codes = {
                    r[0]
                    for r in c.execute(
                        sa.text(
                            "SELECT DISTINCT p.code FROM iam.permission p "
                            "JOIN iam.role_permission rp ON rp.permission_id = p.id "
                            "JOIN iam.role r ON r.id = rp.role_id "
                            "JOIN iam.grant g ON g.role_id = r.id "
                            "JOIN iam.membership m ON m.id = g.membership_id "
                            "WHERE m.user_id = :u AND m.org_id = :o AND m.is_active "
                            "AND g.org_id = :o AND g.revoked_at IS NULL "
                            "AND r.is_active AND NOT r.is_platform AND p.is_active "
                            "AND p.code NOT LIKE 'iam:platform.%' "
                            "AND (r.org_id IS NULL OR r.org_id = :o)"
                        ),
                        {"u": ids["u1"], "o": ids["org"]},
                    ).all()
                }
                assert "config:branch.read" in expected_org_codes
                assert "config:branch.update" in expected_org_codes
                assert "iam:platform.users.deactivate" not in expected_org_codes
                before_grants = {
                    str(r[0]): (str(r[1]), str(r[2]), str(r[3]))
                    for r in c.execute(
                        sa.text("SELECT id, org_id, membership_id, role_id FROM iam.grant")
                    ).all()
                }
                before_mappings = c.execute(
                    sa.text("SELECT count(*) FROM iam.role_permission")
                ).scalar_one()
                before_permission_codes = {
                    r[0] for r in c.execute(sa.text("SELECT code FROM iam.permission")).all()
                }
        finally:
            engine.dispose()

        _alembic(url, "upgrade", "0033")

        engine = sa.create_engine(url)
        try:
            with engine.begin() as c:
                assert (
                    c.execute(sa.text("SELECT version_num FROM alembic_version")).scalar_one()
                    == "0033"
                )
                # Every pre-existing grant stayed organization-scoped.
                after_grants = {
                    str(r[0]): (str(r[1]), str(r[2]), str(r[3]))
                    for r in c.execute(
                        sa.text(
                            "SELECT id, org_id, membership_id, role_id FROM iam.grant "
                            "WHERE branch_id IS NULL"
                        )
                    ).all()
                }
                assert after_grants == before_grants
                assert (
                    c.execute(
                        sa.text("SELECT count(*) FROM iam.grant WHERE branch_id IS NOT NULL")
                    ).scalar_one()
                    == 0
                )
                assert (
                    c.execute(
                        sa.text("SELECT count(*) FROM iam.user_branch_assignment")
                    ).scalar_one()
                    == 0
                )
                # No existing role gained any new permission mapping.
                assert (
                    c.execute(sa.text("SELECT count(*) FROM iam.role_permission")).scalar_one()
                    == before_mappings
                )
                # Permission rows preserved; only the two assignment codes were added.
                after_permission_codes = {
                    r[0] for r in c.execute(sa.text("SELECT code FROM iam.permission")).all()
                }
                assert before_permission_codes <= after_permission_codes
                assert after_permission_codes - before_permission_codes == {
                    "iam:branches.assign",
                    "iam:branches.revoke",
                }
                # Existing config rows untouched by the IAM migration.
                config_rows = {
                    r[0]: (r[1], r[2])
                    for r in c.execute(
                        sa.text(
                            "SELECT key, scope, value FROM config.setting_value WHERE key IN "
                            "('org.default_timezone','org.default_currency')"
                        )
                    ).all()
                }
                assert config_rows == {
                    "org.default_timezone": ("branch", "Asia/Dubai"),
                    "org.default_currency": ("organization", "USD"),
                }

            engine2, session = _session(url)
            try:
                org_id = uuid.UUID(ids["org"])
                branch_id = uuid.UUID(ids["br"])
                user_id = uuid.UUID(ids["u1"])
                # Organization authority resolves exactly as before the upgrade.
                assert resolve_permissions(session, user_id, org_id) == frozenset(
                    expected_org_codes
                )
                # No branch authority exists after upgrade (no assignment/grant).
                assert (
                    resolve_branch_permissions(session, user_id, org_id, branch_id) == frozenset()
                )

                # Adding assignment alone still grants nothing from org-scoped grants.
                session.add(
                    UserBranchAssignment(
                        id=uuid7(),
                        user_id=user_id,
                        branch_id=branch_id,
                        org_id=org_id,
                        is_active=True,
                    )
                )
                session.commit()
                assert (
                    resolve_branch_permissions(session, user_id, org_id, branch_id) == frozenset()
                )
                with pytest.raises(AuthorizationDeniedError):
                    authorize_branch(
                        session,
                        user_id=user_id,
                        org_id=org_id,
                        branch_id=branch_id,
                        permission="config:branch.read",
                    )
            finally:
                session.close()
                engine2.dispose()
        finally:
            engine.dispose()
