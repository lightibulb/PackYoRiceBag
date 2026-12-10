# P1R-2 P5 / ADR-028: inactive-organization policy matrix. Real PostgreSQL.
from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy import text

from pyrb.modules.config.application import permissions as config_perms
from pyrb.modules.config.application.commands import settings as config_commands
from pyrb.modules.config.application.registry import SCOPE_ORGANIZATION
from pyrb.modules.fiscal.application import permissions as fiscal_perms
from pyrb.modules.fiscal.application.commands import periods, years
from pyrb.modules.iam.application import permissions as iam_perms
from pyrb.modules.iam.application.commands import grants, roles, users
from pyrb.modules.org.application.errors import OrganizationInactiveError

pytestmark = pytest.mark.db

ALL = frozenset(
    {
        iam_perms.ROLES_CREATE,
        iam_perms.ROLES_UPDATE,
        iam_perms.ROLES_DEACTIVATE,
        iam_perms.ROLE_PERMISSIONS_ASSIGN,
        iam_perms.ROLE_PERMISSIONS_REVOKE,
        iam_perms.USERS_CREATE,
        iam_perms.USERS_READ,
        iam_perms.MEMBERSHIPS_GRANT,
        iam_perms.MEMBERSHIPS_REVOKE,
        iam_perms.USER_ROLES_GRANT,
        iam_perms.USER_ROLES_REVOKE,
        fiscal_perms.FISCAL_YEARS_CREATE,
        fiscal_perms.FISCAL_YEARS_CLOSE,
        fiscal_perms.FISCAL_PERIODS_CREATE,
        fiscal_perms.FISCAL_PERIODS_GENERATE,
        fiscal_perms.FISCAL_PERIODS_CLOSE,
        fiscal_perms.FISCAL_PERIODS_REOPEN,
        config_perms.ORG_CONFIG_READ,
        config_perms.ORG_CONFIG_UPDATE,
    }
)


def _deactivate(session, org_id):
    session.execute(
        text("UPDATE org.organization SET status = 'inactive' WHERE id = :id"),
        {"id": org_id},
    )
    session.commit()


def test_writes_denied_on_inactive_org(iam_kit, iam_org_id) -> None:
    s = iam_kit.session
    actor = iam_kit.user()
    target = iam_kit.user()
    ctx = iam_kit.context(actor.id, iam_org_id, ALL)
    year = years.handle_create_fiscal_year(
        s, ctx, label="FY", start_date=date(2026, 1, 1), end_date=date(2027, 1, 1)
    )
    _deactivate(s, iam_org_id)

    with pytest.raises(OrganizationInactiveError):
        years.handle_create_fiscal_year(
            s, ctx, label="FY2", start_date=date(2027, 1, 1), end_date=date(2028, 1, 1)
        )
    s.rollback()
    with pytest.raises(OrganizationInactiveError):
        periods.handle_generate_periods(s, ctx, fiscal_year_id=year.id, period_type="monthly")
    s.rollback()
    with pytest.raises(OrganizationInactiveError):
        config_commands.handle_set_value(
            s,
            ctx,
            key="org.locale",
            value="en-GB",
            scope=SCOPE_ORGANIZATION,
            org_id=iam_org_id,
            branch_id=None,
            expected_version=None,
        )
    s.rollback()
    with pytest.raises(OrganizationInactiveError):
        roles.handle_create_role(s, ctx, name="r", description="", permission_codes=frozenset())
    s.rollback()
    with pytest.raises(OrganizationInactiveError):
        users.handle_create_user(
            s, ctx, login_identity="n@example.com", password="password123", display_name="N"
        )
    s.rollback()
    with pytest.raises(OrganizationInactiveError):
        grants.handle_grant_membership(s, ctx, user_id=target.id)
    s.rollback()


def test_revocations_and_closeout_allowed_on_inactive_org(iam_kit, iam_org_id) -> None:
    s = iam_kit.session
    actor = iam_kit.user()
    target = iam_kit.user()
    ctx = iam_kit.context(actor.id, iam_org_id, ALL)
    membership = iam_kit.membership(target, iam_org_id)
    role = iam_kit.role(org_id=iam_org_id, codes=[iam_perms.USERS_READ])
    iam_kit.grant(membership, role, iam_org_id)
    year = years.handle_create_fiscal_year(
        s, ctx, label="FY", start_date=date(2026, 1, 1), end_date=date(2027, 1, 1)
    )
    period = periods.handle_generate_periods(s, ctx, fiscal_year_id=year.id, period_type="annual")[
        0
    ]
    _deactivate(s, iam_org_id)

    # Closeout exempt (ADR-028).
    periods.handle_close_period(s, ctx, period_id=period.id)
    years.handle_close_fiscal_year(s, ctx, fiscal_year_id=year.id)
    # Revocations exempt.
    grants.handle_revoke_membership(s, ctx, user_id=target.id)
    assert membership.is_active is False
    # Reads exempt.
    # Reads exempt: the org row stays readable; config read paths are
    # proven by the config suite.
    assert (
        s.execute(
            text("SELECT status FROM org.organization WHERE id = :id"), {"id": iam_org_id}
        ).scalar_one()
        == "inactive"
    )


def test_role_deactivation_allowed_on_inactive_org(iam_kit, iam_org_id) -> None:
    s = iam_kit.session
    actor = iam_kit.user()
    ctx = iam_kit.context(actor.id, iam_org_id, ALL)
    role = iam_kit.role(org_id=iam_org_id, codes=[iam_perms.USERS_READ])
    _deactivate(s, iam_org_id)
    roles.handle_deactivate_role(s, ctx, role_id=role.id)
    assert role.is_active is False
