# P2.1 business-role lifecycle. Real PostgreSQL.
from __future__ import annotations

import pytest
from sqlalchemy import func, select

from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.mdm.application import permissions as perms
from pyrb.modules.mdm.application.commands import parties, roles
from pyrb.modules.mdm.application.errors import (
    PartyInactiveError,
    PartyRoleNotFoundError,
    RoleInvalidError,
)
from pyrb.modules.mdm.infrastructure.models import PartyRole
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.audit.catalogue import (
    MDM_PARTY_ROLE_ASSIGNED,
    MDM_PARTY_ROLE_DEACTIVATED,
)
from pyrb.platform.audit.models import AuditEvent
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = pytest.mark.db
ALL = frozenset(code for code, _ in perms.PERMISSIONS)


def _seed(db_engine):
    factory = create_session_factory(db_engine)
    s = factory()
    try:
        org = Organization(id=uuid7(), code=f"rl-{uuid7()}", name="RL", status="active")
        s.add(org)
        s.commit()
        actor = User(
            id=uuid7(),
            login_identity=f"rl-{uuid7()}@example.com",
            password_hash=hash_password("rl-password"),
            display_name="RL",
            is_active=True,
        )
        s.add(actor)
        s.commit()
        ctx = AuthorizationContext(user_id=actor.id, org_id=org.id, permissions=ALL)
        party = parties.handle_create_party(
            s, ctx, party_type="individual", display_name="Farmer One"
        )[0]
        return factory, org.id, party.id, ctx
    finally:
        s.close()


def _count(s, org_id, action):
    return s.execute(
        select(func.count())
        .select_from(AuditEvent)
        .where(AuditEvent.org_id == org_id, AuditEvent.action == action)
    ).scalar_one()


def test_multi_role_and_duplicate_assign_is_noop(db_engine) -> None:
    factory, org_id, party_id, ctx = _seed(db_engine)
    s = factory()
    try:
        a = roles.handle_assign_role(s, ctx, party_id=party_id, role_code="farmer")
        roles.handle_assign_role(s, ctx, party_id=party_id, role_code="supplier")
        again = roles.handle_assign_role(s, ctx, party_id=party_id, role_code="farmer")
        assert again.id == a.id
        rows = s.execute(select(PartyRole).where(PartyRole.party_id == party_id)).scalars().all()
        assert len(rows) == 2
        assert _count(s, org_id, MDM_PARTY_ROLE_ASSIGNED) == 2
    finally:
        s.close()


def test_deactivate_then_reassign_reactivates_same_row_with_history(db_engine) -> None:
    factory, org_id, party_id, ctx = _seed(db_engine)
    s = factory()
    try:
        a = roles.handle_assign_role(s, ctx, party_id=party_id, role_code="customer")
        off = roles.handle_deactivate_role(s, ctx, party_id=party_id, assignment_id=a.id)
        assert off.is_active is False and off.deactivated_at is not None
        roles.handle_deactivate_role(s, ctx, party_id=party_id, assignment_id=a.id)
        assert _count(s, org_id, MDM_PARTY_ROLE_DEACTIVATED) == 1
        on = roles.handle_assign_role(s, ctx, party_id=party_id, role_code="customer")
        assert on.id == a.id and on.is_active is True
        assert on.reactivated_at is not None
        assert on.reactivated_by_id == ctx.user_id
        assert _count(s, org_id, MDM_PARTY_ROLE_ASSIGNED) == 2
        events = (
            s.execute(
                select(AuditEvent).where(
                    AuditEvent.org_id == org_id,
                    AuditEvent.action == MDM_PARTY_ROLE_ASSIGNED,
                )
            )
            .scalars()
            .all()
        )
        flags = sorted(e.metadata_["reactivated"] for e in events)
        assert flags == [False, True]
    finally:
        s.close()


def test_unknown_role_and_foreign_assignment_rejected(db_engine) -> None:
    factory, _org_id, party_id, ctx = _seed(db_engine)
    s = factory()
    try:
        with pytest.raises(RoleInvalidError):
            roles.handle_assign_role(s, ctx, party_id=party_id, role_code="other")
        s.rollback()
        with pytest.raises(PartyRoleNotFoundError):
            roles.handle_deactivate_role(s, ctx, party_id=party_id, assignment_id=uuid7())
        s.rollback()
    finally:
        s.close()


def test_inactive_party_blocks_role_operations(db_engine) -> None:
    factory, _org_id, party_id, ctx = _seed(db_engine)
    s = factory()
    try:
        a = roles.handle_assign_role(s, ctx, party_id=party_id, role_code="broker")
        parties.handle_set_party_active(s, ctx, party_id=party_id, active=False)
        with pytest.raises(PartyInactiveError):
            roles.handle_assign_role(s, ctx, party_id=party_id, role_code="farmer")
        s.rollback()
        with pytest.raises(PartyInactiveError):
            roles.handle_deactivate_role(s, ctx, party_id=party_id, assignment_id=a.id)
        s.rollback()
    finally:
        s.close()
