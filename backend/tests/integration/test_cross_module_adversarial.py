"""Batch M: one foreign context attacks every module in a single scenario.

Existing tenant-isolation tests each exercise ONE module. This sweep seeds a
complete organization and then attempts every org-scoped operation against it
using a DIFFERENT organization's fully-privileged context.

The assertion here is the SECURITY OUTCOME: denial, and no effect on the victim
organization. The precise error code is asserted by each owning module's own
tests; this sweep deliberately accepts any denial so it cannot be broken by a
future, legitimate refinement of an error taxonomy.

Real PostgreSQL. Marker db.
"""

from __future__ import annotations

import uuid
from datetime import date

import pytest
from sqlalchemy import Engine

from pyrb.modules.config.application import permissions as config_perms
from pyrb.modules.config.application.commands import settings as config_commands
from pyrb.modules.config.application.registry import SCOPE_ORGANIZATION
from pyrb.modules.fiscal.application import permissions as fiscal_perms
from pyrb.modules.fiscal.application.commands import periods, years
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.org.application import permissions as org_perms
from pyrb.modules.org.application.commands import branches, warehouses
from pyrb.platform.db import create_session_factory
from pyrb.platform.errors import AppError
from pyrb.platform.ids import uuid7

DENIED = (AppError, LookupError)


def _actor(session) -> uuid.UUID:
    from pyrb.modules.iam.application.auth_service import hash_password
    from pyrb.modules.iam.infrastructure.models import User

    user = User(
        id=uuid7(),
        login_identity=f"adv-{uuid7()}@example.com",
        password_hash=hash_password("adversarial-password"),
        display_name="Adversary",
        is_active=True,
    )
    session.add(user)
    session.commit()
    return user.id


def _context(session, org_id: uuid.UUID) -> AuthorizationContext:
    codes = frozenset(
        {
            org_perms.BRANCHES_CREATE,
            org_perms.BRANCHES_UPDATE,
            org_perms.BRANCHES_DEACTIVATE,
            org_perms.WAREHOUSES_CREATE,
            org_perms.WAREHOUSES_UPDATE,
            org_perms.WAREHOUSES_DEACTIVATE,
            fiscal_perms.FISCAL_YEARS_CREATE,
            fiscal_perms.FISCAL_YEARS_CLOSE,
            fiscal_perms.FISCAL_PERIODS_GENERATE,
            fiscal_perms.FISCAL_PERIODS_CLOSE,
            fiscal_perms.FISCAL_PERIODS_REOPEN,
            config_perms.ORG_CONFIG_READ,
            config_perms.ORG_CONFIG_UPDATE,
        }
    )
    return AuthorizationContext(user_id=_actor(session), org_id=org_id, permissions=codes)


@pytest.mark.db
def test_foreign_context_cannot_mutate_any_module(db_engine: Engine) -> None:
    from pyrb.modules.org.infrastructure.models import Organization

    factory = create_session_factory(db_engine)
    session = factory()
    try:
        victim = Organization(id=uuid7(), code=f"v-{uuid7()}", name="V", status="active")
        attacker = Organization(id=uuid7(), code=f"a-{uuid7()}", name="A", status="active")
        session.add_all([victim, attacker])
        session.commit()

        ctx_v = _context(session, victim.id)
        ctx_a = _context(session, attacker.id)

        branch = branches.handle_create_branch(session, ctx_v, code="VB", name="VB")
        warehouse = warehouses.handle_create_warehouse(
            session, ctx_v, branch_id=branch.id, code="VW", name="VW"
        )
        year = years.handle_create_fiscal_year(
            session,
            ctx_v,
            label="VY",
            start_date=date(2026, 1, 1),
            end_date=date(2027, 1, 1),
        )
        period = periods.handle_generate_periods(
            session, ctx_v, fiscal_year_id=year.id, period_type="annual"
        )[0]
        config_commands.handle_set_value(
            session,
            ctx_v,
            key="org.locale",
            value="en-GB",
            scope=SCOPE_ORGANIZATION,
            org_id=victim.id,
            branch_id=None,
            expected_version=None,
        )

        attacks = [
            lambda: branches.handle_deactivate_branch(session, ctx_a, branch_id=branch.id),
            lambda: branches.handle_activate_branch(session, ctx_a, branch_id=branch.id),
            lambda: warehouses.handle_deactivate_warehouse(
                session, ctx_a, warehouse_id=warehouse.id
            ),
            lambda: warehouses.handle_create_warehouse(
                session, ctx_a, branch_id=branch.id, code="XW", name="XW"
            ),
            lambda: periods.handle_close_period(session, ctx_a, period_id=period.id),
            lambda: periods.handle_reopen_period(
                session, ctx_a, period_id=period.id, reason="attack"
            ),
            lambda: years.handle_close_fiscal_year(session, ctx_a, fiscal_year_id=year.id),
            lambda: config_commands.handle_set_value(
                session,
                ctx_a,
                key="org.locale",
                value="fr-FR",
                scope=SCOPE_ORGANIZATION,
                org_id=victim.id,
                branch_id=None,
                expected_version=1,
            ),
            lambda: config_commands.handle_reset_value(
                session,
                ctx_a,
                key="org.locale",
                scope=SCOPE_ORGANIZATION,
                org_id=victim.id,
                branch_id=None,
                expected_version=1,
            ),
        ]
        for attack in attacks:
            with pytest.raises(DENIED):
                attack()
            session.rollback()

        session.expire_all()
        assert session.get(type(branch), branch.id).status == "active"
        assert session.get(type(warehouse), warehouse.id).status == "active"
        assert session.get(type(period), period.id).status == "open"
        assert session.get(type(year), year.id).status == "active"
    finally:
        session.close()
