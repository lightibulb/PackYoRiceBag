"""Batch M: a cross-module administrative sequence must attribute every event.

Per-module tests assert event COUNTS. None asserts that a sequence spanning
modules attributes each event to the correct actor and organization. A
cross-wired actor or org context would pass every existing per-module test.

Real PostgreSQL. Marker db.
"""

from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy import Engine, select

from pyrb.modules.config.application import permissions as config_perms
from pyrb.modules.config.application.commands import settings as config_commands
from pyrb.modules.config.application.registry import SCOPE_ORGANIZATION
from pyrb.modules.fiscal.application import permissions as fiscal_perms
from pyrb.modules.fiscal.application.commands import periods, years
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.org.application import permissions as org_perms
from pyrb.modules.org.application.commands import branches, warehouses
from pyrb.platform.audit.catalogue import (
    CONFIG_VALUE_UPDATED,
    FISCAL_PERIOD_CLOSED,
    FISCAL_PERIODS_GENERATED,
    FISCAL_YEAR_CREATED,
    ORG_BRANCH_CREATED,
    ORG_WAREHOUSE_CREATED,
)
from pyrb.platform.audit.models import AuditEvent
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7


@pytest.mark.db
def test_cross_module_sequence_attributes_every_event(db_engine: Engine) -> None:
    from pyrb.modules.iam.application.auth_service import hash_password
    from pyrb.modules.iam.infrastructure.models import User
    from pyrb.modules.org.infrastructure.models import Organization

    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org = Organization(id=uuid7(), code=f"attr-{uuid7()}", name="Attr", status="active")
        session.add(org)
        session.commit()
        actor = User(
            id=uuid7(),
            login_identity=f"attr-{uuid7()}@example.com",
            password_hash=hash_password("attribution-password"),
            display_name="Attributor",
            is_active=True,
        )
        session.add(actor)
        session.commit()
        ctx = AuthorizationContext(
            user_id=actor.id,
            org_id=org.id,
            permissions=frozenset(
                {
                    org_perms.BRANCHES_CREATE,
                    org_perms.WAREHOUSES_CREATE,
                    fiscal_perms.FISCAL_YEARS_CREATE,
                    fiscal_perms.FISCAL_PERIODS_GENERATE,
                    fiscal_perms.FISCAL_PERIODS_CLOSE,
                    config_perms.ORG_CONFIG_UPDATE,
                }
            ),
        )

        branch = branches.handle_create_branch(session, ctx, code="AB", name="AB")
        warehouses.handle_create_warehouse(session, ctx, branch_id=branch.id, code="AW", name="AW")
        year = years.handle_create_fiscal_year(
            session,
            ctx,
            label="AY",
            start_date=date(2026, 1, 1),
            end_date=date(2027, 1, 1),
        )
        created = periods.handle_generate_periods(
            session, ctx, fiscal_year_id=year.id, period_type="annual"
        )
        periods.handle_close_period(session, ctx, period_id=created[0].id)
        config_commands.handle_set_value(
            session,
            ctx,
            key="org.locale",
            value="en-GB",
            scope=SCOPE_ORGANIZATION,
            org_id=org.id,
            branch_id=None,
            expected_version=None,
        )

        for action in (
            ORG_BRANCH_CREATED,
            ORG_WAREHOUSE_CREATED,
            FISCAL_YEAR_CREATED,
            FISCAL_PERIODS_GENERATED,
            FISCAL_PERIOD_CLOSED,
            CONFIG_VALUE_UPDATED,
        ):
            rows = (
                session.execute(
                    select(AuditEvent).where(
                        AuditEvent.org_id == org.id, AuditEvent.action == action
                    )
                )
                .scalars()
                .all()
            )
            assert len(rows) == 1, f"{action}: expected exactly one event"
            assert rows[0].actor_user_id == actor.id, f"{action}: wrong actor"
            assert rows[0].actor_type == "user", f"{action}: wrong actor type"
    finally:
        session.close()
