# P2.1 security: cross-tenant IDOR, composite FKs, immutability triggers.
from __future__ import annotations

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, ProgrammingError

from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.mdm.application import permissions as perms
from pyrb.modules.mdm.application import queries
from pyrb.modules.mdm.application.commands import addresses, contacts, parties, roles
from pyrb.modules.mdm.application.errors import (
    PartyAddressNotFoundError,
    PartyContactNotFoundError,
    PartyNotFoundError,
    PartyRoleNotFoundError,
)
from pyrb.modules.mdm.infrastructure.models import Party, PartyContact
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = [pytest.mark.db, pytest.mark.security]
ALL = frozenset(code for code, _ in perms.PERMISSIONS)


def _ctx(s, org_id):
    actor = User(
        id=uuid7(),
        login_identity=f"ti-{uuid7()}@example.com",
        password_hash=hash_password("ti-password"),
        display_name="TI",
        is_active=True,
    )
    s.add(actor)
    s.commit()
    return AuthorizationContext(user_id=actor.id, org_id=org_id, permissions=ALL)


def _seed(db_engine):
    factory = create_session_factory(db_engine)
    s = factory()
    try:
        a = Organization(id=uuid7(), code=f"ta-{uuid7()}", name="Same Name", status="active")
        b = Organization(id=uuid7(), code=f"tb-{uuid7()}", name="Same Name", status="active")
        s.add_all([a, b])
        s.commit()
        ctx_a, ctx_b = _ctx(s, a.id), _ctx(s, b.id)
        pa = parties.handle_create_party(
            s,
            ctx_a,
            party_type="individual",
            display_name="Ali Traders",
            external_ref="SHARED-KEY",
        )[0]
        pb = parties.handle_create_party(
            s,
            ctx_b,
            party_type="individual",
            display_name="Ali Traders",
            external_ref="SHARED-KEY",
        )[0]  # same external_ref in ANOTHER org is allowed (tenant-scoped)
        ra = roles.handle_assign_role(s, ctx_a, party_id=pa.id, role_code="farmer")
        ca, _ = contacts.handle_create_contact(
            s, ctx_a, party_id=pa.id, purpose="general", phone="03001234567"
        )
        aa = addresses.handle_create_address(
            s,
            ctx_a,
            party_id=pa.id,
            purpose="registered",
            address_line1="Mill Road",
            country_code="PK",
        )
        return factory, a.id, b.id, ctx_a, ctx_b, pa.id, pb.id, ra.id, ca.id, aa.id
    finally:
        s.close()


def test_cross_tenant_reads_updates_and_nested_access_all_denied(db_engine) -> None:
    (factory, _org_a, org_b, _ctx_a, ctx_b, pa, _pb, ra, ca, aa) = _seed(db_engine)
    s = factory()
    try:
        assert queries.get_party(s, pa, org_b) is None
        assert queries.has_active_role(s, org_b, pa, "farmer") is False
        with pytest.raises(PartyNotFoundError):
            parties.handle_update_party(s, ctx_b, party_id=pa, changes={"display_name": "Hacked"})
        s.rollback()
        with pytest.raises(PartyNotFoundError):
            parties.handle_set_party_active(s, ctx_b, party_id=pa, active=False)
        s.rollback()
        with pytest.raises(PartyNotFoundError):
            roles.handle_assign_role(s, ctx_b, party_id=pa, role_code="customer")
        s.rollback()
        with pytest.raises(PartyNotFoundError):
            roles.handle_deactivate_role(s, ctx_b, party_id=pa, assignment_id=ra)
        s.rollback()
        with pytest.raises(PartyNotFoundError):
            contacts.handle_update_contact(
                s, ctx_b, party_id=pa, contact_id=ca, changes={"phone": "03009999999"}
            )
        s.rollback()
        with pytest.raises(PartyNotFoundError):
            addresses.handle_set_address_active(s, ctx_b, party_id=pa, address_id=aa, active=False)
        s.rollback()
        with pytest.raises(PartyNotFoundError):
            queries.list_contacts(s, org_b, pa, limit=10, offset=0)
        with pytest.raises(PartyNotFoundError):
            queries.list_addresses(s, org_b, pa, limit=10, offset=0)
        # Victim untouched.
        s.expire_all()
        victim = s.get(Party, pa)
        assert victim.display_name == "Ali Traders" and victim.status == "active"
    finally:
        s.close()


def test_list_and_search_never_leak_foreign_rows(db_engine) -> None:
    (factory, org_a, org_b, _ctx_a, _ctx_b, pa, pb, _ra, _ca, _aa) = _seed(db_engine)
    s = factory()
    try:
        rows_b = queries.list_parties(s, org_b, q="Ali")
        assert [r.id for r in rows_b] == [pb]
        rows_a = queries.list_parties(s, org_a, role_code="farmer")
        assert [r.id for r in rows_a] == [pa]
        assert queries.list_parties(s, org_b, role_code="farmer") == []
    finally:
        s.close()


def test_child_cannot_reference_foreign_party_at_db_layer(db_engine) -> None:
    (factory, _org_a, org_b, _ctx_a, ctx_b, pa, _pb, _ra, _ca, _aa) = _seed(db_engine)
    s = factory()
    try:
        bad = PartyContact(
            id=uuid7(),
            organization_id=org_b,
            party_id=pa,
            purpose="general",
            phone="03001234567",
            phone_normalized="03001234567",
            is_primary=False,
            is_active=True,
            created_by_id=ctx_b.user_id,
            updated_by_id=ctx_b.user_id,
        )
        s.add(bad)
        with pytest.raises(IntegrityError) as caught:
            s.commit()
        s.rollback()
        name = getattr(getattr(caught.value.orig, "diag", None), "constraint_name", "")
        assert name == "fk_party_contact_party_org"
    finally:
        s.close()


def test_scope_type_and_role_code_are_immutable_via_direct_sql(db_engine) -> None:
    (factory, _org_a, org_b, _ctx_a, _ctx_b, pa, pb, ra, ca, aa) = _seed(db_engine)
    s = factory()
    try:
        for stmt, params in (
            ("UPDATE mdm.party SET organization_id = :o WHERE id = :p", {"o": org_b, "p": pa}),
            ("UPDATE mdm.party SET party_type = 'organization' WHERE id = :p", {"p": pa}),
            ("UPDATE mdm.party_role SET role_code = 'customer' WHERE id = :r", {"r": ra}),
            ("UPDATE mdm.party_role SET party_id = :q WHERE id = :r", {"q": pb, "r": ra}),
            ("UPDATE mdm.party_contact SET party_id = :q WHERE id = :c", {"q": pb, "c": ca}),
            ("UPDATE mdm.party_address SET party_id = :q WHERE id = :a", {"q": pb, "a": aa}),
        ):
            with pytest.raises((IntegrityError, ProgrammingError)):
                s.execute(text(stmt), params)
            s.rollback()
    finally:
        s.close()


def test_not_found_codes_for_foreign_nested_ids_under_own_party(db_engine) -> None:
    (factory, _org_a, _org_b, ctx_a, _ctx_b, pa, _pb, _ra, _ca, _aa) = _seed(db_engine)
    s = factory()
    try:
        with pytest.raises(PartyContactNotFoundError):
            contacts.handle_set_contact_active(
                s, ctx_a, party_id=pa, contact_id=uuid7(), active=False
            )
        s.rollback()
        with pytest.raises(PartyAddressNotFoundError):
            addresses.handle_update_address(
                s, ctx_a, party_id=pa, address_id=uuid7(), changes={"locality": "X"}
            )
        s.rollback()
        with pytest.raises(PartyRoleNotFoundError):
            roles.handle_deactivate_role(s, ctx_a, party_id=pa, assignment_id=uuid7())
        s.rollback()
    finally:
        s.close()
