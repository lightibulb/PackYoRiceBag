"""P3.2 procurement concurrency proof: gate entries, tickets, measurements, finalization.

Real PostgreSQL, independent sessions, Barrier-started races. All assertions are
interleaving-independent invariants. No simulation; real concurrent connections.
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from threading import Barrier, Thread

import pytest
from sqlalchemy.exc import IntegrityError

from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.mdm.infrastructure.models import Party, PartyRole
from pyrb.modules.mdm.infrastructure.product_models import Product
from pyrb.modules.mdm.infrastructure.uom_models import UnitOfMeasure
from pyrb.modules.org.infrastructure.models import Branch, Organization
from pyrb.modules.procurement.application import permissions as pperms
from pyrb.modules.procurement.application.commands import gate_entries, stations, tickets
from pyrb.modules.procurement.domain.errors import (
    ActiveTicketConflictError,
    IdempotencyConflictError,
    InvalidMeasurementPairError,
    InvalidTransitionError,
    MeasurementRoleConflictError,
    TicketFinalizedError,
    TicketVoidedError,
    VehicleVisitConflictError,
)
from pyrb.modules.procurement.infrastructure.weighbridge_models import (
    GateEntry,
    WeighbridgeTicket,
    WeighmentEvent,
)
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = [pytest.mark.concurrency, pytest.mark.db, pytest.mark.timeout(180)]
ALL = frozenset(code for code, _ in pperms.PERMISSIONS)


def _uniq(prefix: str) -> str:
    return f"{prefix}{uuid7().hex[-12:].upper()}"


def _seed(db_engine):
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        actor = User(
            id=uuid7(),
            login_identity=f"p32race-{uuid7()}@example.com",
            password_hash="x",
            display_name="P32 Race",
            is_active=True,
        )
        session.add(actor)
        session.flush()
        org = Organization(id=uuid7(), code=_uniq("P3R"), name="Race Org", status="active")
        session.add(org)
        session.flush()
        branch = Branch(
            id=uuid7(),
            organization_id=org.id,
            code="B1",
            name="Main",
            status="active",
        )
        supplier = Party(
            id=uuid7(),
            organization_id=org.id,
            party_type="organization",
            display_name="Race Supplier",
            display_name_normalized="race supplier",
            status="active",
            created_by_id=actor.id,
            updated_by_id=actor.id,
        )
        transporter = Party(
            id=uuid7(),
            organization_id=org.id,
            party_type="organization",
            display_name="Race Haulage",
            display_name_normalized="race haulage",
            status="active",
            created_by_id=actor.id,
            updated_by_id=actor.id,
        )
        session.add_all([branch, supplier, transporter])
        session.flush()
        session.add(
            PartyRole(
                id=uuid7(),
                organization_id=org.id,
                party_id=supplier.id,
                role_code="supplier",
                is_active=True,
                assigned_by_id=actor.id,
            )
        )
        session.add(
            PartyRole(
                id=uuid7(),
                organization_id=org.id,
                party_id=transporter.id,
                role_code="transporter",
                is_active=True,
                assigned_by_id=actor.id,
            )
        )
        product = Product(
            id=uuid7(),
            organization_id=org.id,
            code="PADDY",
            name="Paddy",
            name_normalized="paddy",
            product_type="goods",
            status="active",
            created_by_id=actor.id,
            updated_by_id=actor.id,
        )
        kg = UnitOfMeasure(
            id=uuid7(),
            organization_id=org.id,
            code="KG",
            name="Kilogram",
            dimension_code="mass",
            factor_to_canonical=Decimal("1"),
            is_canonical=True,
            is_system_defined=True,
            is_active=True,
            created_by_id=actor.id,
            updated_by_id=actor.id,
        )
        session.add_all([product, kg])
        session.commit()
        context = AuthorizationContext(user_id=actor.id, org_id=org.id, permissions=ALL)
        return {
            "factory": factory,
            "org_id": org.id,
            "branch_id": branch.id,
            "supplier_id": supplier.id,
            "transporter_id": transporter.id,
            "product_id": product.id,
            "kg_id": kg.id,
            "context": context,
            "actor_id": actor.id,
        }
    finally:
        session.close()


def _station(seed):
    session = seed["factory"]()
    try:
        station = stations.handle_create_station(
            session,
            seed["context"],
            branch_id=seed["branch_id"],
            code="WB-01",
            name="Main",
        )
        return station.id
    finally:
        session.close()


def _gate(seed, station_id, *, vehicle="RACE-1"):
    session = seed["factory"]()
    try:
        gate = gate_entries.handle_register_gate_entry(
            session,
            seed["context"],
            branch_id=seed["branch_id"],
            vehicle_registration=vehicle,
            transporter_party_id=seed["transporter_id"],
            supplier_party_id=seed["supplier_id"],
        )
        return gate.id
    finally:
        session.close()


def _run_together(calls):
    barrier = Barrier(len(calls))
    results: list[object] = [None] * len(calls)

    def runner(index, fn):
        barrier.wait()
        try:
            results[index] = ("ok", fn())
        except Exception as exc:
            results[index] = ("error", exc)

    threads = [Thread(target=runner, args=(index, fn)) for index, fn in enumerate(calls)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    assert all(not thread.is_alive() for thread in threads), "worker thread hung"
    return results


# --- Concurrent gate-entry creation for the same vehicle ---


def test_concurrent_gate_entry_same_vehicle_only_one_active(db_engine) -> None:
    seed = _seed(db_engine)

    def create():
        session = seed["factory"]()
        try:
            return gate_entries.handle_register_gate_entry(
                session,
                seed["context"],
                branch_id=seed["branch_id"],
                vehicle_registration="RACE-1",
                transporter_party_id=seed["transporter_id"],
            ).id
        finally:
            session.close()

    results = _run_together([create, create])
    ids = [r[1] for r in results if r[0] == "ok"]
    errors = [exc for _, exc in results if isinstance(exc, Exception)]
    assert len(ids) == 1, results
    assert all(isinstance(e, VehicleVisitConflictError) for e in errors), errors

    session = seed["factory"]()
    try:
        active = (
            session.query(GateEntry)
            .filter(
                GateEntry.organization_id == seed["org_id"],
                GateEntry.branch_id == seed["branch_id"],
                GateEntry.vehicle_registration_normalized == "RACE1",
                GateEntry.status.notin_(("departed", "cancelled")),
            )
            .all()
        )
        assert len(active) == 1
    finally:
        session.close()


# --- Concurrent ticket creation for the same gate entry ---


def test_concurrent_ticket_same_gate_entry_only_one_active(db_engine) -> None:
    seed = _seed(db_engine)
    station_id = _station(seed)
    gate_id = _gate(seed, station_id)

    def create():
        session = seed["factory"]()
        try:
            return tickets.handle_create_ticket(
                session, seed["context"], gate_entry_id=gate_id, station_id=station_id
            ).id
        finally:
            session.close()

    results = _run_together([create, create])
    ids = [r[1] for r in results if r[0] == "ok"]
    errors = [exc for _, exc in results if isinstance(exc, Exception)]
    assert len(ids) == 1, results
    assert all(isinstance(e, ActiveTicketConflictError) for e in errors), errors

    session = seed["factory"]()
    try:
        tickets_ = (
            session.query(WeighbridgeTicket)
            .filter(
                WeighbridgeTicket.organization_id == seed["org_id"],
                WeighbridgeTicket.gate_entry_id == gate_id,
                WeighbridgeTicket.status != "voided",
            )
            .all()
        )
        assert len(tickets_) == 1
    finally:
        session.close()


# --- Concurrent measurement for the same role ---


def test_concurrent_measurement_same_role_only_one_active(db_engine) -> None:
    seed = _seed(db_engine)
    station_id = _station(seed)
    gate_id = _gate(seed, station_id)
    session = seed["factory"]()
    try:
        ticket = tickets.handle_create_ticket(
            session, seed["context"], gate_entry_id=gate_id, station_id=station_id
        )
        session.commit()
        ticket_id = ticket.id
    finally:
        session.close()

    def weigh():
        session = seed["factory"]()
        try:
            return tickets.handle_record_measurement(
                session,
                seed["context"],
                ticket_id=ticket_id,
                measurement_role="loaded",
                weight_value="18000",
                unit_id=seed["kg_id"],
                measured_at=datetime.now(UTC),
            ).id
        finally:
            session.close()

    results = _run_together([weigh, weigh])
    ids = [r[1] for r in results if r[0] == "ok"]
    errors = [exc for _, exc in results if isinstance(exc, Exception)]
    assert len(ids) == 1, results
    assert all(isinstance(e, MeasurementRoleConflictError) for e in errors), errors

    session = seed["factory"]()
    try:
        active = (
            session.query(WeighmentEvent)
            .filter(
                WeighmentEvent.organization_id == seed["org_id"],
                WeighmentEvent.ticket_id == ticket_id,
                WeighmentEvent.measurement_role == "loaded",
                WeighmentEvent.is_active.is_(True),
            )
            .all()
        )
        assert len(active) == 1
    finally:
        session.close()


# --- Concurrent finalization: only one effective finalization ---


def test_concurrent_finalization_only_one_finalized(db_engine) -> None:
    seed = _seed(db_engine)
    station_id = _station(seed)
    gate_id = _gate(seed, station_id)
    session = seed["factory"]()
    try:
        ticket = tickets.handle_create_ticket(
            session, seed["context"], gate_entry_id=gate_id, station_id=station_id
        )
        tickets.handle_record_measurement(
            session,
            seed["context"],
            ticket_id=ticket.id,
            measurement_role="loaded",
            weight_value="18000",
            unit_id=seed["kg_id"],
            measured_at=datetime.now(UTC),
        )
        tickets.handle_record_measurement(
            session,
            seed["context"],
            ticket_id=ticket.id,
            measurement_role="empty",
            weight_value="8000",
            unit_id=seed["kg_id"],
            measured_at=datetime.now(UTC),
        )
        session.commit()
        ticket_id = ticket.id
    finally:
        session.close()

    def finalize():
        session = seed["factory"]()
        try:
            return tickets.handle_finalize_ticket(session, seed["context"], ticket_id=ticket_id).id
        finally:
            session.close()

    results = _run_together([finalize, finalize])
    ids = [r[1] for r in results if r[0] == "ok"]
    errors = [exc for _, exc in results if isinstance(exc, Exception)]
    assert len(ids) == 1, results
    assert all(isinstance(e, TicketFinalizedError) for e in errors), errors

    session = seed["factory"]()
    try:
        ticket = session.get(WeighbridgeTicket, ticket_id)
        assert ticket.status == "finalized"
        assert ticket.net_load_weight == Decimal("10000.000000000000")
    finally:
        session.close()


# --- Reweigh racing with finalization: consistent authoritative pair ---


def test_concurrent_reweigh_race_finalization(db_engine) -> None:
    seed = _seed(db_engine)
    station_id = _station(seed)
    gate_id = _gate(seed, station_id)
    session = seed["factory"]()
    try:
        ticket = tickets.handle_create_ticket(
            session, seed["context"], gate_entry_id=gate_id, station_id=station_id
        )
        tickets.handle_record_measurement(
            session,
            seed["context"],
            ticket_id=ticket.id,
            measurement_role="loaded",
            weight_value="18000",
            unit_id=seed["kg_id"],
            measured_at=datetime.now(UTC),
        )
        tickets.handle_record_measurement(
            session,
            seed["context"],
            ticket_id=ticket.id,
            measurement_role="empty",
            weight_value="8000",
            unit_id=seed["kg_id"],
            measured_at=datetime.now(UTC),
        )
        session.commit()
        ticket_id = ticket.id
    finally:
        session.close()

    def reweigh():
        session = seed["factory"]()
        try:
            return tickets.handle_reweigh_measurement(
                session,
                seed["context"],
                ticket_id=ticket_id,
                measurement_role="loaded",
                weight_value="18100",
                unit_id=seed["kg_id"],
                measured_at=datetime.now(UTC),
                reweigh_reason="correction",
            ).id
        finally:
            session.close()

    def finalize():
        session = seed["factory"]()
        try:
            return tickets.handle_finalize_ticket(session, seed["context"], ticket_id=ticket_id).id
        finally:
            session.close()

    results = _run_together([reweigh, finalize])
    ok_count = sum(1 for kind, _ in results if kind == "ok")
    errors = [exc for _, exc in results if isinstance(exc, Exception)]
    # Serialization allows either order: reweigh-then-finalize (both succeed,
    # net uses the replacement) or finalize-then-reweigh (reweigh is rejected,
    # net uses the original). Finalization always succeeds; reweigh fails only
    # when finalization won the lock.
    assert ok_count in (1, 2), results
    assert all(isinstance(e, TicketFinalizedError) for e in errors), errors
    if errors:
        assert ok_count == 1, results
    else:
        assert ok_count == 2, results

    session = seed["factory"]()
    try:
        ticket = session.get(WeighbridgeTicket, ticket_id)
        assert ticket.status == "finalized"
        loaded = (
            session.query(WeighmentEvent)
            .filter(
                WeighmentEvent.ticket_id == ticket_id,
                WeighmentEvent.measurement_role == "loaded",
                WeighmentEvent.is_active.is_(True),
            )
            .all()
        )
        empty = (
            session.query(WeighmentEvent)
            .filter(
                WeighmentEvent.ticket_id == ticket_id,
                WeighmentEvent.measurement_role == "empty",
                WeighmentEvent.is_active.is_(True),
            )
            .all()
        )
        assert len(loaded) == 1
        assert len(empty) == 1
        assert ticket.loaded_weighment_event_id == loaded[0].id
        assert ticket.empty_weighment_event_id == empty[0].id
        assert ticket.loaded_weight_canonical == loaded[0].canonical_weight
        assert ticket.empty_weight_canonical == empty[0].canonical_weight
        assert ticket.net_load_weight == (loaded[0].canonical_weight - empty[0].canonical_weight)
        if errors:
            assert ticket.net_load_weight == Decimal("10000.000000000000")
        else:
            assert ticket.net_load_weight == Decimal("10100.000000000000")
    finally:
        session.close()


# --- Idempotency key conflict on gate registration ---


def test_concurrent_idempotency_conflict_same_key_different_payload(db_engine) -> None:
    seed = _seed(db_engine)
    key = f"idem-{uuid7()}"

    def register_a():
        session = seed["factory"]()
        try:
            return gate_entries.handle_register_gate_entry(
                session,
                seed["context"],
                branch_id=seed["branch_id"],
                vehicle_registration="RI-1",
                idempotency_key=key,
            ).id
        finally:
            session.close()

    def register_b():
        session = seed["factory"]()
        try:
            return gate_entries.handle_register_gate_entry(
                session,
                seed["context"],
                branch_id=seed["branch_id"],
                vehicle_registration="RI-2",
                idempotency_key=key,
            ).id
        finally:
            session.close()

    results = _run_together([register_a, register_b])
    ids = [r[1] for r in results if r[0] == "ok"]
    errors = [exc for _, exc in results if isinstance(exc, Exception)]
    assert len(ids) == 1, results
    assert all(isinstance(e, IdempotencyConflictError) for e in errors), errors


# --- Concurrent document numbering yields unique gate-entry numbers ---


def test_concurrent_numbering_unique(db_engine) -> None:
    seed = _seed(db_engine)
    numbers = []

    def create(index):
        session = seed["factory"]()
        try:
            gate = gate_entries.handle_register_gate_entry(
                session,
                seed["context"],
                branch_id=seed["branch_id"],
                vehicle_registration=f"NUM-{index}",
                transporter_party_id=seed["transporter_id"],
            )
            numbers.append(gate.gate_entry_number)
            return gate.id
        finally:
            session.close()

    _run_together([lambda: create(1), lambda: create(2)])
    assert len(set(numbers)) == 2, numbers
    assert all(n.startswith("GE-") for n in numbers), numbers


# --- Void racing with finalization ---


def test_concurrent_void_race_finalization(db_engine) -> None:
    seed = _seed(db_engine)
    station_id = _station(seed)
    gate_id = _gate(seed, station_id)
    session = seed["factory"]()
    try:
        ticket = tickets.handle_create_ticket(
            session, seed["context"], gate_entry_id=gate_id, station_id=station_id
        )
        tickets.handle_record_measurement(
            session,
            seed["context"],
            ticket_id=ticket.id,
            measurement_role="loaded",
            weight_value="18000",
            unit_id=seed["kg_id"],
            measured_at=datetime.now(UTC),
        )
        tickets.handle_record_measurement(
            session,
            seed["context"],
            ticket_id=ticket.id,
            measurement_role="empty",
            weight_value="8000",
            unit_id=seed["kg_id"],
            measured_at=datetime.now(UTC),
        )
        session.commit()
        ticket_id = ticket.id
    finally:
        session.close()

    def finalize():
        session = seed["factory"]()
        try:
            return tickets.handle_finalize_ticket(session, seed["context"], ticket_id=ticket_id).id
        finally:
            session.close()

    def void_it():
        session = seed["factory"]()
        try:
            return tickets.handle_void_ticket(
                session, seed["context"], ticket_id=ticket_id, reason="cancelled"
            ).id
        finally:
            session.close()

    results = _run_together([finalize, void_it])
    ok_count = sum(1 for kind, _ in results if kind == "ok")
    errors = [exc for _, exc in results if isinstance(exc, Exception)]
    # Serialization allows either order: finalize-then-void (both succeed,
    # finalized evidence is preserved and then voided) or void-then-finalize
    # (finalization is rejected because the ticket is voided). The void always
    # succeeds, so the final status is always voided.
    assert ok_count in (1, 2), results
    assert all(isinstance(e, TicketVoidedError) for e in errors), errors
    if errors:
        assert ok_count == 1, results
    else:
        assert ok_count == 2, results

    session = seed["factory"]()
    try:
        ticket = session.get(WeighbridgeTicket, ticket_id)
        assert ticket.status == "voided"
        assert ticket.void_reason == "cancelled"
        if errors:
            assert ticket.finalized_at is None
            assert ticket.net_load_weight is None
        else:
            assert ticket.finalized_at is not None
            assert ticket.net_load_weight == Decimal("10000.000000000000")
    finally:
        session.close()


# --- Transaction rollback on invalid finalization ---


def test_transaction_rollback_on_invalid_finalization(db_engine) -> None:
    seed = _seed(db_engine)
    station_id = _station(seed)
    gate_id = _gate(seed, station_id)
    session = seed["factory"]()
    try:
        ticket = tickets.handle_create_ticket(
            session, seed["context"], gate_entry_id=gate_id, station_id=station_id
        )
        tickets.handle_record_measurement(
            session,
            seed["context"],
            ticket_id=ticket.id,
            measurement_role="loaded",
            weight_value="7000",
            unit_id=seed["kg_id"],
            measured_at=datetime.now(UTC),
        )
        tickets.handle_record_measurement(
            session,
            seed["context"],
            ticket_id=ticket.id,
            measurement_role="empty",
            weight_value="8000",
            unit_id=seed["kg_id"],
            measured_at=datetime.now(UTC),
        )
        session.commit()
        ticket_id = ticket.id
    finally:
        session.close()

    failing = seed["factory"]()
    try:
        with pytest.raises(InvalidMeasurementPairError):
            tickets.handle_finalize_ticket(failing, seed["context"], ticket_id=ticket_id)
    finally:
        failing.rollback()
        failing.close()

    session = seed["factory"]()
    try:
        ticket = session.get(WeighbridgeTicket, ticket_id)
        assert ticket.status == "ready_for_finalization"
        assert ticket.finalized_at is None
        assert ticket.net_load_weight is None
        assert ticket.loaded_weighment_event_id is None
    finally:
        session.close()


# --- Referential integrity ---


def test_referential_integrity_rejects_unknown_unit(db_engine) -> None:
    seed = _seed(db_engine)
    station_id = _station(seed)
    gate_id = _gate(seed, station_id)
    session = seed["factory"]()
    try:
        ticket = tickets.handle_create_ticket(
            session, seed["context"], gate_entry_id=gate_id, station_id=station_id
        )
        session.commit()
        ticket_id = ticket.id
    finally:
        session.close()

    session = seed["factory"]()
    try:
        event = WeighmentEvent(
            id=uuid7(),
            organization_id=seed["org_id"],
            branch_id=seed["branch_id"],
            ticket_id=ticket_id,
            gate_entry_id=gate_id,
            station_id=station_id,
            measurement_role="loaded",
            sequence_no=1,
            weight_value=Decimal("1"),
            unit_id=uuid7(),  # does not exist
            unit_code_snapshot="KG",
            unit_factor_snapshot=Decimal("1"),
            dimension_code="mass",
            canonical_weight=Decimal("1"),
            entry_source="manual",
            is_active=True,
            supersedes_event_id=None,
            reweigh_reason=None,
            measured_at=datetime.now(UTC),
            recorded_by_id=seed["actor_id"],
        )
        session.add(event)
        with pytest.raises(IntegrityError):
            session.commit()
    finally:
        session.rollback()
        session.close()


# --- Decimal persistence ---


def test_decimal_persistence_canonical_weight(db_engine) -> None:
    seed = _seed(db_engine)
    factor = Decimal("37.32417216")
    session = seed["factory"]()
    try:
        maund = UnitOfMeasure(
            id=uuid7(),
            organization_id=seed["org_id"],
            code="MAUND",
            name="Maund",
            dimension_code="mass",
            factor_to_canonical=factor,
            is_canonical=False,
            is_system_defined=False,
            is_active=True,
            created_by_id=seed["actor_id"],
            updated_by_id=seed["actor_id"],
        )
        session.add(maund)
        session.commit()
        maund_id = maund.id
    finally:
        session.close()

    station_id = _station(seed)
    gate_id = _gate(seed, station_id)
    session = seed["factory"]()
    try:
        ticket = tickets.handle_create_ticket(
            session, seed["context"], gate_entry_id=gate_id, station_id=station_id
        )
        tickets.handle_record_measurement(
            session,
            seed["context"],
            ticket_id=ticket.id,
            measurement_role="loaded",
            weight_value="100",
            unit_id=maund_id,
            measured_at=datetime.now(UTC),
        )
        tickets.handle_record_measurement(
            session,
            seed["context"],
            ticket_id=ticket.id,
            measurement_role="empty",
            weight_value="10",
            unit_id=maund_id,
            measured_at=datetime.now(UTC),
        )
        session.commit()
        ticket_id = ticket.id
    finally:
        session.close()

    session = seed["factory"]()
    try:
        result = tickets.handle_finalize_ticket(session, seed["context"], ticket_id=ticket_id)
        assert result.net_load_weight == Decimal("3359.175494400000")
        assert result.net_load_unit_code == "KG"
    finally:
        session.close()
    session = seed["factory"]()
    try:
        ticket = session.get(WeighbridgeTicket, ticket_id)
        assert ticket.net_load_weight == Decimal("3359.175494400000")
    finally:
        session.close()


# --- Departure racing with finalization ---


def test_concurrent_departure_race_finalization(db_engine) -> None:
    seed = _seed(db_engine)
    station_id = _station(seed)
    gate_id = _gate(seed, station_id)
    session = seed["factory"]()
    try:
        ticket = tickets.handle_create_ticket(
            session, seed["context"], gate_entry_id=gate_id, station_id=station_id
        )
        tickets.handle_record_measurement(
            session,
            seed["context"],
            ticket_id=ticket.id,
            measurement_role="loaded",
            weight_value="18000",
            unit_id=seed["kg_id"],
            measured_at=datetime.now(UTC),
        )
        tickets.handle_record_measurement(
            session,
            seed["context"],
            ticket_id=ticket.id,
            measurement_role="empty",
            weight_value="8000",
            unit_id=seed["kg_id"],
            measured_at=datetime.now(UTC),
        )
        session.commit()
        ticket_id = ticket.id
    finally:
        session.close()

    def depart():
        session = seed["factory"]()
        try:
            return gate_entries.handle_depart_gate_entry(
                session, seed["context"], gate_entry_id=gate_id
            ).id
        finally:
            session.close()

    def finalize():
        session = seed["factory"]()
        try:
            return tickets.handle_finalize_ticket(session, seed["context"], ticket_id=ticket_id).id
        finally:
            session.close()

    results = _run_together([depart, finalize])
    ok_count = sum(1 for kind, _ in results if kind == "ok")
    errors = [exc for _, exc in results if isinstance(exc, Exception)]
    # Departure always succeeds (from weighing/weighment_completed). Finalization
    # succeeds only when it wins the gate lock; once the visit has departed, a
    # new finalization is refused.
    assert ok_count in (1, 2), results
    assert all(isinstance(e, InvalidTransitionError) for e in errors), errors
    if errors:
        assert ok_count == 1, results
    else:
        assert ok_count == 2, results

    session = seed["factory"]()
    try:
        gate = session.get(GateEntry, gate_id)
        ticket = session.get(WeighbridgeTicket, ticket_id)
        assert gate.status == "departed"
        assert gate.departure_at is not None
        if errors:
            assert ticket.status == "ready_for_finalization"
            assert ticket.finalized_at is None
            assert ticket.net_load_weight is None
        else:
            assert ticket.status == "finalized"
            assert ticket.net_load_weight == Decimal("10000.000000000000")
    finally:
        session.close()
