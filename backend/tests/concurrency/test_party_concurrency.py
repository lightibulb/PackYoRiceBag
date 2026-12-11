# P2.1 concurrency proofs. Real PostgreSQL, one connection per thread,
# barrier-synchronized (P0.4 D7). Explicit markers: concurrency dir gets no
# auto-marker from conftest.
from __future__ import annotations

from threading import Barrier, Thread

import pytest
from sqlalchemy import func, select

from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.mdm.application import permissions as perms
from pyrb.modules.mdm.application.commands import addresses, contacts, parties, roles
from pyrb.modules.mdm.application.errors import RoleConflictError
from pyrb.modules.mdm.infrastructure.models import Party, PartyAddress, PartyContact, PartyRole
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.audit.catalogue import (
    MDM_PARTY_DEACTIVATED,
    MDM_PARTY_ROLE_ASSIGNED,
    MDM_PARTY_UPDATED,
)
from pyrb.platform.audit.models import AuditEvent
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = [pytest.mark.concurrency, pytest.mark.db, pytest.mark.timeout(120)]
ALL = frozenset(code for code, _ in perms.PERMISSIONS)


def _seed(db_engine):
    factory = create_session_factory(db_engine)
    s = factory()
    try:
        org = Organization(id=uuid7(), code=f"pc-{uuid7()}", name="PC", status="active")
        s.add(org)
        s.commit()
        actor = User(
            id=uuid7(),
            login_identity=f"pc-{uuid7()}@example.com",
            password_hash=hash_password("pc-password"),
            display_name="PC",
            is_active=True,
        )
        s.add(actor)
        s.commit()
        ctx = AuthorizationContext(user_id=actor.id, org_id=org.id, permissions=ALL)
        p = parties.handle_create_party(s, ctx, party_type="individual", display_name="Race Party")[
            0
        ]
        return factory, org.id, p.id, ctx
    finally:
        s.close()


def _run(workers):
    errors: list[BaseException] = []

    def wrap(fn):
        def runner():
            try:
                fn()
            except BaseException as exc:
                errors.append(exc)

        return runner

    threads = [Thread(target=wrap(w)) for w in workers]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    assert not any(t.is_alive() for t in threads), "worker hung: probable deadlock"
    return errors


def _audit_count(s, org_id, action):
    return s.execute(
        select(func.count())
        .select_from(AuditEvent)
        .where(AuditEvent.org_id == org_id, AuditEvent.action == action)
    ).scalar_one()


def test_concurrent_same_role_assign_yields_one_row_one_audit(db_engine) -> None:
    factory, org_id, party_id, ctx = _seed(db_engine)
    attempts = 4
    barrier = Barrier(attempts)
    conflicts: list[str] = []

    def worker():
        s = factory()
        try:
            barrier.wait(timeout=30)
            try:
                roles.handle_assign_role(s, ctx, party_id=party_id, role_code="farmer")
            except RoleConflictError:
                conflicts.append("conflict")
        finally:
            s.close()

    errors = _run([worker for _ in range(attempts)])
    assert not errors, errors
    s = factory()
    try:
        rows = (
            s.execute(
                select(PartyRole).where(
                    PartyRole.party_id == party_id, PartyRole.role_code == "farmer"
                )
            )
            .scalars()
            .all()
        )
        assert len(rows) == 1 and rows[0].is_active is True
        assert _audit_count(s, org_id, MDM_PARTY_ROLE_ASSIGNED) == 1
    finally:
        s.close()


def _primary_race(db_engine, kind: str) -> None:
    factory, _org_id, party_id, ctx = _seed(db_engine)
    s = factory()
    try:
        if kind == "contact":
            a, _ = contacts.handle_create_contact(
                s, ctx, party_id=party_id, purpose="general", phone="03001111111"
            )
            b, _ = contacts.handle_create_contact(
                s, ctx, party_id=party_id, purpose="sales", phone="03002222222"
            )
        else:
            a = addresses.handle_create_address(
                s,
                ctx,
                party_id=party_id,
                purpose="registered",
                address_line1="A",
                country_code="PK",
            )
            b = addresses.handle_create_address(
                s,
                ctx,
                party_id=party_id,
                purpose="delivery",
                address_line1="B",
                country_code="PK",
            )
        ids = (a.id, b.id)
    finally:
        s.close()
    barrier = Barrier(2)

    def make_worker(target_id):
        def worker():
            s = factory()
            try:
                barrier.wait(timeout=30)
                if kind == "contact":
                    contacts.handle_update_contact(
                        s,
                        ctx,
                        party_id=party_id,
                        contact_id=target_id,
                        changes={"is_primary": True},
                    )
                else:
                    addresses.handle_update_address(
                        s,
                        ctx,
                        party_id=party_id,
                        address_id=target_id,
                        changes={"is_primary": True},
                    )
            finally:
                s.close()

        return worker

    errors = _run([make_worker(ids[0]), make_worker(ids[1])])
    assert not errors, errors
    s = factory()
    try:
        model = PartyContact if kind == "contact" else PartyAddress
        primaries = (
            s.execute(
                select(model).where(
                    model.party_id == party_id,
                    model.is_primary.is_(True),
                    model.is_active.is_(True),
                )
            )
            .scalars()
            .all()
        )
        assert len(primaries) == 1
        assert primaries[0].id in ids
    finally:
        s.close()


def test_concurrent_primary_contact_switch_keeps_exactly_one(db_engine) -> None:
    _primary_race(db_engine, "contact")


def test_concurrent_primary_address_switch_keeps_exactly_one(db_engine) -> None:
    _primary_race(db_engine, "address")


def test_concurrent_deactivation_emits_exactly_one_audit(db_engine) -> None:
    factory, org_id, party_id, ctx = _seed(db_engine)
    attempts = 5
    barrier = Barrier(attempts)

    def worker():
        s = factory()
        try:
            barrier.wait(timeout=30)
            parties.handle_set_party_active(s, ctx, party_id=party_id, active=False)
        finally:
            s.close()

    errors = _run([worker for _ in range(attempts)])
    assert not errors, errors
    s = factory()
    try:
        row = s.get(Party, party_id)
        assert row.status == "inactive"
        assert _audit_count(s, org_id, MDM_PARTY_DEACTIVATED) == 1
    finally:
        s.close()


def test_concurrent_disjoint_updates_do_not_lose_fields(db_engine) -> None:
    factory, org_id, party_id, ctx = _seed(db_engine)
    barrier = Barrier(2)

    def make_worker(changes):
        def worker():
            s = factory()
            try:
                barrier.wait(timeout=30)
                parties.handle_update_party(s, ctx, party_id=party_id, changes=changes)
            finally:
                s.close()

        return worker

    errors = _run(
        [
            make_worker({"legal_name": "Legal Name"}),
            make_worker({"trading_name": "Trading Name"}),
        ]
    )
    assert not errors, errors
    s = factory()
    try:
        row = s.get(Party, party_id)
        assert row.legal_name == "Legal Name"
        assert row.trading_name == "Trading Name"
        assert _audit_count(s, org_id, MDM_PARTY_UPDATED) == 2
    finally:
        s.close()
