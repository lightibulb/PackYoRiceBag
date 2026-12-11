# P2.1 party lifecycle. Real PostgreSQL. Markers integration (auto) + db.
from __future__ import annotations

import pytest
from sqlalchemy import Engine, func, select

from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.domain.errors import AuthorizationDeniedError
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.mdm.application import permissions as perms
from pyrb.modules.mdm.application.commands import parties
from pyrb.modules.mdm.application.errors import PartyConflictError, PartyInvalidError
from pyrb.modules.mdm.infrastructure.models import Party
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.audit.catalogue import (
    MDM_PARTY_CREATED,
    MDM_PARTY_DEACTIVATED,
    MDM_PARTY_REACTIVATED,
    MDM_PARTY_UPDATED,
)
from pyrb.platform.audit.models import AuditEvent
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = pytest.mark.db

ALL = frozenset(code for code, _ in perms.PERMISSIONS)


def _actor(session):
    user = User(
        id=uuid7(),
        login_identity=f"p21-{uuid7()}@example.com",
        password_hash=hash_password("p21-actor-password"),
        display_name="P21 Actor",
        is_active=True,
    )
    session.add(user)
    session.commit()
    return user.id


def _seed(db_engine: Engine):
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org = Organization(id=uuid7(), code=f"p21-{uuid7()}", name="P21 Org", status="active")
        session.add(org)
        session.commit()
        ctx = AuthorizationContext(user_id=_actor(session), org_id=org.id, permissions=ALL)
        return factory, org.id, ctx
    finally:
        session.close()


def _count(session, org_id, action):
    return session.execute(
        select(func.count())
        .select_from(AuditEvent)
        .where(AuditEvent.org_id == org_id, AuditEvent.action == action)
    ).scalar_one()


def _party(session, ctx, **kw):
    defaults = {"party_type": "individual", "display_name": "Ali Farmer"}
    defaults.update(kw)
    return parties.handle_create_party(session, ctx, **defaults)[0]


@pytest.mark.db
def test_create_individual_and_organization_with_audit_attribution(db_engine) -> None:
    factory, org_id, ctx = _seed(db_engine)
    s = factory()
    try:
        ind = _party(s, ctx)
        org_party = _party(
            s,
            ctx,
            party_type="organization",
            display_name="  Al   Rice  Mills ",
            registration_number="REG-1",
        )
        assert ind.party_type == "individual"
        assert ind.created_by_id == ctx.user_id
        assert org_party.display_name == "Al Rice Mills"
        assert org_party.display_name_normalized == "al rice mills"
        assert _count(s, org_id, MDM_PARTY_CREATED) == 2
        event = (
            s.execute(
                select(AuditEvent).where(
                    AuditEvent.org_id == org_id, AuditEvent.action == MDM_PARTY_CREATED
                )
            )
            .scalars()
            .first()
        )
        assert event.actor_user_id == ctx.user_id
        assert event.category == "business"
    finally:
        s.close()


@pytest.mark.db
def test_update_changes_fields_and_audits_names_only(db_engine) -> None:
    factory, org_id, ctx = _seed(db_engine)
    s = factory()
    try:
        p = _party(s, ctx)
        updated = parties.handle_update_party(
            s, ctx, party_id=p.id, changes={"legal_name": "Ali & Sons"}
        )
        assert updated.legal_name == "Ali & Sons"
        assert _count(s, org_id, MDM_PARTY_UPDATED) == 1
        # No-op update emits no second event.
        parties.handle_update_party(s, ctx, party_id=p.id, changes={"legal_name": "Ali & Sons"})
        assert _count(s, org_id, MDM_PARTY_UPDATED) == 1
    finally:
        s.close()


@pytest.mark.db
def test_deactivate_reactivate_idempotent_and_history_preserved(db_engine) -> None:
    factory, org_id, ctx = _seed(db_engine)
    s = factory()
    try:
        p = _party(s, ctx)
        off = parties.handle_set_party_active(s, ctx, party_id=p.id, active=False)
        assert off.status == "inactive" and off.deactivated_at is not None
        stamp = off.deactivated_at
        parties.handle_set_party_active(s, ctx, party_id=p.id, active=False)
        assert _count(s, org_id, MDM_PARTY_DEACTIVATED) == 1
        on = parties.handle_set_party_active(s, ctx, party_id=p.id, active=True)
        assert on.status == "active"
        assert on.deactivated_at == stamp  # history preserved
        assert _count(s, org_id, MDM_PARTY_REACTIVATED) == 1
    finally:
        s.close()


@pytest.mark.db
def test_external_ref_conflict_is_coded_and_writes_nothing(db_engine) -> None:
    factory, org_id, ctx = _seed(db_engine)
    s = factory()
    try:
        _party(s, ctx, external_ref="IMP-1")
        with pytest.raises(PartyConflictError):
            _party(s, ctx, display_name="Other", external_ref="IMP-1")
        assert (
            s.execute(
                select(func.count()).select_from(Party).where(Party.organization_id == org_id)
            ).scalar_one()
            == 1
        )
        assert _count(s, org_id, MDM_PARTY_CREATED) == 1
    finally:
        s.close()


@pytest.mark.db
def test_duplicate_name_is_advisory_warning_not_a_block(db_engine) -> None:
    factory, _org_id, ctx = _seed(db_engine)
    s = factory()
    try:
        first = _party(s, ctx, display_name="Ali Traders")
        second, warnings = parties.handle_create_party(
            s, ctx, party_type="individual", display_name="ALI  TRADERS"
        )
        assert second.id != first.id
        assert any(w.party_id == first.id and w.matched_on == "display_name" for w in warnings)
    finally:
        s.close()


@pytest.mark.db
def test_registration_on_individual_rejected_before_write(db_engine) -> None:
    factory, org_id, ctx = _seed(db_engine)
    s = factory()
    try:
        with pytest.raises(PartyInvalidError):
            _party(s, ctx, registration_number="REG-X")
        s.rollback()
        assert (
            s.execute(
                select(func.count()).select_from(Party).where(Party.organization_id == org_id)
            ).scalar_one()
            == 0
        )
    finally:
        s.close()


@pytest.mark.db
def test_direct_command_invocation_requires_capability(db_engine) -> None:
    factory, org_id, ctx = _seed(db_engine)
    s = factory()
    try:
        weak = AuthorizationContext(
            user_id=ctx.user_id,
            org_id=org_id,
            permissions=frozenset({perms.PARTIES_READ}),
        )
        with pytest.raises(AuthorizationDeniedError):
            parties.handle_create_party(s, weak, party_type="individual", display_name="No Cap")
        s.rollback()
    finally:
        s.close()
