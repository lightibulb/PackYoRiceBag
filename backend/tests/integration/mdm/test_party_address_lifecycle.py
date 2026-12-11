# P2.1 addresses: primary rules (F1), country/line1 validation, soft deactivate.
from __future__ import annotations

import pytest
from sqlalchemy import select

from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.mdm.application import permissions as perms
from pyrb.modules.mdm.application.commands import addresses, parties
from pyrb.modules.mdm.application.errors import AddressInvalidError
from pyrb.modules.mdm.infrastructure.models import PartyAddress
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = pytest.mark.db
ALL = frozenset(code for code, _ in perms.PERMISSIONS)


def _seed(db_engine):
    factory = create_session_factory(db_engine)
    s = factory()
    try:
        org = Organization(id=uuid7(), code=f"ad-{uuid7()}", name="AD", status="active")
        s.add(org)
        s.commit()
        actor = User(
            id=uuid7(),
            login_identity=f"ad-{uuid7()}@example.com",
            password_hash=hash_password("ad-password"),
            display_name="AD",
            is_active=True,
        )
        s.add(actor)
        s.commit()
        ctx = AuthorizationContext(user_id=actor.id, org_id=org.id, permissions=ALL)
        party = parties.handle_create_party(
            s, ctx, party_type="organization", display_name="Address Party"
        )[0]
        return factory, org.id, party.id, ctx
    finally:
        s.close()


def _addr(s, ctx, party_id, **kw):
    defaults = {
        "purpose": "registered",
        "address_line1": "  12  Mill Road ",
        "country_code": "pk",
    }
    defaults.update(kw)
    return addresses.handle_create_address(s, ctx, party_id=party_id, **defaults)


def _primaries(s, party_id):
    return (
        s.execute(
            select(PartyAddress).where(
                PartyAddress.party_id == party_id,
                PartyAddress.is_primary.is_(True),
                PartyAddress.is_active.is_(True),
            )
        )
        .scalars()
        .all()
    )


def test_create_normalizes_and_first_is_primary(db_engine) -> None:
    factory, _org_id, party_id, ctx = _seed(db_engine)
    s = factory()
    try:
        a = _addr(s, ctx, party_id)
        assert a.address_line1 == "12 Mill Road"
        assert a.country_code == "PK"
        assert a.is_primary is True
        b = _addr(s, ctx, party_id, purpose="delivery", address_line1="Yard 2")
        assert b.is_primary is False
    finally:
        s.close()


def test_f1_primary_switch_and_deactivate_rules(db_engine) -> None:
    factory, _org_id, party_id, ctx = _seed(db_engine)
    s = factory()
    try:
        a = _addr(s, ctx, party_id)
        b = _addr(s, ctx, party_id, purpose="mailing", address_line1="PO Box 9")
        addresses.handle_update_address(
            s, ctx, party_id=party_id, address_id=b.id, changes={"is_primary": True}
        )
        s.refresh(a)
        assert a.is_primary is False
        assert [p.id for p in _primaries(s, party_id)] == [b.id]
        off = addresses.handle_set_address_active(
            s, ctx, party_id=party_id, address_id=b.id, active=False
        )
        assert off.is_primary is False
        on = addresses.handle_set_address_active(
            s, ctx, party_id=party_id, address_id=b.id, active=True
        )
        assert on.is_primary is False
    finally:
        s.close()


def test_country_and_line1_validation_pre_write(db_engine) -> None:
    factory, _org_id, party_id, ctx = _seed(db_engine)
    s = factory()
    try:
        with pytest.raises(AddressInvalidError):
            _addr(s, ctx, party_id, country_code="PAK")
        s.rollback()
        with pytest.raises(AddressInvalidError):
            _addr(s, ctx, party_id, address_line1="   ")
        s.rollback()
        with pytest.raises(AddressInvalidError):
            _addr(s, ctx, party_id, purpose="warehouse")
        s.rollback()
    finally:
        s.close()
