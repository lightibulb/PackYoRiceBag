# P2.1 contacts: primary rules (F1 regression), validation, audit minimization.
from __future__ import annotations

import pytest
from sqlalchemy import select

from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.mdm.application import permissions as perms
from pyrb.modules.mdm.application.commands import contacts, parties
from pyrb.modules.mdm.application.errors import ContactInvalidError
from pyrb.modules.mdm.infrastructure.models import PartyContact
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.audit.catalogue import MDM_PARTY_CONTACT_UPDATED
from pyrb.platform.audit.models import AuditEvent
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = pytest.mark.db
ALL = frozenset(code for code, _ in perms.PERMISSIONS)


def _seed(db_engine):
    factory = create_session_factory(db_engine)
    s = factory()
    try:
        org = Organization(id=uuid7(), code=f"ct-{uuid7()}", name="CT", status="active")
        s.add(org)
        s.commit()
        actor = User(
            id=uuid7(),
            login_identity=f"ct-{uuid7()}@example.com",
            password_hash=hash_password("ct-password"),
            display_name="CT",
            is_active=True,
        )
        s.add(actor)
        s.commit()
        ctx = AuthorizationContext(user_id=actor.id, org_id=org.id, permissions=ALL)
        party = parties.handle_create_party(
            s, ctx, party_type="individual", display_name="Contact Party"
        )[0]
        return factory, org.id, party.id, ctx
    finally:
        s.close()


def _primaries(s, party_id):
    return (
        s.execute(
            select(PartyContact).where(
                PartyContact.party_id == party_id,
                PartyContact.is_primary.is_(True),
                PartyContact.is_active.is_(True),
            )
        )
        .scalars()
        .all()
    )


def test_first_contact_auto_primary_second_not(db_engine) -> None:
    factory, _org_id, party_id, ctx = _seed(db_engine)
    s = factory()
    try:
        first, _ = contacts.handle_create_contact(
            s, ctx, party_id=party_id, purpose="general", phone="+92 300 1234567"
        )
        assert first.is_primary is True
        assert first.phone == "+923001234567"
        second, _ = contacts.handle_create_contact(
            s, ctx, party_id=party_id, purpose="billing", email="Ali@Example.com"
        )
        assert second.is_primary is False
        assert second.email == "ali@example.com"
        assert len(_primaries(s, party_id)) == 1
    finally:
        s.close()


def test_f1_set_new_primary_demotes_old_without_unique_violation(db_engine) -> None:
    """F1 regression: demote -> flush -> promote. Staging-only would violate
    uq_party_contact_primary because INSERT/UPDATE of the promoted row would
    precede the demotion UPDATE."""
    factory, _org_id, party_id, ctx = _seed(db_engine)
    s = factory()
    try:
        first, _ = contacts.handle_create_contact(
            s, ctx, party_id=party_id, purpose="general", phone="03001234567"
        )
        second, _ = contacts.handle_create_contact(
            s, ctx, party_id=party_id, purpose="sales", phone="03007654321"
        )
        promoted = contacts.handle_update_contact(
            s,
            ctx,
            party_id=party_id,
            contact_id=second.id,
            changes={"is_primary": True},
        )
        assert promoted.is_primary is True
        s.refresh(first)
        assert first.is_primary is False
        assert [p.id for p in _primaries(s, party_id)] == [second.id]
        # Explicit-primary CREATE path also demotes safely.
        third, _ = contacts.handle_create_contact(
            s,
            ctx,
            party_id=party_id,
            purpose="logistics",
            email="x@y.co",
            is_primary=True,
        )
        s.refresh(second)
        assert second.is_primary is False
        assert [p.id for p in _primaries(s, party_id)] == [third.id]
    finally:
        s.close()


def test_deactivate_primary_clears_flag_reactivate_does_not_restore(db_engine) -> None:
    factory, _org_id, party_id, ctx = _seed(db_engine)
    s = factory()
    try:
        first, _ = contacts.handle_create_contact(
            s, ctx, party_id=party_id, purpose="general", phone="03001234567"
        )
        off = contacts.handle_set_contact_active(
            s, ctx, party_id=party_id, contact_id=first.id, active=False
        )
        assert off.is_active is False and off.is_primary is False
        on = contacts.handle_set_contact_active(
            s, ctx, party_id=party_id, contact_id=first.id, active=True
        )
        assert on.is_active is True and on.is_primary is False
        assert _primaries(s, party_id) == []
        with pytest.raises(ContactInvalidError):
            contacts.handle_update_contact(
                s,
                ctx,
                party_id=party_id,
                contact_id=first.id,
                changes={"phone": None},
            )
        s.rollback()
    finally:
        s.close()


def test_invalid_channels_rejected_before_write_and_no_pii_in_audit(db_engine) -> None:
    factory, org_id, party_id, ctx = _seed(db_engine)
    s = factory()
    try:
        with pytest.raises(ContactInvalidError):
            contacts.handle_create_contact(s, ctx, party_id=party_id, purpose="general")
        s.rollback()
        with pytest.raises(ContactInvalidError):
            contacts.handle_create_contact(
                s, ctx, party_id=party_id, purpose="general", phone="abc"
            )
        s.rollback()
        c, _ = contacts.handle_create_contact(
            s,
            ctx,
            party_id=party_id,
            purpose="general",
            phone="+923001234567",
            email="secret@example.com",
            contact_name="Private Person",
        )
        contacts.handle_update_contact(
            s,
            ctx,
            party_id=party_id,
            contact_id=c.id,
            changes={"phone": "+923009999999"},
        )
        events = (
            s.execute(
                select(AuditEvent).where(
                    AuditEvent.org_id == org_id,
                    AuditEvent.action == MDM_PARTY_CONTACT_UPDATED,
                )
            )
            .scalars()
            .all()
        )
        assert len(events) == 1
        blob = str(events[0].metadata_)
        assert "changed_fields" in blob and "phone" in blob
        assert "923001234567" not in blob
        assert "923009999999" not in blob
        assert "secret@example.com" not in blob
        assert "Private Person" not in blob
    finally:
        s.close()


def test_shared_phone_yields_advisory_warning_not_block(db_engine) -> None:
    factory, _org_id, party_id, ctx = _seed(db_engine)
    s = factory()
    try:
        contacts.handle_create_contact(
            s, ctx, party_id=party_id, purpose="general", phone="03001234567"
        )
        other = parties.handle_create_party(
            s, ctx, party_type="individual", display_name="Brother"
        )[0]
        _, warnings = contacts.handle_create_contact(
            s, ctx, party_id=other.id, purpose="general", phone="0300 123 4567"
        )
        assert any(w.party_id == party_id and w.matched_on == "phone" for w in warnings)
    finally:
        s.close()
