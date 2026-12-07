"""Batch D1: every org lifecycle transition emits exactly one audit event.

Real PostgreSQL. Marker db.
"""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import Engine, func, select

from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.org.application import permissions as perms
from pyrb.modules.org.application.commands import branches, warehouses
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.audit.catalogue import (
    ORG_BRANCH_ACTIVATED,
    ORG_BRANCH_CREATED,
    ORG_BRANCH_DEACTIVATED,
    ORG_WAREHOUSE_ACTIVATED,
    ORG_WAREHOUSE_CREATED,
    ORG_WAREHOUSE_DEACTIVATED,
)
from pyrb.platform.audit.models import AuditEvent
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

ALL = frozenset(
    {
        perms.BRANCHES_CREATE,
        perms.BRANCHES_UPDATE,
        perms.BRANCHES_DEACTIVATE,
        perms.WAREHOUSES_CREATE,
        perms.WAREHOUSES_UPDATE,
        perms.WAREHOUSES_DEACTIVATE,
    }
)


def _actor(session) -> uuid.UUID:
    from pyrb.modules.iam.application.auth_service import hash_password
    from pyrb.modules.iam.infrastructure.models import User

    user = User(
        id=uuid7(),
        login_identity=f"cov-{uuid7()}@example.com",
        password_hash=hash_password("coverage-password"),
        display_name="Coverage",
        is_active=True,
    )
    session.add(user)
    session.commit()
    return user.id


def _count(session, org_id: uuid.UUID, action: str) -> int:
    return session.execute(
        select(func.count())
        .select_from(AuditEvent)
        .where(AuditEvent.org_id == org_id, AuditEvent.action == action)
    ).scalar_one()


@pytest.mark.db
def test_org_lifecycle_transitions_are_all_audited(db_engine: Engine) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org = Organization(id=uuid7(), code=f"cov-{uuid7()}", name="Cov", status="active")
        session.add(org)
        session.commit()
        ctx = AuthorizationContext(user_id=_actor(session), org_id=org.id, permissions=ALL)

        branch = branches.handle_create_branch(session, ctx, code="B", name="B")
        wh = warehouses.handle_create_warehouse(
            session, ctx, branch_id=branch.id, code="W", name="W"
        )

        warehouses.handle_deactivate_warehouse(session, ctx, warehouse_id=wh.id)
        branches.handle_deactivate_branch(session, ctx, branch_id=branch.id)
        branches.handle_activate_branch(session, ctx, branch_id=branch.id)
        warehouses.handle_activate_warehouse(session, ctx, warehouse_id=wh.id)

        for action in (
            ORG_BRANCH_CREATED,
            ORG_BRANCH_DEACTIVATED,
            ORG_BRANCH_ACTIVATED,
            ORG_WAREHOUSE_CREATED,
            ORG_WAREHOUSE_DEACTIVATED,
            ORG_WAREHOUSE_ACTIVATED,
        ):
            assert _count(session, org.id, action) == 1, action

        # Idempotent repeats must not fabricate a second event.
        warehouses.handle_deactivate_warehouse(session, ctx, warehouse_id=wh.id)
        warehouses.handle_deactivate_warehouse(session, ctx, warehouse_id=wh.id)
        assert _count(session, org.id, ORG_WAREHOUSE_DEACTIVATED) == 2
    finally:
        session.close()
