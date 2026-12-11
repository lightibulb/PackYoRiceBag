# P2.1 ADR-028: ALL mdm writes denied on inactive org; reads allowed.
from __future__ import annotations

import pytest
from sqlalchemy import text

from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.mdm.application import permissions as perms
from pyrb.modules.mdm.application import queries
from pyrb.modules.mdm.application.commands import addresses, contacts, parties, roles
from pyrb.modules.org.application.errors import OrganizationInactiveError
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = pytest.mark.db
ALL = frozenset(code for code, _ in perms.PERMISSIONS)


def test_inactive_org_denies_every_mdm_write_but_not_reads(db_engine) -> None:
    factory = create_session_factory(db_engine)
    s = factory()
    try:
        org = Organization(id=uuid7(), code=f"io-{uuid7()}", name="IO", status="active")
        s.add(org)
        s.commit()
        actor = User(
            id=uuid7(),
            login_identity=f"io-{uuid7()}@example.com",
            password_hash=hash_password("io-password"),
            display_name="IO",
            is_active=True,
        )
        s.add(actor)
        s.commit()
        ctx = AuthorizationContext(user_id=actor.id, org_id=org.id, permissions=ALL)
        p = parties.handle_create_party(s, ctx, party_type="individual", display_name="IO Party")[0]
        r = roles.handle_assign_role(s, ctx, party_id=p.id, role_code="farmer")
        c, _ = contacts.handle_create_contact(
            s, ctx, party_id=p.id, purpose="general", phone="03001234567"
        )
        a = addresses.handle_create_address(
            s,
            ctx,
            party_id=p.id,
            purpose="registered",
            address_line1="Road 1",
            country_code="PK",
        )
        s.execute(
            text("UPDATE org.organization SET status = 'inactive' WHERE id = :id"),
            {"id": org.id},
        )
        s.commit()
        writes = (
            lambda: parties.handle_create_party(
                s, ctx, party_type="individual", display_name="New"
            ),
            lambda: parties.handle_update_party(s, ctx, party_id=p.id, changes={"legal_name": "X"}),
            lambda: parties.handle_set_party_active(s, ctx, party_id=p.id, active=False),
            lambda: roles.handle_assign_role(s, ctx, party_id=p.id, role_code="customer"),
            lambda: roles.handle_deactivate_role(s, ctx, party_id=p.id, assignment_id=r.id),
            lambda: contacts.handle_create_contact(
                s, ctx, party_id=p.id, purpose="general", phone="03007654321"
            ),
            lambda: contacts.handle_set_contact_active(
                s, ctx, party_id=p.id, contact_id=c.id, active=False
            ),
            lambda: addresses.handle_create_address(
                s,
                ctx,
                party_id=p.id,
                purpose="mailing",
                address_line1="Road 2",
                country_code="PK",
            ),
            lambda: addresses.handle_set_address_active(
                s, ctx, party_id=p.id, address_id=a.id, active=False
            ),
        )
        for write in writes:
            with pytest.raises(OrganizationInactiveError):
                write()
            s.rollback()
        # Reads remain available (ADR-028).
        assert queries.get_party(s, p.id, org.id) is not None
        assert len(queries.list_party_roles(s, org.id, p.id)) == 1
        assert len(queries.list_contacts(s, org.id, p.id, limit=10, offset=0)) == 1
        assert len(queries.list_addresses(s, org.id, p.id, limit=10, offset=0)) == 1
    finally:
        s.close()
