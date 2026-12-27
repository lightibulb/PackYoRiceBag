"""P3.2 HTTP + DB integration tests for gate entries and weighbridge operations.

Real PostgreSQL. Marker db/security (also integration by directory auto-marker).
These verify the central invariant: a gate entry establishes a visit, a weighment
establishes a measurement, and a finalized ticket establishes physical net load.
None of these establishes quality acceptance, payable quantity, or inventory
ownership.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from pyrb.config import Settings
from pyrb.main import create_app
from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.infrastructure.authorization_repositories import PermissionRepository
from pyrb.modules.iam.infrastructure.models import Grant, Membership, Role, RolePermission, User
from pyrb.modules.mdm.infrastructure.models import Party, PartyRole
from pyrb.modules.mdm.infrastructure.product_models import Product
from pyrb.modules.mdm.infrastructure.uom_models import UnitOfMeasure
from pyrb.modules.org.infrastructure.models import Branch, Organization
from pyrb.modules.procurement.application import permissions as pperms
from pyrb.modules.procurement.infrastructure.models import (
    PurchaseOrder,
)
from pyrb.modules.procurement.infrastructure.weighbridge_models import (
    GateEntry,
    WeighbridgeStation,
    WeighbridgeTicket,
    WeighmentEvent,
)
from pyrb.platform.audit.models import AuditEvent
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = [pytest.mark.db, pytest.mark.security]
PASSWORD = "p32-api-password"
KG_CODE = "KG"
MAUND_FACTOR = Decimal("37.32417216")


def _dec(value) -> Decimal:
    return Decimal(str(value))


def _uniq(prefix: str) -> str:
    return f"{prefix}{uuid7().hex[-12:].upper()}"


def _add_user(session, org_id, codes):
    user = User(
        id=uuid7(),
        login_identity=f"p32-{uuid7()}@example.com",
        password_hash=hash_password(PASSWORD),
        display_name="P32 API",
        is_active=True,
    )
    session.add(user)
    session.flush()
    role = Role(
        id=uuid7(),
        org_id=org_id,
        name=_uniq("r-"),
        description="",
        is_system=False,
        is_active=True,
    )
    session.add(role)
    session.flush()
    for permission in PermissionRepository(session).by_codes(frozenset(codes)):
        session.add(RolePermission(id=uuid7(), role_id=role.id, permission_id=permission.id))
    membership = Membership(id=uuid7(), user_id=user.id, org_id=org_id, is_active=True)
    session.add(membership)
    session.flush()
    session.add(Grant(id=uuid7(), org_id=org_id, membership_id=membership.id, role_id=role.id))
    return user


def _seed(db_engine):
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        actor = User(
            id=uuid7(),
            login_identity=f"seed-{uuid7()}@example.com",
            password_hash=hash_password(PASSWORD),
            display_name="Seed",
            is_active=True,
        )
        session.add(actor)
        session.flush()
        org = Organization(id=uuid7(), code=_uniq("P32"), name="P32 Org", status="active")
        other_org = Organization(id=uuid7(), code=_uniq("P33"), name="Other Org", status="active")
        session.add_all([org, other_org])
        session.flush()
        branch = Branch(
            id=uuid7(),
            organization_id=org.id,
            code="B1",
            name="Main Branch",
            status="active",
        )
        other_branch = Branch(
            id=uuid7(),
            organization_id=org.id,
            code="B2",
            name="Second Branch",
            status="active",
        )
        session.add_all([branch, other_branch])
        session.flush()
        supplier = Party(
            id=uuid7(),
            organization_id=org.id,
            party_type="organization",
            display_name="Paddy Supplier A",
            display_name_normalized="paddy supplier a",
            status="active",
            created_by_id=actor.id,
            updated_by_id=actor.id,
        )
        supplier_b = Party(
            id=uuid7(),
            organization_id=org.id,
            party_type="organization",
            display_name="Paddy Supplier B",
            display_name_normalized="paddy supplier b",
            status="active",
            created_by_id=actor.id,
            updated_by_id=actor.id,
        )
        transporter = Party(
            id=uuid7(),
            organization_id=org.id,
            party_type="organization",
            display_name="Haulage Co",
            display_name_normalized="haulage co",
            status="active",
            created_by_id=actor.id,
            updated_by_id=actor.id,
        )
        session.add_all([supplier, supplier_b, transporter])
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
                party_id=supplier_b.id,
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
        maund = UnitOfMeasure(
            id=uuid7(),
            organization_id=org.id,
            code="MAUND",
            name="Maund",
            dimension_code="mass",
            factor_to_canonical=MAUND_FACTOR,
            is_canonical=False,
            is_system_defined=False,
            is_active=True,
            created_by_id=actor.id,
            updated_by_id=actor.id,
        )
        session.add_all([product, kg, maund])
        session.flush()
        station = WeighbridgeStation(
            id=uuid7(),
            organization_id=org.id,
            branch_id=branch.id,
            code="WB-01",
            name="Main Weighbridge",
            is_active=True,
            created_by_id=actor.id,
            updated_by_id=actor.id,
        )
        station_b2 = WeighbridgeStation(
            id=uuid7(),
            organization_id=org.id,
            branch_id=other_branch.id,
            code="WB-02",
            name="Second Branch Weighbridge",
            is_active=True,
            created_by_id=actor.id,
            updated_by_id=actor.id,
        )
        session.add_all([station, station_b2])
        session.flush()
        admin = _add_user(session, org.id, frozenset(c for c, _ in pperms.PERMISSIONS))
        weigher = _add_user(
            session,
            org.id,
            frozenset(
                {
                    pperms.GATE_ENTRIES_READ,
                    pperms.GATE_ENTRIES_REGISTER,
                    pperms.GATE_ENTRIES_DEPART,
                    pperms.WEIGHBRIDGE_STATIONS_READ,
                    pperms.WEIGHBRIDGE_TICKETS_READ,
                    pperms.WEIGHBRIDGE_TICKETS_CREATE,
                    pperms.WEIGHBRIDGE_TICKETS_WEIGH,
                    pperms.WEIGHBRIDGE_TICKETS_REWEIGH,
                    pperms.WEIGHBRIDGE_TICKETS_FINALIZE,
                    pperms.WEIGHBRIDGE_TICKETS_VOID,
                    pperms.OPERATIONS_READ,
                }
            ),
        )
        reader = _add_user(
            session,
            org.id,
            frozenset(
                {
                    pperms.GATE_ENTRIES_READ,
                    pperms.WEIGHBRIDGE_STATIONS_READ,
                    pperms.WEIGHBRIDGE_TICKETS_READ,
                    pperms.OPERATIONS_READ,
                }
            ),
        )
        other_admin = _add_user(session, other_org.id, frozenset(c for c, _ in pperms.PERMISSIONS))
        session.commit()
        return {
            "factory": factory,
            "org_id": org.id,
            "other_org_id": other_org.id,
            "branch_id": branch.id,
            "other_branch_id": other_branch.id,
            "supplier_id": supplier.id,
            "supplier_b_id": supplier_b.id,
            "transporter_id": transporter.id,
            "product_id": product.id,
            "kg_id": kg.id,
            "maund_id": maund.id,
            "station_id": station.id,
            "station_b2_id": station_b2.id,
            "admin": admin.login_identity,
            "admin_id": admin.id,
            "weigher": weigher.login_identity,
            "reader": reader.login_identity,
            "other_admin": other_admin.login_identity,
        }
    finally:
        session.close()


def _client(db_settings: Settings, login: str) -> TestClient:
    client = TestClient(create_app(db_settings))
    client.__enter__()
    response = client.post(
        "/api/v1/auth/login",
        json={"login_identity": login, "password": PASSWORD},
    )
    assert response.status_code == 200, response.text
    client.headers["x-csrf-token"] = response.json()["csrf_token"]
    return client


def _params(seed) -> dict:
    return {"org_id": str(seed["org_id"])}


def _register_gate(client, seed, *, vehicle="LA-1234", supplier_id=None, **overrides) -> UUID:
    payload = {
        "branch_id": str(seed["branch_id"]),
        "vehicle_registration": vehicle,
        "transporter_party_id": str(seed["transporter_id"]),
    }
    if supplier_id is not None:
        payload["supplier_party_id"] = str(supplier_id)
    for key, value in overrides.items():
        payload[key] = str(value) if isinstance(value, UUID) else value
    r = client.post(
        "/api/v1/procurement/gate-entries",
        params=_params(seed),
        json=payload,
        headers={"Idempotency-Key": f"ge-{uuid7()}"},
    )
    assert r.status_code == 201, r.text
    return UUID(r.json()["id"])


def _create_ticket(client, seed, gate_entry_id, station_id=None) -> UUID:
    payload = {"gate_entry_id": str(gate_entry_id)}
    if station_id is not None:
        payload["station_id"] = str(station_id)
    else:
        payload["station_id"] = str(seed["station_id"])
    r = client.post(
        "/api/v1/procurement/tickets",
        params=_params(seed),
        json=payload,
        headers={"Idempotency-Key": f"wt-{uuid7()}"},
    )
    assert r.status_code == 201, r.text
    return UUID(r.json()["id"])


def _record_measurement(
    client, seed, ticket_id, role, weight, unit_id=None, measured_at=None
) -> dict:
    if measured_at is None:
        measured_at = datetime.now(UTC)
    payload = {
        "measurement_role": role,
        "weight_value": str(weight),
        "unit_id": str(unit_id or seed["kg_id"]),
        "measured_at": measured_at.isoformat(),
    }
    r = client.post(
        f"/api/v1/procurement/tickets/{ticket_id}/measurements",
        params=_params(seed),
        json=payload,
        headers={"Idempotency-Key": f"meas-{uuid7()}"},
    )
    assert r.status_code == 201, r.text
    return r.json()


def _finalize(client, seed, ticket_id) -> dict:
    r = client.post(
        f"/api/v1/procurement/tickets/{ticket_id}/finalize",
        params=_params(seed),
        json={},
        headers={"Idempotency-Key": f"fin-{uuid7()}"},
    )
    assert r.status_code == 200, r.text
    return r.json()


def _void(client, seed, ticket_id, reason="No longer required") -> dict:
    r = client.post(
        f"/api/v1/procurement/tickets/{ticket_id}/void",
        params=_params(seed),
        json={"reason": reason},
        headers={"Idempotency-Key": f"void-{uuid7()}"},
    )
    assert r.status_code == 200, r.text
    return r.json()


def _db_ticket(factory, ticket_id):
    session = factory()
    try:
        return session.get(WeighbridgeTicket, ticket_id)
    finally:
        session.close()


def _db_events(factory, ticket_id):
    session = factory()
    try:
        return (
            session.execute(select(WeighmentEvent).where(WeighmentEvent.ticket_id == ticket_id))
            .scalars()
            .all()
        )
    finally:
        session.close()


# --- Scenario A: loaded-first paddy delivery ---


def test_scenario_a_loaded_first_paddy_delivery(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    client = _client(db_settings, seed["weigher"])
    gate_id = _register_gate(client, seed, vehicle="LA-1234", supplier_id=seed["supplier_id"])
    ticket_id = _create_ticket(client, seed, gate_id)
    _record_measurement(client, seed, ticket_id, "loaded", "18000")
    _record_measurement(client, seed, ticket_id, "empty", "8000")
    result = _finalize(client, seed, ticket_id)
    assert result["net_load_weight"] == "10000.000000000000"
    assert result["net_load_unit_code"] == "KG"
    assert result["status"] == "finalized"
    ticket = _db_ticket(seed["factory"], ticket_id)
    assert ticket.net_load_weight == Decimal("10000.000000000000")
    # Physical net load only; no inventory/payable record is asserted here.


# --- Scenario B: empty-first weighing ---


def test_scenario_b_empty_first_weighing(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    client = _client(db_settings, seed["weigher"])
    gate_id = _register_gate(client, seed, vehicle="LB-5555")
    ticket_id = _create_ticket(client, seed, gate_id)
    _record_measurement(client, seed, ticket_id, "empty", "7500")
    _record_measurement(client, seed, ticket_id, "loaded", "17800")
    result = _finalize(client, seed, ticket_id)
    assert result["net_load_weight"] == "10300.000000000000"
    assert result["status"] == "finalized"


# --- Scenario C: incorrect measurement, controlled reweigh ---


def test_scenario_c_incorrect_measurement_reweigh(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    client = _client(db_settings, seed["weigher"])
    gate_id = _register_gate(client, seed, vehicle="LC-9999")
    ticket_id = _create_ticket(client, seed, gate_id)
    _record_measurement(client, seed, ticket_id, "loaded", "18000")  # incorrect
    _record_measurement(client, seed, ticket_id, "empty", "8000")
    events_before = _db_events(seed["factory"], ticket_id)
    loaded_before = next(e for e in events_before if e.measurement_role == "loaded")
    # Supervisor reweighs the loaded side with a reason.
    r = client.post(
        f"/api/v1/procurement/tickets/{ticket_id}/reweigh",
        params=_params(seed),
        json={
            "measurement_role": "loaded",
            "weight_value": "18100",
            "unit_id": str(seed["kg_id"]),
            "measured_at": datetime.now(UTC).isoformat(),
            "reweigh_reason": "First reading was mis-keyed.",
        },
        headers={"Idempotency-Key": f"rw-{uuid7()}"},
    )
    assert r.status_code == 200, r.text
    events_after = _db_events(seed["factory"], ticket_id)
    loaded_after = [e for e in events_after if e.measurement_role == "loaded" and e.is_active]
    assert len(loaded_after) == 1
    assert Decimal(loaded_after[0].canonical_weight) == Decimal("18100.000000000000")
    # Original measurement remains visible but inactive.
    originals = [e for e in events_after if e.id == loaded_before.id]
    assert len(originals) == 1
    assert originals[0].is_active is False
    assert originals[0].supersedes_event_id is None
    assert loaded_after[0].supersedes_event_id == loaded_before.id
    # Finalization uses the replacement reading.
    result = _finalize(client, seed, ticket_id)
    assert result["net_load_weight"] == "10100.000000000000"
    audit_count = (
        select(func.count())
        .select_from(AuditEvent)
        .where(
            AuditEvent.org_id == seed["org_id"],
            AuditEvent.action.in_(
                (
                    "procurement.weighment.reweighed",
                    "procurement.weighment.superseded",
                )
            ),
        )
    )
    session = seed["factory"]()
    try:
        assert session.execute(audit_count).scalar_one() >= 2
    finally:
        session.close()


def test_reweigh_preserves_prior_reweigh_provenance(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    client = _client(db_settings, seed["weigher"])
    gate_id = _register_gate(client, seed, vehicle="LC-PROV")
    ticket_id = _create_ticket(client, seed, gate_id)
    _record_measurement(client, seed, ticket_id, "loaded", "18000")
    original = next(e for e in _db_events(seed["factory"], ticket_id) if e.is_active)

    def reweigh(weight: str, reason: str) -> None:
        response = client.post(
            f"/api/v1/procurement/tickets/{ticket_id}/reweigh",
            params=_params(seed),
            json={
                "measurement_role": "loaded",
                "weight_value": weight,
                "unit_id": str(seed["kg_id"]),
                "measured_at": datetime.now(UTC).isoformat(),
                "reweigh_reason": reason,
            },
            headers={"Idempotency-Key": f"rw-{uuid7()}"},
        )
        assert response.status_code == 200, response.text

    reweigh("18100", "First correction")
    first_reweigh = next(
        e
        for e in _db_events(seed["factory"], ticket_id)
        if e.measurement_role == "loaded" and e.is_active
    )
    reweigh("18200", "Second correction")
    events = _db_events(seed["factory"], ticket_id)
    preserved = next(e for e in events if e.id == first_reweigh.id)
    assert preserved.is_active is False
    assert preserved.supersedes_event_id == original.id
    assert preserved.reweigh_reason == "First correction"
    active = next(e for e in events if e.measurement_role == "loaded" and e.is_active)
    assert active.supersedes_event_id == first_reweigh.id
    assert active.reweigh_reason == "Second correction"


# --- Scenario D: invalid weight pair rejected at finalization ---


def test_scenario_d_invalid_weight_pair(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    client = _client(db_settings, seed["weigher"])
    gate_id = _register_gate(client, seed, vehicle="LD-1111")
    ticket_id = _create_ticket(client, seed, gate_id)
    _record_measurement(client, seed, ticket_id, "loaded", "7000")
    _record_measurement(client, seed, ticket_id, "empty", "8000")
    r = client.post(
        f"/api/v1/procurement/tickets/{ticket_id}/finalize",
        params=_params(seed),
        json={},
        headers={"Idempotency-Key": f"fin-{uuid7()}"},
    )
    assert r.status_code == 422, r.text
    assert "procurement.invalid_measurement_pair" in r.text
    ticket = _db_ticket(seed["factory"], ticket_id)
    assert ticket.status != "finalized"


# --- Scenario E: repeated truck visit creates separate visits and tickets ---


def test_scenario_e_repeated_truck_visit(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    client = _client(db_settings, seed["weigher"])
    gate_morning = _register_gate(client, seed, vehicle="TRUCK-1")
    ticket_morning = _create_ticket(client, seed, gate_morning)
    _record_measurement(client, seed, ticket_morning, "loaded", "18000")
    _record_measurement(client, seed, ticket_morning, "empty", "8000")
    _finalize(client, seed, ticket_morning)
    # Same vehicle returns in the afternoon: a new visit is allowed because the
    # morning visit is departed/cancelled-free and completed. Register a fresh
    # gate entry (the morning one can be departed to free the vehicle).
    client.post(
        f"/api/v1/procurement/gate-entries/{gate_morning}/depart",
        params=_params(seed),
        json={},
        headers={"Idempotency-Key": f"dep-{uuid7()}"},
    )
    gate_afternoon = _register_gate(client, seed, vehicle="TRUCK-1")
    ticket_afternoon = _create_ticket(client, seed, gate_afternoon)
    _record_measurement(client, seed, ticket_afternoon, "loaded", "16000")
    _record_measurement(client, seed, ticket_afternoon, "empty", "7000")
    _finalize(client, seed, ticket_afternoon)
    assert ticket_morning != ticket_afternoon
    assert gate_morning != gate_afternoon


# --- Scenario F: duplicate idempotency key yields a single measurement ---


def test_scenario_f_idempotent_measurement_retry(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    client = _client(db_settings, seed["weigher"])
    gate_id = _register_gate(client, seed, vehicle="LF-2222")
    ticket_id = _create_ticket(client, seed, gate_id)
    key = f"idem-{uuid7()}"
    measured = datetime.now(UTC).isoformat()
    payload = {
        "measurement_role": "loaded",
        "weight_value": "15000",
        "unit_id": str(seed["kg_id"]),
        "measured_at": measured,
    }
    r1 = client.post(
        f"/api/v1/procurement/tickets/{ticket_id}/measurements",
        params=_params(seed),
        json=payload,
        headers={"Idempotency-Key": key},
    )
    assert r1.status_code == 201, r1.text
    # Simulate a client timeout/retry with the same key and identical payload.
    r2 = client.post(
        f"/api/v1/procurement/tickets/{ticket_id}/measurements",
        params=_params(seed),
        json=payload,
        headers={"Idempotency-Key": key},
    )
    assert r2.status_code == 201, r2.text
    assert r1.json()["id"] == r2.json()["id"]
    events = _db_events(seed["factory"], ticket_id)
    loaded = [e for e in events if e.measurement_role == "loaded" and e.is_active]
    assert len(loaded) == 1


# --- Scenario I: supplier mismatch rejected ---


def test_scenario_i_supplier_mismatch(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    client = _client(db_settings, seed["weigher"])
    # Gate entry references supplier A but PO belongs to supplier B.
    _contract_id, po_id, _line_id = _approved_po(seed, supplier_id=seed["supplier_b_id"])
    r = client.post(
        "/api/v1/procurement/gate-entries",
        params=_params(seed),
        json={
            "branch_id": str(seed["branch_id"]),
            "vehicle_registration": "LI-3333",
            "supplier_party_id": str(seed["supplier_id"]),
            "purchase_order_id": str(po_id),
        },
        headers={"Idempotency-Key": f"ge-{uuid7()}"},
    )
    assert r.status_code == 422, r.text
    assert "procurement.reference_invalid" in r.text


def _approved_po(seed, *, supplier_id):
    """Create an approved contract + PO linked to supplier_id via direct commands."""
    from pyrb.modules.iam.domain.authorization import AuthorizationContext
    from pyrb.modules.procurement.application.commands import contracts, purchase_orders

    factory = seed["factory"]
    org_id = seed["org_id"]
    branch_id = seed["branch_id"]
    product_id = seed["product_id"]
    kg_id = seed["kg_id"]
    today = datetime.now(UTC).date()
    context = AuthorizationContext(
        user_id=seed["admin_id"],
        org_id=org_id,
        permissions=frozenset(c for c, _ in pperms.PERMISSIONS),
    )
    session = factory()
    try:
        contract = contracts.handle_create_contract(
            session,
            context,
            branch_id=branch_id,
            supplier_party_id=supplier_id,
            contract_date=today,
            effective_date=today - timedelta(days=30),
            expiry_date=today + timedelta(days=365),
            currency="PKR",
        )
        line = contracts.handle_add_contract_line(
            session,
            context,
            contract_id=contract.id,
            product_id=product_id,
            contracted_quantity="10000",
            unit_id=kg_id,
            price_basis_quantity="1",
            price_basis_unit_id=kg_id,
            unit_price="100",
        )
        contracts.handle_submit_contract(session, context, contract_id=contract.id)
        contracts.handle_approve_contract(session, context, contract_id=contract.id)
        po = purchase_orders.handle_create_purchase_order(
            session,
            context,
            branch_id=branch_id,
            supplier_party_id=supplier_id,
            contract_id=contract.id,
            order_date=today,
            currency="PKR",
        )
        po_line = purchase_orders.handle_add_purchase_order_line(
            session,
            context,
            po_id=po.id,
            product_id=product_id,
            contract_line_id=line.id,
            ordered_quantity="8000",
            unit_id=kg_id,
            price_basis_quantity="1",
            price_basis_unit_id=kg_id,
            unit_price="100",
        )
        purchase_orders.handle_submit_purchase_order(session, context, po_id=po.id)
        purchase_orders.handle_approve_purchase_order(session, context, po_id=po.id)
        purchase_orders.handle_issue_purchase_order(session, context, po_id=po.id)
        session.commit()
        return contract.id, po.id, po_line.id
    finally:
        session.close()


# --- Scenario L: physical net load only (no quality deductions) ---


def test_scenario_l_no_quality_deduction_or_modification(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    client = _client(db_settings, seed["weigher"])
    gate_id = _register_gate(client, seed, vehicle="LL-1234")
    ticket_id = _create_ticket(client, seed, gate_id)
    _record_measurement(client, seed, ticket_id, "loaded", "18000")
    _record_measurement(client, seed, ticket_id, "empty", "8000")
    result = _finalize(client, seed, ticket_id)
    # Physical net load is recorded unchanged; P3.2 exposes no deduction or
    # payable-quantity fields and never modifies the original measurements.
    assert result["net_load_weight"] == "10000.000000000000"
    assert result["loaded_weight_canonical"] == "18000.000000000000"
    assert result["empty_weight_canonical"] == "8000.000000000000"
    assert "payable" not in result
    assert "deduction" not in result
    events = _db_events(seed["factory"], ticket_id)
    assert sorted(Decimal(e.canonical_weight) for e in events) == [
        Decimal("8000.000000000000"),
        Decimal("18000.000000000000"),
    ]


# --- Decimal persistence with configured unit conversion ---


def test_decimal_persistence_with_configured_unit(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    client = _client(db_settings, seed["weigher"])
    gate_id = _register_gate(client, seed, vehicle="LMAUND-1")
    ticket_id = _create_ticket(client, seed, gate_id)
    _record_measurement(client, seed, ticket_id, "loaded", "100", unit_id=seed["maund_id"])
    _record_measurement(client, seed, ticket_id, "empty", "10", unit_id=seed["maund_id"])
    result = _finalize(client, seed, ticket_id)
    assert result["loaded_weight_canonical"] == "3732.417216000000"
    assert result["empty_weight_canonical"] == "373.241721600000"
    assert result["net_load_weight"] == "3359.175494400000"
    assert result["net_load_unit_code"] == "KG"
    ticket = _db_ticket(seed["factory"], ticket_id)
    assert ticket.net_load_weight == Decimal("3359.175494400000")
    events = _db_events(seed["factory"], ticket_id)
    assert all(e.unit_code_snapshot == "MAUND" for e in events)
    assert all(Decimal(e.unit_factor_snapshot) == MAUND_FACTOR for e in events)


# --- Failed finalization rolls back cleanly ---


def test_failed_finalization_rolls_back_and_can_be_corrected(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    client = _client(db_settings, seed["weigher"])
    gate_id = _register_gate(client, seed, vehicle="LROLL-1")
    ticket_id = _create_ticket(client, seed, gate_id)
    _record_measurement(client, seed, ticket_id, "loaded", "7000")
    _record_measurement(client, seed, ticket_id, "empty", "8000")
    r = client.post(
        f"/api/v1/procurement/tickets/{ticket_id}/finalize",
        params=_params(seed),
        json={},
        headers={"Idempotency-Key": f"fin-{uuid7()}"},
    )
    assert r.status_code == 422, r.text
    session = seed["factory"]()
    try:
        ticket = session.get(WeighbridgeTicket, ticket_id)
        assert ticket.status == "ready_for_finalization"
        assert ticket.finalized_at is None
        assert ticket.finalized_by_id is None
        assert ticket.net_load_weight is None
        finalized_audits = session.execute(
            select(func.count())
            .select_from(AuditEvent)
            .where(
                AuditEvent.org_id == seed["org_id"],
                AuditEvent.action == "procurement.weighbridge_ticket.finalized",
            )
        ).scalar_one()
        assert finalized_audits == 0
    finally:
        session.close()
    # Controlled reweigh corrects the loaded reading, then finalization succeeds.
    r2 = client.post(
        f"/api/v1/procurement/tickets/{ticket_id}/reweigh",
        params=_params(seed),
        json={
            "measurement_role": "loaded",
            "weight_value": "9000",
            "unit_id": str(seed["kg_id"]),
            "measured_at": datetime.now(UTC).isoformat(),
            "reweigh_reason": "Corrected after failed finalization.",
        },
        headers={"Idempotency-Key": f"rw-{uuid7()}"},
    )
    assert r2.status_code == 200, r2.text
    result = _finalize(client, seed, ticket_id)
    assert result["net_load_weight"] == "1000.000000000000"


# --- Scenario J: cross-branch station rejected ---


def test_scenario_j_cross_branch_station(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    client = _client(db_settings, seed["weigher"])
    gate_id = _register_gate(client, seed, vehicle="LJ-4444")
    # Ticket created at the branch-B station while the gate entry is branch A.
    r = client.post(
        "/api/v1/procurement/tickets",
        params=_params(seed),
        json={
            "gate_entry_id": str(gate_id),
            "station_id": str(seed["station_b2_id"]),
        },
        headers={"Idempotency-Key": f"wt-{uuid7()}"},
    )
    assert r.status_code == 422, r.text
    assert "procurement.station_branch_mismatch" in r.text


# --- Scenario K: historical conversion stability ---


def test_scenario_k_historical_conversion_stability(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    client = _client(db_settings, seed["weigher"])
    gate_id = _register_gate(client, seed, vehicle="LK-5555")
    ticket_id = _create_ticket(client, seed, gate_id)
    # Finalize using the configured MAUND conversion.
    _record_measurement(client, seed, ticket_id, "loaded", "100", unit_id=seed["maund_id"])
    _record_measurement(client, seed, ticket_id, "empty", "10", unit_id=seed["maund_id"])
    result = _finalize(client, seed, ticket_id)
    assert result["loaded_weight_canonical"] == "3732.417216000000"
    assert result["empty_weight_canonical"] == "373.241721600000"
    assert result["net_load_weight"] == "3359.175494400000"

    session = seed["factory"]()
    try:
        ticket = session.get(WeighbridgeTicket, ticket_id)
        events = (
            session.execute(select(WeighmentEvent).where(WeighmentEvent.ticket_id == ticket_id))
            .scalars()
            .all()
        )
        net_before = ticket.net_load_weight
        event_snapshots = {
            (event.unit_code_snapshot, event.unit_factor_snapshot) for event in events
        }
        assert event_snapshots == {("MAUND", MAUND_FACTOR)}
    finally:
        session.close()

    # Change the configured conversion after finalization. P2.3 unit definitions
    # are immutable (factor updates are rejected by trigger), so a configuration
    # change is deactivating the old unit and introducing a new one with a
    # different factor.
    session = seed["factory"]()
    try:
        maund = session.get(UnitOfMeasure, seed["maund_id"])
        maund.is_active = False
        session.add(maund)
        session.flush()
        new_maund = UnitOfMeasure(
            id=uuid7(),
            organization_id=seed["org_id"],
            code="MAUND2",
            name="Maund 2",
            dimension_code="mass",
            factor_to_canonical=Decimal("99.999999"),
            is_canonical=False,
            is_system_defined=False,
            is_active=True,
            created_by_id=seed["admin_id"],
            updated_by_id=seed["admin_id"],
        )
        session.add(new_maund)
        session.commit()
        assert new_maund.factor_to_canonical == Decimal("99.999999")
    finally:
        session.close()

    # Historical ticket and measurement snapshots must remain unchanged.
    session = seed["factory"]()
    try:
        ticket = session.get(WeighbridgeTicket, ticket_id)
        events = (
            session.execute(select(WeighmentEvent).where(WeighmentEvent.ticket_id == ticket_id))
            .scalars()
            .all()
        )
        assert ticket.net_load_weight == net_before == Decimal("3359.175494400000")
        assert ticket.loaded_weight_canonical == Decimal("3732.417216000000")
        assert ticket.empty_weight_canonical == Decimal("373.241721600000")
        assert all(e.unit_code_snapshot == "MAUND" for e in events)
        assert all(e.unit_factor_snapshot == MAUND_FACTOR for e in events)
    finally:
        session.close()


# --- Scenario M: cancelled commitment after gate entry ---


def test_scenario_m_cancelled_commitment_preserves_gate_entry(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    client = _client(db_settings, seed["weigher"])
    contract_id, po_id, line_id = _approved_po(seed, supplier_id=seed["supplier_id"])
    gate_id = _register_gate(
        client,
        seed,
        vehicle="LM-6666",
        supplier_id=seed["supplier_id"],
        contract_id=contract_id,
        purchase_order_id=po_id,
        purchase_order_line_id=line_id,
    )
    session = seed["factory"]()
    try:
        ge = session.get(GateEntry, gate_id)
        assert ge.supplier_party_id == seed["supplier_id"]
        assert ge.purchase_order_id == po_id
    finally:
        session.close()
    # Cancel the PO directly (business operation out of P3.2 scope, simulated).
    session = seed["factory"]()
    try:
        po = session.get(PurchaseOrder, po_id)
        po.status = "cancelled"
        session.add(po)
        session.commit()
    finally:
        session.close()
    # Historical association preserved; the existing visit may continue weighing.
    ticket_id = _create_ticket(client, seed, gate_id)
    _record_measurement(client, seed, ticket_id, "loaded", "12000")
    _record_measurement(client, seed, ticket_id, "empty", "6000")
    _finalize(client, seed, ticket_id)
    session = seed["factory"]()
    try:
        ge = session.get(GateEntry, gate_id)
        assert ge.purchase_order_id == po_id
    finally:
        session.close()


# --- Scenario N: vehicle leaves without completing weighing ---


def test_scenario_n_vehicle_leaves_without_weighing(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    client = _client(db_settings, seed["weigher"])
    gate_id = _register_gate(client, seed, vehicle="LN-7777")
    # Vehicle departs before any ticket/measurement; no zero-weight ticket.
    r = client.post(
        f"/api/v1/procurement/gate-entries/{gate_id}/depart",
        params=_params(seed),
        json={},
        headers={"Idempotency-Key": f"dep-{uuid7()}"},
    )
    assert r.status_code == 200, r.text
    session = seed["factory"]()
    try:
        ge = session.get(GateEntry, gate_id)
        assert ge.status == "departed"
        assert ge.departure_at is not None
        tickets = (
            session.execute(
                select(WeighbridgeTicket).where(WeighbridgeTicket.gate_entry_id == gate_id)
            )
            .scalars()
            .all()
        )
        assert tickets == []
    finally:
        session.close()


# --- Operational queries, detail, pagination, replacement ---


def test_incomplete_gate_entries_endpoint(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    client = _client(db_settings, seed["weigher"])
    gate_id = _register_gate(client, seed, vehicle="LINC-1")
    r = client.get("/api/v1/procurement/gate-entries/incomplete", params=_params(seed))
    assert r.status_code == 200, r.text
    assert str(gate_id) not in {item["id"] for item in r.json()}
    depart = client.post(
        f"/api/v1/procurement/gate-entries/{gate_id}/depart",
        params=_params(seed),
        json={},
        headers={"Idempotency-Key": f"dep-{uuid7()}"},
    )
    assert depart.status_code == 200, depart.text
    r2 = client.get("/api/v1/procurement/gate-entries/incomplete", params=_params(seed))
    assert r2.status_code == 200, r2.text
    assert str(gate_id) in {item["id"] for item in r2.json()}


def test_operational_multi_status_filters(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    client = _client(db_settings, seed["weigher"])
    gate_id = _register_gate(client, seed, vehicle="LSTAT-1")
    r = client.get(
        "/api/v1/procurement/gate-entries",
        params={**_params(seed), "statuses": ["registered", "weighing"]},
    )
    assert r.status_code == 200, r.text
    assert str(gate_id) in {item["id"] for item in r.json()}
    ticket_id = _create_ticket(client, seed, gate_id)
    r2 = client.get(
        "/api/v1/procurement/tickets",
        params={**_params(seed), "statuses": ["open"]},
    )
    assert r2.status_code == 200, r2.text
    assert str(ticket_id) in {item["id"] for item in r2.json()}
    _record_measurement(client, seed, ticket_id, "loaded", "10000")
    r3 = client.get(
        "/api/v1/procurement/tickets",
        params={**_params(seed), "statuses": ["first_weighment_recorded"]},
    )
    assert r3.status_code == 200, r3.text
    assert str(ticket_id) in {item["id"] for item in r3.json()}
    bad = client.get(
        "/api/v1/procurement/tickets",
        params={**_params(seed), "statuses": ["bogus"]},
    )
    assert bad.status_code == 422, bad.text


def test_measurement_history_and_detail_are_bounded(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    client = _client(db_settings, seed["weigher"])
    gate_id = _register_gate(client, seed, vehicle="LPAGE-1")
    ticket_id = _create_ticket(client, seed, gate_id)
    _record_measurement(client, seed, ticket_id, "loaded", "18000")
    _record_measurement(client, seed, ticket_id, "empty", "8000")
    for weight in ("18100", "18200"):
        r = client.post(
            f"/api/v1/procurement/tickets/{ticket_id}/reweigh",
            params=_params(seed),
            json={
                "measurement_role": "loaded",
                "weight_value": weight,
                "unit_id": str(seed["kg_id"]),
                "measured_at": datetime.now(UTC).isoformat(),
                "reweigh_reason": "Pagination test.",
            },
            headers={"Idempotency-Key": f"rw-{uuid7()}"},
        )
        assert r.status_code == 200, r.text
    one = client.get(
        f"/api/v1/procurement/tickets/{ticket_id}/measurements",
        params={**_params(seed), "limit": 1, "offset": 0},
    )
    assert one.status_code == 200, one.text
    assert len(one.json()) == 1
    two = client.get(
        f"/api/v1/procurement/tickets/{ticket_id}/measurements",
        params={**_params(seed), "limit": 2, "offset": 1},
    )
    assert two.status_code == 200, two.text
    assert len(two.json()) == 2
    detail = client.get(
        f"/api/v1/procurement/tickets/{ticket_id}/detail",
        params={**_params(seed), "limit": 1},
    )
    assert detail.status_code == 200, detail.text
    assert len(detail.json()["measurements"]) == 1


def test_gate_detail_and_replacement_endpoints(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    client = _client(db_settings, seed["weigher"])
    gate_id = _register_gate(client, seed, vehicle="LDETAIL-1")
    ticket_id = _create_ticket(client, seed, gate_id)
    _record_measurement(client, seed, ticket_id, "loaded", "18000")
    _record_measurement(client, seed, ticket_id, "empty", "8000")
    _finalize(client, seed, ticket_id)
    detail = client.get(f"/api/v1/procurement/gate-entries/{gate_id}/detail", params=_params(seed))
    assert detail.status_code == 200, detail.text
    body = detail.json()
    assert body["ticket"]["id"] == str(ticket_id)
    assert len(body["measurements"]) == 2
    _void(client, seed, ticket_id, reason="Replacement test")
    replacement = client.post(
        "/api/v1/procurement/tickets",
        params=_params(seed),
        json={
            "gate_entry_id": str(gate_id),
            "station_id": str(seed["station_id"]),
            "replaces_ticket_id": str(ticket_id),
        },
        headers={"Idempotency-Key": f"wt-{uuid7()}"},
    )
    assert replacement.status_code == 201, replacement.text
    replacement_id = replacement.json()["id"]
    got = client.get(f"/api/v1/procurement/tickets/{ticket_id}/replacement", params=_params(seed))
    assert got.status_code == 200, got.text
    assert got.json()["id"] == replacement_id
    missing = client.get(
        f"/api/v1/procurement/tickets/{replacement_id}/replacement",
        params=_params(seed),
    )
    assert missing.status_code == 404, missing.text


# --- Authorization and isolation ---


def test_unauthenticated_requests_rejected(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    with TestClient(create_app(db_settings)) as anon:
        r = anon.get("/api/v1/procurement/gate-entries", params=_params(seed))
    assert r.status_code == 401, r.text


def test_write_permissions_enforced_for_ticket_operations(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    gate_id = _register_gate(admin, seed, vehicle="LPERM-1")
    ticket_id = _create_ticket(admin, seed, gate_id)
    reader = _client(db_settings, seed["reader"])
    now = datetime.now(UTC).isoformat()
    measurement = reader.post(
        f"/api/v1/procurement/tickets/{ticket_id}/measurements",
        params=_params(seed),
        json={
            "measurement_role": "loaded",
            "weight_value": "18000",
            "unit_id": str(seed["kg_id"]),
            "measured_at": now,
        },
        headers={"Idempotency-Key": f"meas-{uuid7()}"},
    )
    assert measurement.status_code == 403, measurement.text
    reweigh = reader.post(
        f"/api/v1/procurement/tickets/{ticket_id}/reweigh",
        params=_params(seed),
        json={
            "measurement_role": "loaded",
            "weight_value": "18000",
            "unit_id": str(seed["kg_id"]),
            "measured_at": now,
            "reweigh_reason": "Attempt",
        },
        headers={"Idempotency-Key": f"rw-{uuid7()}"},
    )
    assert reweigh.status_code == 403, reweigh.text
    finalize = reader.post(
        f"/api/v1/procurement/tickets/{ticket_id}/finalize",
        params=_params(seed),
        json={},
        headers={"Idempotency-Key": f"fin-{uuid7()}"},
    )
    assert finalize.status_code == 403, finalize.text
    void = reader.post(
        f"/api/v1/procurement/tickets/{ticket_id}/void",
        params=_params(seed),
        json={"reason": "Attempt"},
        headers={"Idempotency-Key": f"void-{uuid7()}"},
    )
    assert void.status_code == 403, void.text
    station = reader.post(
        "/api/v1/procurement/weighbridge-stations",
        params=_params(seed),
        json={"branch_id": str(seed["branch_id"]), "code": "WB-99", "name": "Denied"},
        headers={"Idempotency-Key": f"st-{uuid7()}"},
    )
    assert station.status_code == 403, station.text


def test_cross_organization_ticket_and_measurement_isolation(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    gate_id = _register_gate(admin, seed, vehicle="LXORG-1")
    ticket_id = _create_ticket(admin, seed, gate_id)
    _record_measurement(admin, seed, ticket_id, "loaded", "9000")
    other = _client(db_settings, seed["other_admin"])
    params = {"org_id": str(seed["other_org_id"])}
    ticket = other.get(f"/api/v1/procurement/tickets/{ticket_id}", params=params)
    assert ticket.status_code == 404, ticket.text
    measurements = other.get(
        f"/api/v1/procurement/tickets/{ticket_id}/measurements",
        params=params,
    )
    assert measurements.status_code == 404, measurements.text
    detail = other.get(f"/api/v1/procurement/tickets/{ticket_id}/detail", params=params)
    assert detail.status_code == 404, detail.text


def test_untrusted_procurement_references_rejected(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    client = _client(db_settings, seed["weigher"])
    session = seed["factory"]()
    try:
        supplier = session.get(Party, seed["supplier_id"])
        supplier.status = "inactive"
        session.add(supplier)
        session.commit()
    finally:
        session.close()
    inactive = client.post(
        "/api/v1/procurement/gate-entries",
        params=_params(seed),
        json={
            "branch_id": str(seed["branch_id"]),
            "vehicle_registration": "LREF-1",
            "supplier_party_id": str(seed["supplier_id"]),
        },
        headers={"Idempotency-Key": f"ge-{uuid7()}"},
    )
    assert inactive.status_code == 422, inactive.text
    assert "procurement.supplier_not_eligible" in inactive.text

    _contract_id, po_id, _line_id = _approved_po(seed, supplier_id=seed["supplier_b_id"])
    session = seed["factory"]()
    try:
        po = session.get(PurchaseOrder, po_id)
        po.status = "draft"
        session.add(po)
        session.commit()
    finally:
        session.close()
    ineligible = client.post(
        "/api/v1/procurement/gate-entries",
        params=_params(seed),
        json={
            "branch_id": str(seed["branch_id"]),
            "vehicle_registration": "LREF-2",
            "purchase_order_id": str(po_id),
        },
        headers={"Idempotency-Key": f"ge-{uuid7()}"},
    )
    assert ineligible.status_code == 409, ineligible.text
    assert "procurement.commitment_not_eligible" in ineligible.text


def test_protected_and_calculated_fields_rejected(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    client = _client(db_settings, seed["weigher"])
    gate = client.post(
        "/api/v1/procurement/gate-entries",
        params=_params(seed),
        json={
            "branch_id": str(seed["branch_id"]),
            "vehicle_registration": "LPROT-1",
            "status": "departed",
            "gate_entry_number": "HACK",
        },
        headers={"Idempotency-Key": f"ge-{uuid7()}"},
    )
    assert gate.status_code == 422, gate.text
    gate_id = _register_gate(client, seed, vehicle="LPROT-2")
    ticket_id = _create_ticket(client, seed, gate_id)
    measurement = client.post(
        f"/api/v1/procurement/tickets/{ticket_id}/measurements",
        params=_params(seed),
        json={
            "measurement_role": "loaded",
            "weight_value": "18000",
            "unit_id": str(seed["kg_id"]),
            "measured_at": datetime.now(UTC).isoformat(),
            "canonical_weight": "1",
            "is_active": False,
        },
        headers={"Idempotency-Key": f"meas-{uuid7()}"},
    )
    assert measurement.status_code == 422, measurement.text


def test_lifecycle_bypass_rejected(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    client = _client(db_settings, seed["weigher"])
    gate_id = _register_gate(client, seed, vehicle="LLIFE-1")
    ticket_id = _create_ticket(client, seed, gate_id)
    _record_measurement(client, seed, ticket_id, "loaded", "18000")
    _record_measurement(client, seed, ticket_id, "empty", "8000")
    _finalize(client, seed, ticket_id)
    again = client.post(
        f"/api/v1/procurement/tickets/{ticket_id}/finalize",
        params=_params(seed),
        json={},
        headers={"Idempotency-Key": f"fin-{uuid7()}"},
    )
    assert again.status_code == 409, again.text
    assert "procurement.ticket_already_finalized" in again.text
    mutate = client.post(
        f"/api/v1/procurement/tickets/{ticket_id}/measurements",
        params=_params(seed),
        json={
            "measurement_role": "loaded",
            "weight_value": "19000",
            "unit_id": str(seed["kg_id"]),
            "measured_at": datetime.now(UTC).isoformat(),
        },
        headers={"Idempotency-Key": f"meas-{uuid7()}"},
    )
    assert mutate.status_code == 409, mutate.text
    edit = client.patch(
        f"/api/v1/procurement/gate-entries/{gate_id}",
        params=_params(seed),
        json={"vehicle_registration": "LLIFE-9"},
    )
    assert edit.status_code == 409, edit.text

    gate2 = _register_gate(client, seed, vehicle="LLIFE-2")
    ticket2 = _create_ticket(client, seed, gate2)
    _record_measurement(client, seed, ticket2, "loaded", "18000")
    depart = client.post(
        f"/api/v1/procurement/gate-entries/{gate2}/depart",
        params=_params(seed),
        json={},
        headers={"Idempotency-Key": f"dep-{uuid7()}"},
    )
    assert depart.status_code == 200, depart.text
    after_departure = client.post(
        f"/api/v1/procurement/tickets/{ticket2}/measurements",
        params=_params(seed),
        json={
            "measurement_role": "empty",
            "weight_value": "8000",
            "unit_id": str(seed["kg_id"]),
            "measured_at": datetime.now(UTC).isoformat(),
        },
        headers={"Idempotency-Key": f"meas-{uuid7()}"},
    )
    assert after_departure.status_code == 409, after_departure.text


def test_gate_entry_is_locked_once_ticket_exists(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    client = _client(db_settings, seed["weigher"])
    gate_id = _register_gate(client, seed, vehicle="LLOCK-1")
    _create_ticket(client, seed, gate_id)
    identity = client.patch(
        f"/api/v1/procurement/gate-entries/{gate_id}",
        params=_params(seed),
        json={"vehicle_registration": "LLOCK-2"},
    )
    assert identity.status_code == 409, identity.text
    metadata = client.patch(
        f"/api/v1/procurement/gate-entries/{gate_id}",
        params=_params(seed),
        json={"remarks": "changed after ticket"},
    )
    assert metadata.status_code == 409, metadata.text


def test_measurement_timestamp_policy(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    client = _client(db_settings, seed["weigher"])
    gate_id = _register_gate(client, seed, vehicle="LTIME-1")
    ticket_id = _create_ticket(client, seed, gate_id)
    future = client.post(
        f"/api/v1/procurement/tickets/{ticket_id}/measurements",
        params=_params(seed),
        json={
            "measurement_role": "loaded",
            "weight_value": "18000",
            "unit_id": str(seed["kg_id"]),
            "measured_at": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
        },
        headers={"Idempotency-Key": f"meas-{uuid7()}"},
    )
    assert future.status_code == 422, future.text
    assert "procurement.measurement_sequence_invalid" in future.text

    gate = client.get(f"/api/v1/procurement/gate-entries/{gate_id}", params=_params(seed))
    arrival = datetime.fromisoformat(gate.json()["arrival_at"])
    before_arrival = client.post(
        f"/api/v1/procurement/tickets/{ticket_id}/measurements",
        params=_params(seed),
        json={
            "measurement_role": "loaded",
            "weight_value": "18000",
            "unit_id": str(seed["kg_id"]),
            "measured_at": (arrival - timedelta(days=1)).isoformat(),
        },
        headers={"Idempotency-Key": f"meas-{uuid7()}"},
    )
    assert before_arrival.status_code == 422, before_arrival.text

    # Move arrival into the past so a legal measurement can be recorded, then
    # submit a reweigh timestamp that precedes the superseded measurement.
    now = datetime.now(UTC)
    session = seed["factory"]()
    try:
        row = session.get(GateEntry, gate_id)
        row.arrival_at = now - timedelta(hours=2)
        session.add(row)
        session.commit()
    finally:
        session.close()
    original_at = now - timedelta(hours=1)
    created = client.post(
        f"/api/v1/procurement/tickets/{ticket_id}/measurements",
        params=_params(seed),
        json={
            "measurement_role": "loaded",
            "weight_value": "18000",
            "unit_id": str(seed["kg_id"]),
            "measured_at": original_at.isoformat(),
        },
        headers={"Idempotency-Key": f"meas-{uuid7()}"},
    )
    assert created.status_code == 201, created.text
    earlier_reweigh = client.post(
        f"/api/v1/procurement/tickets/{ticket_id}/reweigh",
        params=_params(seed),
        json={
            "measurement_role": "loaded",
            "weight_value": "18100",
            "unit_id": str(seed["kg_id"]),
            "measured_at": (original_at - timedelta(minutes=5)).isoformat(),
            "reweigh_reason": "Earlier timestamp",
        },
        headers={"Idempotency-Key": f"rw-{uuid7()}"},
    )
    assert earlier_reweigh.status_code == 422, earlier_reweigh.text
    assert "procurement.measurement_sequence_invalid" in earlier_reweigh.text


def test_version_counters_track_all_ticket_state_changes(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    client = _client(db_settings, seed["weigher"])
    gate_id = _register_gate(client, seed, vehicle="LVER-1")
    ticket_id = _create_ticket(client, seed, gate_id)
    t0 = client.get(f"/api/v1/procurement/tickets/{ticket_id}", params=_params(seed))
    g0 = client.get(f"/api/v1/procurement/gate-entries/{gate_id}", params=_params(seed))
    assert t0.json()["version"] == 0
    _record_measurement(client, seed, ticket_id, "loaded", "18000")
    t1 = client.get(f"/api/v1/procurement/tickets/{ticket_id}", params=_params(seed))
    g1 = client.get(f"/api/v1/procurement/gate-entries/{gate_id}", params=_params(seed))
    assert t1.json()["version"] == 1
    assert g1.json()["version"] == g0.json()["version"] + 1
    _record_measurement(client, seed, ticket_id, "empty", "8000")
    t2 = client.get(f"/api/v1/procurement/tickets/{ticket_id}", params=_params(seed))
    assert t2.json()["version"] == 2
    _finalize(client, seed, ticket_id)
    t3 = client.get(f"/api/v1/procurement/tickets/{ticket_id}", params=_params(seed))
    g3 = client.get(f"/api/v1/procurement/gate-entries/{gate_id}", params=_params(seed))
    assert t3.json()["version"] == 3
    assert g3.json()["version"] == g1.json()["version"] + 1


def test_station_create_update_activate_deactivate(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    client = _client(db_settings, seed["weigher"])
    r = admin.post(
        "/api/v1/procurement/weighbridge-stations",
        params=_params(seed),
        json={"branch_id": str(seed["branch_id"]), "code": "WB-03", "name": "Scale 3"},
        headers={"Idempotency-Key": f"st-{uuid7()}"},
    )
    assert r.status_code == 201, r.text
    station_id = UUID(r.json()["id"])
    assert r.json()["is_active"] is True
    # Duplicate code rejected.
    r2 = admin.post(
        "/api/v1/procurement/weighbridge-stations",
        params=_params(seed),
        json={"branch_id": str(seed["branch_id"]), "code": "WB-03", "name": "Dup"},
        headers={"Idempotency-Key": f"st-{uuid7()}"},
    )
    assert r2.status_code == 409, r2.text
    # Deactivate.
    r3 = admin.post(
        f"/api/v1/procurement/weighbridge-stations/{station_id}/deactivate",
        params=_params(seed),
        json={},
        headers={"Idempotency-Key": f"st-{uuid7()}"},
    )
    assert r3.status_code == 200, r3.text
    assert r3.json()["is_active"] is False
    # Using an inactive station for a ticket is rejected.
    gate_id = _register_gate(client, seed, vehicle="LS-8888")
    r4 = client.post(
        "/api/v1/procurement/tickets",
        params=_params(seed),
        json={"gate_entry_id": str(gate_id), "station_id": str(station_id)},
        headers={"Idempotency-Key": f"wt-{uuid7()}"},
    )
    assert r4.status_code == 422, r4.text
    assert "procurement.station_unavailable" in r4.text


# --- Voiding and replacement ticket ---


def test_void_and_replacement_ticket(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    client = _client(db_settings, seed["weigher"])
    gate_id = _register_gate(client, seed, vehicle="LT-9999")
    ticket_id = _create_ticket(client, seed, gate_id)
    _record_measurement(client, seed, ticket_id, "loaded", "10000")
    _record_measurement(client, seed, ticket_id, "empty", "4000")
    _finalize(client, seed, ticket_id)
    _void(client, seed, ticket_id, reason="Wrong vehicle")
    session = seed["factory"]()
    try:
        ticket = session.get(WeighbridgeTicket, ticket_id)
        assert ticket.status == "voided"
        assert ticket.void_reason == "Wrong vehicle"
        # Measurements preserved.
        events = (
            session.execute(select(WeighmentEvent).where(WeighmentEvent.ticket_id == ticket_id))
            .scalars()
            .all()
        )
        assert len(events) == 2
        # Voiding preserves history but clears the active flag so voided
        # readings can never be consumed as active evidence.
        assert all(event.is_active is False for event in events)
    finally:
        session.close()
    # Replacement requires a voided source, no existing replacement, active visit.
    r = client.post(
        "/api/v1/procurement/tickets",
        params=_params(seed),
        json={
            "gate_entry_id": str(gate_id),
            "station_id": str(seed["station_id"]),
            "replaces_ticket_id": str(ticket_id),
        },
        headers={"Idempotency-Key": f"wt-{uuid7()}"},
    )
    assert r.status_code == 201, r.text
    assert r.json()["replaces_ticket_id"] == str(ticket_id)
    # Second replacement for same source rejected.
    r2 = client.post(
        "/api/v1/procurement/tickets",
        params=_params(seed),
        json={
            "gate_entry_id": str(gate_id),
            "station_id": str(seed["station_id"]),
            "replaces_ticket_id": str(ticket_id),
        },
        headers={"Idempotency-Key": f"wt-{uuid7()}"},
    )
    assert r2.status_code == 409, r2.text


# --- Permission enforcement ---


def test_missing_permission_rejected(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    reader = _client(db_settings, seed["reader"])
    # Reader cannot register a gate entry.
    r = reader.post(
        "/api/v1/procurement/gate-entries",
        params=_params(seed),
        json={"branch_id": str(seed["branch_id"]), "vehicle_registration": "LX-1111"},
        headers={"Idempotency-Key": f"ge-{uuid7()}"},
    )
    assert r.status_code == 403, r.text


def test_cross_organization_isolation(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    gate_id = _register_gate(admin, seed, vehicle="LZ-2222")
    other_admin = _client(db_settings, seed["other_admin"])
    # Other org cannot see the gate entry.
    r = other_admin.get(
        f"/api/v1/procurement/gate-entries/{gate_id}",
        params={"org_id": str(seed["other_org_id"])},
    )
    assert r.status_code == 404, r.text
    # Other org cannot create a ticket for it.
    r2 = other_admin.post(
        "/api/v1/procurement/tickets",
        params={"org_id": str(seed["other_org_id"])},
        json={"gate_entry_id": str(gate_id), "station_id": str(seed["station_id"])},
        headers={"Idempotency-Key": f"wt-{uuid7()}"},
    )
    assert r2.status_code == 404, r2.text


def test_api_filtering_and_pagination(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    client = _client(db_settings, seed["weigher"])
    _register_gate(client, seed, vehicle="PAG-001")
    _register_gate(client, seed, vehicle="PAG-002")
    r = client.get(
        "/api/v1/procurement/gate-entries",
        params={**_params(seed), "limit": 1, "offset": 0},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert len(body) == 1
    # List with a status filter.
    r2 = client.get(
        "/api/v1/procurement/gate-entries",
        params={**_params(seed), "status": "registered"},
    )
    assert r2.status_code == 200, r2.text
    assert len(r2.json()) >= 2


def test_audit_events_persisted(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    client = _client(db_settings, seed["weigher"])
    gate_id = _register_gate(client, seed, vehicle="LAUD-1")
    ticket_id = _create_ticket(client, seed, gate_id)
    _record_measurement(client, seed, ticket_id, "loaded", "9000")
    _record_measurement(client, seed, ticket_id, "empty", "3000")
    _finalize(client, seed, ticket_id)
    session = seed["factory"]()
    try:
        rows = session.execute(
            select(AuditEvent.action, AuditEvent.branch_id).where(
                AuditEvent.org_id == seed["org_id"],
                AuditEvent.category == "business",
            )
        ).all()
        actions = {row[0] for row in rows}
        branch_ids = {row[1] for row in rows}
    finally:
        session.close()
    for expected in (
        "procurement.gate_entry.registered",
        "procurement.gate_entry.arrived",
        "procurement.weighbridge_ticket.created",
        "procurement.weighment.recorded",
        "procurement.weighbridge_ticket.finalized",
    ):
        assert expected in actions, expected
    assert branch_ids == {seed["branch_id"]}


def test_gate_register_idempotency_survives_transporter_deactivation(
    db_settings, db_engine
) -> None:
    seed = _seed(db_engine)
    client = _client(db_settings, seed["weigher"])
    key = f"gate-deact-{uuid7()}"
    payload = {
        "branch_id": str(seed["branch_id"]),
        "vehicle_registration": "LD-IDEM-1",
        "transporter_party_id": str(seed["transporter_id"]),
    }
    first = client.post(
        "/api/v1/procurement/gate-entries",
        params=_params(seed),
        json=payload,
        headers={"Idempotency-Key": key},
    )
    assert first.status_code == 201, first.text
    session = seed["factory"]()
    try:
        session.execute(
            text("UPDATE mdm.party SET status = 'inactive' WHERE id = :id"),
            {"id": seed["transporter_id"]},
        )
        session.commit()
    finally:
        session.close()
    replay = client.post(
        "/api/v1/procurement/gate-entries",
        params=_params(seed),
        json=payload,
        headers={"Idempotency-Key": key},
    )
    assert replay.status_code == 201, replay.text
    assert replay.json()["id"] == first.json()["id"]


def test_void_idempotency_normalizes_reason_whitespace(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    client = _client(db_settings, seed["weigher"])
    gate_id = _register_gate(client, seed, vehicle="LD-VOID-IDEM")
    ticket_id = _create_ticket(client, seed, gate_id)
    key = f"void-idem-{uuid7()}"
    first = client.post(
        f"/api/v1/procurement/tickets/{ticket_id}/void",
        params=_params(seed),
        json={"reason": "  bad   load  "},
        headers={"Idempotency-Key": key},
    )
    assert first.status_code == 200, first.text
    replay = client.post(
        f"/api/v1/procurement/tickets/{ticket_id}/void",
        params=_params(seed),
        json={"reason": "bad load"},
        headers={"Idempotency-Key": key},
    )
    assert replay.status_code == 200, replay.text
    assert replay.json()["id"] == first.json()["id"]
    assert replay.json()["void_reason"] == "bad load"


def test_runtime_role_cannot_mutate_weighment_history_or_finalized_ticket(
    db_settings, db_engine
) -> None:
    seed = _seed(db_engine)
    weigher = _client(db_settings, seed["weigher"])
    gate_id = _register_gate(weigher, seed, vehicle="LD-IMMUT")
    ticket_id = _create_ticket(weigher, seed, gate_id)
    _record_measurement(weigher, seed, ticket_id, "loaded", "18000")
    _record_measurement(weigher, seed, ticket_id, "empty", "8000")
    _finalize(weigher, seed, ticket_id)
    session = seed["factory"]()
    try:
        event_id = (
            session.execute(
                text(
                    "SELECT id FROM procurement.weighment_event "
                    "WHERE organization_id = :o AND ticket_id = :t AND is_active"
                ),
                {"o": seed["org_id"], "t": ticket_id},
            )
            .scalars()
            .first()
        )
        assert event_id is not None
        checks = (
            (
                text("UPDATE procurement.weighment_event SET weight_value = 19000 WHERE id = :id"),
                event_id,
                "23514",
            ),
            (
                text(
                    "UPDATE procurement.weighbridge_ticket SET net_load_weight = 1 WHERE id = :id"
                ),
                ticket_id,
                "23514",
            ),
            (
                text("DELETE FROM procurement.weighment_event WHERE id = :id"),
                event_id,
                "42501",
            ),
        )
        for statement, target_id, expected_sqlstate in checks:
            with pytest.raises(DBAPIError) as caught, session.begin_nested():
                session.execute(statement, {"id": target_id})
            assert getattr(caught.value.orig, "sqlstate", None) == expected_sqlstate
        session.rollback()
    finally:
        session.close()
