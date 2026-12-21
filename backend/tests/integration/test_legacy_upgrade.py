# P1R-2 P6: populated legacy upgrade 0010 -> head. Real PostgreSQL, owner role.
from __future__ import annotations

import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
import sqlalchemy as sa

pytestmark = [pytest.mark.db, pytest.mark.legacy_upgrade, pytest.mark.timeout(300)]

BACKEND = Path(__file__).resolve().parents[2]
DB_NAME = "pyrb_legacy_upgrade_check"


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


def test_populated_0010_upgrades_to_head_preserving_data(privileged_pg_url) -> None:
    owner = sa.create_engine(privileged_pg_url, isolation_level="AUTOCOMMIT")
    with owner.connect() as c:
        c.execute(sa.text(f"DROP DATABASE IF EXISTS {DB_NAME} WITH (FORCE)"))
        c.execute(sa.text(f"CREATE DATABASE {DB_NAME}"))
    owner.dispose()
    legacy_url = privileged_pg_url.rsplit("/", 1)[0] + f"/{DB_NAME}"
    try:
        _alembic(legacy_url, "upgrade", "0010")
        engine = sa.create_engine(legacy_url)
        ids = {
            k: str(uuid.uuid4())
            for k in (
                "u1",
                "u2",
                "org",
                "br",
                "wh",
                "r_custom",
                "r_sys",
                "r_plat",
                "rp",
                "rp_plat",
                "m1",
                "g1",
                "ev",
            )
        }
        with engine.begin() as c:
            c.execute(
                sa.text(
                    "INSERT INTO iam.user (id, login_identity, password_hash, display_name, "
                    "is_active) VALUES (:id, :li, 'x', 'U', :a)"
                ),
                [
                    {"id": ids["u1"], "li": "legacy1@example.com", "a": True},
                    {"id": ids["u2"], "li": "legacy2@example.com", "a": False},
                ],
            )
            c.execute(
                sa.text(
                    "INSERT INTO org.organization (id, code, name) VALUES (:id, 'LEG', 'Legacy')"
                ),
                {"id": ids["org"]},
            )
            c.execute(
                sa.text(
                    "INSERT INTO org.branch (id, organization_id, code, name) "
                    "VALUES (:id, :o, 'B1', 'B1')"
                ),
                {"id": ids["br"], "o": ids["org"]},
            )
            c.execute(
                sa.text(
                    "INSERT INTO org.warehouse (id, organization_id, branch_id, code, name) "
                    "VALUES (:id, :o, :b, 'W1', 'W1')"
                ),
                {"id": ids["wh"], "o": ids["org"], "b": ids["br"]},
            )
            c.execute(
                sa.text(
                    "INSERT INTO iam.role (id, org_id, name, is_system, is_platform) "
                    "VALUES (:id, :o, 'legacy_custom', false, false)"
                ),
                {"id": ids["r_custom"], "o": ids["org"]},
            )
            c.execute(
                sa.text(
                    "INSERT INTO iam.role (id, org_id, name, is_system, is_platform) "
                    "VALUES (:id, NULL, 'legacy_sys', true, false)"
                ),
                {"id": ids["r_sys"]},
            )
            c.execute(
                sa.text(
                    "INSERT INTO iam.role (id, org_id, name, is_system, is_platform) "
                    "VALUES (:id, NULL, 'legacy_plat', true, true)"
                ),
                {"id": ids["r_plat"]},
            )
            perm = c.execute(
                sa.text("SELECT id FROM iam.permission WHERE code = 'iam:users.read'")
            ).scalar_one()
            pplat = c.execute(
                sa.text(
                    "SELECT id FROM iam.permission WHERE code = 'iam:platform.users.deactivate'"
                )
            ).scalar_one()
            c.execute(
                sa.text(
                    "INSERT INTO iam.role_permission (id, role_id, permission_id) "
                    "VALUES (:id, :r, :p)"
                ),
                {"id": ids["rp"], "r": ids["r_custom"], "p": str(perm)},
            )
            c.execute(
                sa.text(
                    "INSERT INTO iam.role_permission (id, role_id, permission_id) "
                    "VALUES (:id, :r, :p)"
                ),
                {"id": ids["rp_plat"], "r": ids["r_plat"], "p": str(pplat)},
            )
            c.execute(
                sa.text(
                    "UPDATE iam.user SET failed_login_count = 3, "
                    "locked_until = now() + interval '15 minutes' WHERE id = :id"
                ),
                {"id": ids["u2"]},
            )
            c.execute(
                sa.text("INSERT INTO iam.membership (id, user_id, org_id) VALUES (:id, :u, :o)"),
                {"id": ids["m1"], "u": ids["u1"], "o": ids["org"]},
            )
            c.execute(
                sa.text(
                    "INSERT INTO iam.grant (id, org_id, membership_id, role_id) "
                    "VALUES (:id, :o, :m, :r)"
                ),
                {"id": ids["g1"], "o": ids["org"], "m": ids["m1"], "r": ids["r_custom"]},
            )
            c.execute(
                sa.text(
                    "INSERT INTO audit.event (id, occurred_at, actor_type, actor_user_id, "
                    "org_id, category, action, outcome) "
                    "VALUES (:id, now(), 'user', :u, :o, 'access_control', "
                    "'iam.role.granted', 'success')"
                ),
                {"id": ids["ev"], "u": ids["u1"], "o": ids["org"]},
            )
        engine.dispose()

        _alembic(legacy_url, "upgrade", "head")

        engine = sa.create_engine(legacy_url)
        with engine.begin() as c:
            assert c.execute(sa.text("SELECT count(*) FROM iam.user")).scalar_one() == 2
            assert (
                c.execute(
                    sa.text("SELECT is_active FROM iam.user WHERE id = :id"), {"id": ids["u2"]}
                ).scalar_one()
                is False
            )
            assert (
                str(
                    c.execute(
                        sa.text("SELECT organization_id FROM org.warehouse WHERE id = :id"),
                        {"id": ids["wh"]},
                    ).scalar_one()
                )
                == ids["org"]
            )
            assert (
                str(
                    c.execute(
                        sa.text("SELECT role_id FROM iam.grant WHERE id = :id"), {"id": ids["g1"]}
                    ).scalar_one()
                )
                == ids["r_custom"]
            )
            assert (
                c.execute(
                    sa.text("SELECT action FROM audit.event WHERE id = :id"), {"id": ids["ev"]}
                ).scalar_one()
                == "iam.role.granted"
            )
            names = {
                r[0]
                for r in c.execute(
                    sa.text(
                        "SELECT conname FROM pg_constraint WHERE conname IN "
                        "('ck_role_system_scope','ck_event_severity','pk_installation_state')"
                    )
                ).all()
            }
            assert names == {"ck_role_system_scope", "ck_event_severity", "pk_installation_state"}
            assert (
                c.execute(sa.text("SELECT count(*) FROM iam.installation_state")).scalar_one() == 0
            )
            legacy_lock = c.execute(
                sa.text("SELECT failed_login_count, locked_until FROM iam.user WHERE id = :id"),
                {"id": ids["u2"]},
            ).one()
            assert tuple(legacy_lock) == (0, None)
            assert c.execute(sa.text("SELECT count(*) FROM iam.login_throttle")).scalar_one() == 0
            assert (
                c.execute(
                    sa.text(
                        "SELECT count(*) FROM pg_trigger "
                        "WHERE tgname = 'tg_audit_event_no_truncate'"
                    )
                ).scalar_one()
                == 1
            )
        # New bidirectional scope CHECK is ACTIVE on upgraded data.
        with engine.begin() as c, pytest.raises(sa.exc.IntegrityError):
            c.execute(
                sa.text(
                    "INSERT INTO iam.role (id, org_id, name, is_system, is_platform) "
                    "VALUES (:id, NULL, 'bad_scope', false, false)"
                ),
                {"id": str(uuid.uuid4())},
            )
        engine.dispose()
    finally:
        owner = sa.create_engine(privileged_pg_url, isolation_level="AUTOCOMMIT")
        with owner.connect() as c:
            c.execute(sa.text(f"DROP DATABASE IF EXISTS {DB_NAME} WITH (FORCE)"))
        owner.dispose()
