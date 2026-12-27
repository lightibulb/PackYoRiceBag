"""P3.4 HTTP + DB integration tests for purchase receipts and inventory posting.

Real PostgreSQL. Marker db/security (also integration by directory auto-marker).
Verify: physical quantity posts to inventory while quality-adjusted commercial
quantity stays distinct; source eligibility; duplicate/concurrency-safe posting;
lot/movement/balance traceability; lifecycle/reversal; tenant isolation; DB
immutability and rollback.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from pyrb.config import Settings
from pyrb.main import create_app
from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.infrastructure.authorization_repositories import PermissionRepository
from pyrb.modules.iam.infrastructure.models import Grant, Membership, Role, RolePermission, User
from pyrb.modules.inventory.infrastructure.models import (
    InventoryLot,
    StockBalance,
    StockMovement,
    StockTransaction,
)
from pyrb.modules.mdm.infrastructure.models import Party, PartyRole
from pyrb.modules.mdm.infrastructure.product_models import Product
from pyrb.modules.mdm.infrastructure.uom_models import UnitOfMeasure
from pyrb.modules.org.infrastructure.location_models import StorageLocation
from pyrb.modules.org.infrastructure.models import Branch, Organization, Warehouse
from pyrb.modules.procurement.application import permissions as pperms
from pyrb.modules.procurement.application.commands import (
    contracts,
    purchase_orders,
)
from pyrb.modules.procurement.application.commands import receipts as receipt_commands
from pyrb.modules.procurement.infrastructure.quality_models import QualityInspection
from pyrb.modules.procurement.infrastructure.receipt_models import PurchaseReceipt
from pyrb.modules.procurement.infrastructure.weighbridge_models import (
    WeighbridgeStation,
)
from pyrb.platform.audit.models import AuditEvent
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = [pytest.mark.db, pytest.mark.security]
PASSWORD = "p34-api-password"


def _uniq(prefix: str) -> str:
    return f"{prefix}{uuid7().hex[-12:].upper()}"


def _today():
    return datetime.now(UTC).date()


def _add_user(session, org_id, codes):
    user = User(
        id=uuid7(),
        login_identity=f"p34-{uuid7()}@example.com",
        password_hash=hash_password(PASSWORD),
        display_name="P34 API",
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
            login_identity=f"seed34-{uuid7()}@example.com",
            password_hash=hash_password(PASSWORD),
            display_name="Seed",
            is_active=True,
        )
        session.add(actor)
        session.flush()
        org = Organization(id=uuid7(), code=_uniq("P34"), name="P34 Org", status="active")
        other_org = Organization(id=uuid7(), code=_uniq("P3Y"), name="Other Org", status="active")
        session.add_all([org, other_org])
        session.flush()
        branch = Branch(id=uuid7(), organization_id=org.id, code="B1", name="Main", status="active")
        other_branch = Branch(
            id=uuid7(), organization_id=org.id, code="B2", name="Second", status="active"
        )
        other_org_branch = Branch(
            id=uuid7(), organization_id=other_org.id, code="B1", name="Other", status="active"
        )
        session.add_all([branch, other_branch, other_org_branch])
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
        other_supplier = Party(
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
        session.add_all([supplier, other_supplier, transporter])
        session.flush()
        for party_id, role_code in (
            (supplier.id, "supplier"),
            (other_supplier.id, "supplier"),
            (transporter.id, "transporter"),
        ):
            session.add(
                PartyRole(
                    id=uuid7(),
                    organization_id=org.id,
                    party_id=party_id,
                    role_code=role_code,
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
        other_product = Product(
            id=uuid7(),
            organization_id=org.id,
            code="RICE",
            name="Rice",
            name_normalized="rice",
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
            factor_to_canonical=Decimal("37.32417216"),
            is_canonical=False,
            is_system_defined=False,
            is_active=True,
            created_by_id=actor.id,
            updated_by_id=actor.id,
        )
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
        warehouse = Warehouse(
            id=uuid7(),
            organization_id=org.id,
            branch_id=branch.id,
            code=_uniq("WH"),
            name="Main Warehouse",
            status="active",
        )
        session.add_all([product, other_product, kg, maund, station, warehouse])
        session.flush()
        location = StorageLocation(
            id=uuid7(),
            organization_id=org.id,
            warehouse_id=warehouse.id,
            parent_id=None,
            code="BIN-01",
            name="Receiving Bin",
            location_type="bin",
            purpose="receiving",
            status="active",
            created_by_id=actor.id,
            updated_by_id=actor.id,
        )
        inactive_location = StorageLocation(
            id=uuid7(),
            organization_id=org.id,
            warehouse_id=warehouse.id,
            parent_id=None,
            code="BIN-OFF",
            name="Inactive Bin",
            location_type="bin",
            purpose="receiving",
            status="inactive",
            created_by_id=actor.id,
            updated_by_id=actor.id,
        )
        wrong_purpose_location = StorageLocation(
            id=uuid7(),
            organization_id=org.id,
            warehouse_id=warehouse.id,
            parent_id=None,
            code="HOLD-01",
            name="Quality Hold",
            location_type="bin",
            purpose="quality_hold",
            status="active",
            created_by_id=actor.id,
            updated_by_id=actor.id,
        )
        other_warehouse = Warehouse(
            id=uuid7(),
            organization_id=org.id,
            branch_id=other_branch.id,
            code=_uniq("WH2"),
            name="Second Warehouse",
            status="active",
        )
        other_org_warehouse = Warehouse(
            id=uuid7(),
            organization_id=other_org.id,
            branch_id=other_org_branch.id,
            code=_uniq("WHO"),
            name="Other Warehouse",
            status="active",
        )
        session.add_all([location, inactive_location, wrong_purpose_location])
        session.add_all([other_warehouse, other_org_warehouse])
        session.flush()
        other_location = StorageLocation(
            id=uuid7(),
            organization_id=org.id,
            warehouse_id=other_warehouse.id,
            parent_id=None,
            code="BIN-02",
            name="Second Bin",
            location_type="bin",
            purpose="storage",
            status="active",
            created_by_id=actor.id,
            updated_by_id=actor.id,
        )
        other_org_location = StorageLocation(
            id=uuid7(),
            organization_id=other_org.id,
            warehouse_id=other_org_warehouse.id,
            parent_id=None,
            code="BIN-03",
            name="Other Org Bin",
            location_type="bin",
            purpose="receiving",
            status="active",
            created_by_id=actor.id,
            updated_by_id=actor.id,
        )
        session.add_all([other_location, other_org_location])
        session.flush()
        all_codes = frozenset(code for code, _ in pperms.PERMISSIONS)
        admin = _add_user(session, org.id, all_codes)
        reader = _add_user(
            session,
            org.id,
            frozenset({pperms.PURCHASE_RECEIPTS_READ}),
        )
        poster = _add_user(
            session,
            org.id,
            frozenset({pperms.PURCHASE_RECEIPTS_READ, pperms.PURCHASE_RECEIPTS_POST}),
        )
        other_admin = _add_user(session, other_org.id, all_codes)
        session.commit()
        context = AuthorizationContext(user_id=admin.id, org_id=org.id, permissions=all_codes)
        return {
            "factory": factory,
            "org_id": org.id,
            "other_org_id": other_org.id,
            "branch_id": branch.id,
            "other_branch_id": other_branch.id,
            "supplier_id": supplier.id,
            "other_supplier_id": other_supplier.id,
            "transporter_id": transporter.id,
            "product_id": product.id,
            "other_product_id": other_product.id,
            "kg_id": kg.id,
            "maund_id": maund.id,
            "station_id": station.id,
            "warehouse_id": warehouse.id,
            "location_id": location.id,
            "inactive_location_id": inactive_location.id,
            "wrong_purpose_location_id": wrong_purpose_location.id,
            "other_warehouse_id": other_warehouse.id,
            "other_location_id": other_location.id,
            "other_org_warehouse_id": other_org_warehouse.id,
            "other_org_location_id": other_org_location.id,
            "admin": admin.login_identity,
            "admin_id": admin.id,
            "reader": reader.login_identity,
            "poster": poster.login_identity,
            "other_admin": other_admin.login_identity,
            "other_admin_id": other_admin.id,
            "context": context,
        }
    finally:
        session.close()


_CLIENTS: list[TestClient] = []


@pytest.fixture(autouse=True)
def _close_clients():
    yield
    while _CLIENTS:
        client = _CLIENTS.pop()
        client.__exit__(None, None, None)


def _client(db_settings: Settings, login: str) -> TestClient:
    client = TestClient(create_app(db_settings))
    client.__enter__()
    _CLIENTS.append(client)
    response = client.post(
        "/api/v1/auth/login",
        json={"login_identity": login, "password": PASSWORD},
    )
    assert response.status_code == 200, response.text
    client.headers["x-csrf-token"] = response.json()["csrf_token"]
    return client


def _params(seed) -> dict:
    return {"org_id": str(seed["org_id"])}


def _create_contract_po(
    seed,
    *,
    supplier_id=None,
    product_id=None,
    contracted="10000",
    ordered="10000",
    tolerance=None,
    unit_id=None,
    create_contract=True,
    create_po=True,
):
    supplier_id = supplier_id or seed["supplier_id"]
    product_id = product_id or seed["product_id"]
    unit_id = unit_id or seed["kg_id"]
    today = _today()
    session = seed["factory"]()
    try:
        context = seed["context"]
        contract_id = None
        contract_line_id = None
        if create_contract:
            contract = contracts.handle_create_contract(
                session,
                context,
                branch_id=seed["branch_id"],
                supplier_party_id=supplier_id,
                contract_date=today,
                effective_date=today - timedelta(days=30),
                expiry_date=today + timedelta(days=365),
                currency="PKR",
            )
            contract_line = contracts.handle_add_contract_line(
                session,
                context,
                contract_id=contract.id,
                product_id=product_id,
                contracted_quantity=contracted,
                unit_id=unit_id,
                price_basis_quantity="1",
                price_basis_unit_id=unit_id,
                unit_price="100",
                quantity_tolerance_percent=tolerance,
            )
            contracts.handle_submit_contract(session, context, contract_id=contract.id)
            contracts.handle_approve_contract(session, context, contract_id=contract.id)
            contract_id = contract.id
            contract_line_id = contract_line.id
        po_id = None
        po_line_id = None
        if create_po:
            po = purchase_orders.handle_create_purchase_order(
                session,
                context,
                branch_id=seed["branch_id"],
                supplier_party_id=supplier_id,
                contract_id=contract_id,
                order_date=today,
                currency="PKR",
            )
            po_line = purchase_orders.handle_add_purchase_order_line(
                session,
                context,
                po_id=po.id,
                product_id=product_id,
                contract_line_id=contract_line_id,
                ordered_quantity=ordered,
                unit_id=unit_id,
                price_basis_quantity="1",
                price_basis_unit_id=unit_id,
                unit_price="100",
            )
            purchase_orders.handle_submit_purchase_order(session, context, po_id=po.id)
            purchase_orders.handle_approve_purchase_order(session, context, po_id=po.id)
            purchase_orders.handle_issue_purchase_order(session, context, po_id=po.id)
            po_id = po.id
            po_line_id = po_line.id
        session.commit()
        return contract_id, po_id, po_line_id
    finally:
        session.close()


def _create_parameter(client, seed, *, code="MOISTURE", name="Moisture") -> UUID:
    r = client.post(
        "/api/v1/procurement/quality-parameters",
        params=_params(seed),
        json={"code": code, "name": name},
    )
    assert r.status_code == 201, r.text
    return UUID(r.json()["id"])


def _create_policy(client, seed, *, code="M-DIRECT", parameter_id, reference_value="14") -> UUID:
    r = client.post(
        "/api/v1/procurement/quality-deduction-policies",
        params=_params(seed),
        json={
            "code": code,
            "policy_type": "moisture_direct_percentage_point",
            "calculation_basis": "original_net_load",
            "effective_from": (_today() - timedelta(days=1)).isoformat(),
            "effective_to": (_today() + timedelta(days=365)).isoformat(),
            "parameter_id": str(parameter_id),
            "reference_value": reference_value,
        },
    )
    assert r.status_code == 201, r.text
    policy_id = UUID(r.json()["id"])
    for target in ("approve", "activate"):
        r = client.post(
            f"/api/v1/procurement/quality-deduction-policies/{policy_id}/{target}",
            params=_params(seed),
        )
        assert r.status_code == 200, r.text
    return policy_id


def _create_spec(client, seed, *, contract_id=None, suffix="") -> UUID:
    parameter_id = _create_parameter(client, seed, code=f"MOIST{suffix}", name=f"Moisture {suffix}")
    policy_id = _create_policy(client, seed, code=f"MDIR{suffix}", parameter_id=parameter_id)
    payload = {
        "code": f"PADDY{suffix}",
        "effective_from": (_today() - timedelta(days=1)).isoformat(),
        "effective_to": (_today() + timedelta(days=365)).isoformat(),
        "contract_id": None if contract_id is None else str(contract_id),
        "product_id": None if contract_id is not None else str(seed["product_id"]),
        "requirements": [
            {
                "parameter_id": str(parameter_id),
                "required": True,
                "deduction_policy_id": str(policy_id),
            }
        ],
    }
    r = client.post(
        "/api/v1/procurement/quality-specifications",
        params=_params(seed),
        json=payload,
    )
    assert r.status_code == 201, r.text
    spec_id = UUID(r.json()["specification"]["id"])
    for target in ("approve", "activate"):
        r = client.post(
            f"/api/v1/procurement/quality-specifications/{spec_id}/{target}",
            params=_params(seed),
        )
        assert r.status_code == 200, r.text
    return parameter_id, spec_id


def _finalized_ticket(
    client,
    seed,
    *,
    vehicle,
    contract_id=None,
    po_id=None,
    po_line_id=None,
    supplier_id=None,
    product_id=None,
    loaded="18000",
    empty="8000",
):
    payload = {
        "branch_id": str(seed["branch_id"]),
        "vehicle_registration": vehicle,
        "transporter_party_id": str(seed["transporter_id"]),
        "supplier_party_id": str(supplier_id or seed["supplier_id"]),
        "expected_product_id": str(product_id or seed["product_id"]),
    }
    if contract_id is not None:
        payload["contract_id"] = str(contract_id)
    if po_id is not None:
        payload["purchase_order_id"] = str(po_id)
    if po_line_id is not None:
        payload["purchase_order_line_id"] = str(po_line_id)
    r = client.post(
        "/api/v1/procurement/gate-entries",
        params=_params(seed),
        json=payload,
        headers={"Idempotency-Key": f"ge-{uuid7()}"},
    )
    assert r.status_code == 201, r.text
    gate_id = UUID(r.json()["id"])
    r = client.post(
        "/api/v1/procurement/tickets",
        params=_params(seed),
        json={"gate_entry_id": str(gate_id), "station_id": str(seed["station_id"])},
        headers={"Idempotency-Key": f"wt-{uuid7()}"},
    )
    assert r.status_code == 201, r.text
    ticket_id = UUID(r.json()["id"])
    for role, weight in (("loaded", loaded), ("empty", empty)):
        r = client.post(
            f"/api/v1/procurement/tickets/{ticket_id}/measurements",
            params=_params(seed),
            json={
                "measurement_role": role,
                "weight_value": str(weight),
                "unit_id": str(seed["kg_id"]),
                "measured_at": datetime.now(UTC).isoformat(),
            },
            headers={"Idempotency-Key": f"m-{uuid7()}"},
        )
        assert r.status_code == 201, r.text
    r = client.post(
        f"/api/v1/procurement/tickets/{ticket_id}/finalize",
        params=_params(seed),
        json={},
        headers={"Idempotency-Key": f"fin-{uuid7()}"},
    )
    assert r.status_code == 200, r.text
    return gate_id, ticket_id


def _finalized_inspection(
    client,
    seed,
    *,
    vehicle,
    parameter_id,
    spec_id,
    contract_id=None,
    po_id=None,
    po_line_id=None,
    supplier_id=None,
    product_id=None,
    value="18",
    outcome="accepted",
    reason=None,
    loaded="18000",
    empty="8000",
    finalize=True,
):
    gate_id, ticket_id = _finalized_ticket(
        client,
        seed,
        vehicle=vehicle,
        contract_id=contract_id,
        po_id=po_id,
        po_line_id=po_line_id,
        supplier_id=supplier_id,
        product_id=product_id,
        loaded=loaded,
        empty=empty,
    )
    r = client.post(
        "/api/v1/procurement/quality-inspections",
        params=_params(seed),
        json={
            "weighbridge_ticket_id": str(ticket_id),
            "specification_id": str(spec_id),
        },
        headers={"Idempotency-Key": f"qi-{uuid7()}"},
    )
    assert r.status_code == 201, r.text
    inspection_id = UUID(r.json()["id"])
    r = client.post(
        f"/api/v1/procurement/quality-inspections/{inspection_id}/samples",
        params=_params(seed),
        json={},
        headers={"Idempotency-Key": f"qs-{uuid7()}"},
    )
    assert r.status_code == 201, r.text
    sample_id = r.json()["id"]
    r = client.post(
        f"/api/v1/procurement/quality-inspections/{inspection_id}/observations",
        params=_params(seed),
        json={
            "sample_id": sample_id,
            "parameter_id": str(parameter_id),
            "value": value,
        },
        headers={"Idempotency-Key": f"qo-{uuid7()}"},
    )
    assert r.status_code == 201, r.text
    r = client.post(
        f"/api/v1/procurement/quality-inspections/{inspection_id}/evaluate",
        params=_params(seed),
        json={},
        headers={"Idempotency-Key": f"qe-{uuid7()}"},
    )
    assert r.status_code == 201, r.text
    if finalize:
        payload = {"outcome": outcome}
        if reason is not None:
            payload["reason"] = reason
        if outcome == "rejected" and reason is None:
            payload["reason"] = "Rejected by quality"
        if outcome == "conditionally_accepted":
            payload["reason"] = "Accepted subject to drying"
        r = client.post(
            f"/api/v1/procurement/quality-inspections/{inspection_id}/finalize",
            params=_params(seed),
            json=payload,
            headers={"Idempotency-Key": f"qd-{uuid7()}"},
        )
        assert r.status_code == 201, r.text
    return {
        "gate_id": gate_id,
        "ticket_id": ticket_id,
        "inspection_id": inspection_id,
    }


def _create_receipt(
    client,
    seed,
    inspection_id,
    *,
    warehouse_id=None,
    location_id=None,
    key=None,
    **extra,
):
    payload = {
        "quality_inspection_id": str(inspection_id),
        "warehouse_id": str(warehouse_id or seed["warehouse_id"]),
        "location_id": str(location_id or seed["location_id"]),
    }
    payload.update(extra)
    return client.post(
        "/api/v1/procurement/purchase-receipts",
        params=_params(seed),
        json=payload,
        headers={"Idempotency-Key": key or f"pr-{uuid7()}"},
    )


def _post_receipt(client, seed, receipt_id, *, key=None, expected_version=None):
    params = _params(seed)
    if expected_version is not None:
        params["expected_version"] = expected_version
    return client.post(
        f"/api/v1/procurement/purchase-receipts/{receipt_id}/post",
        params=params,
        json={},
        headers={"Idempotency-Key": key or f"post-{uuid7()}"},
    )


# --- Happy path and traceability -------------------------------------------


def test_post_receipt_creates_inventory_lot_movement_balance_and_progress(
    db_settings, db_engine
) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    contract_id, po_id, po_line_id = _create_contract_po(seed)
    parameter_id, spec_id = _create_spec(admin, seed, contract_id=contract_id)
    delivery = _finalized_inspection(
        admin,
        seed,
        vehicle="PR-01",
        parameter_id=parameter_id,
        spec_id=spec_id,
        contract_id=contract_id,
        po_id=po_id,
        po_line_id=po_line_id,
    )
    created = _create_receipt(admin, seed, delivery["inspection_id"])
    assert created.status_code == 201, created.text
    draft = created.json()
    assert draft["status"] == "draft"
    assert draft["receipt_number"].startswith("PR-")
    assert Decimal(draft["physical_quantity"]) == Decimal("10000")
    assert Decimal(draft["inventory_quantity"]) == Decimal("10000")
    assert Decimal(draft["quality_adjusted_quantity"]) == Decimal("9600")
    assert draft["unit_code"] == "KG"
    assert draft["lot_id"] is None
    assert draft["inventory_movement_id"] is None
    assert draft["quality_snapshot"]["specification_version"] == 1
    assert draft["quality_snapshot"]["total_deduction"] == "400.000000000000"
    receipt_id = UUID(draft["id"])
    # Draft creation does not affect inventory or procurement progress.
    session = seed["factory"]()
    try:
        assert session.execute(select(func.count()).select_from(InventoryLot)).scalar_one() == 0
        assert session.execute(select(func.count()).select_from(StockMovement)).scalar_one() == 0
    finally:
        session.close()
    po_detail = admin.get(f"/api/v1/procurement/purchase-orders/{po_id}", params=_params(seed))
    assert po_detail.status_code == 200, po_detail.text
    assert Decimal(po_detail.json()["lines"][0]["received_quantity_kg"]) == Decimal("0")

    posted = _post_receipt(admin, seed, receipt_id)
    assert posted.status_code == 200, posted.text
    body = posted.json()
    assert body["status"] == "posted"
    assert body["lot_id"] is not None
    assert body["inventory_transaction_id"] is not None
    assert body["inventory_movement_id"] is not None
    assert body["posted_by_id"] == str(seed["admin_id"])

    session = seed["factory"]()
    try:
        lot = session.get(InventoryLot, UUID(body["lot_id"]))
        assert lot is not None
        assert lot.lot_code == f"LOT-{draft['receipt_number']}"
        assert lot.supplier_party_id == seed["supplier_id"]
        assert lot.product_id == seed["product_id"]
        assert lot.owner_party_id is None
        assert lot.custody_class == "owned"
        assert lot.stage_code == "paddy"
        assert lot.condition_code == "unrestricted"
        assert lot.origin_document_id == receipt_id
        txn = session.get(StockTransaction, UUID(body["inventory_transaction_id"]))
        assert txn is not None
        assert txn.transaction_type == "purchase_receipt"
        assert txn.source_document_id == receipt_id
        movement = session.get(StockMovement, UUID(body["inventory_movement_id"]))
        assert movement is not None
        assert movement.movement_kind == "receipt"
        assert Decimal(movement.quantity_delta) == Decimal("10000.000000000000")
        assert movement.lot_id == lot.id
        assert movement.location_id == seed["location_id"]
        assert movement.source_document_id == receipt_id
        balances = (
            session.execute(select(StockBalance).where(StockBalance.lot_id == lot.id))
            .scalars()
            .all()
        )
        assert len(balances) == 1
        assert Decimal(balances[0].on_hand_qty) == Decimal("10000.000000000000")
        assert Decimal(balances[0].reserved_qty) == Decimal("0")
        assert (
            session.execute(
                select(func.count())
                .select_from(PurchaseReceipt)
                .where(PurchaseReceipt.organization_id == seed["other_org_id"])
            ).scalar_one()
            == 0
        )
        assert (
            session.execute(
                select(func.count())
                .select_from(InventoryLot)
                .where(InventoryLot.organization_id == seed["other_org_id"])
            ).scalar_one()
            == 0
        )
        audits = (
            session.execute(
                select(AuditEvent.action).where(
                    AuditEvent.org_id == seed["org_id"],
                    AuditEvent.resource_id == str(receipt_id),
                )
            )
            .scalars()
            .all()
        )
        assert "procurement.purchase_receipt.created" in audits
        assert "procurement.purchase_receipt.posted" in audits
    finally:
        session.close()
    po_detail = admin.get(f"/api/v1/procurement/purchase-orders/{po_id}", params=_params(seed))
    assert po_detail.status_code == 200, po_detail.text
    assert Decimal(po_detail.json()["lines"][0]["received_quantity_kg"]) == Decimal("10000")
    assert Decimal(po_detail.json()["lines"][0]["remaining_receivable_quantity_kg"]) == Decimal("0")
    contract_detail = admin.get(
        f"/api/v1/procurement/contracts/{contract_id}", params=_params(seed)
    )
    assert contract_detail.status_code == 200, contract_detail.text
    assert Decimal(contract_detail.json()["lines"][0]["received_quantity_kg"]) == Decimal("10000")


def test_receipt_quality_adjusted_commercial_quantity_does_not_reduce_inventory(
    db_settings, db_engine
) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    contract_id, po_id, po_line_id = _create_contract_po(seed)
    parameter_id, spec_id = _create_spec(admin, seed, contract_id=contract_id)
    delivery = _finalized_inspection(
        admin,
        seed,
        vehicle="PR-02",
        parameter_id=parameter_id,
        spec_id=spec_id,
        contract_id=contract_id,
        po_id=po_id,
        po_line_id=po_line_id,
        value="18",
    )
    draft = _create_receipt(admin, seed, delivery["inspection_id"]).json()
    assert Decimal(draft["physical_quantity"]) == Decimal("10000")
    assert Decimal(draft["quality_adjusted_quantity"]) == Decimal("9600")
    assert Decimal(draft["quality_snapshot"]["total_deduction"]) == Decimal("400")
    posted = _post_receipt(admin, seed, UUID(draft["id"]))
    assert posted.status_code == 200, posted.text
    session = seed["factory"]()
    try:
        movement = session.get(StockMovement, UUID(posted.json()["inventory_movement_id"]))
        assert movement is not None
        assert Decimal(movement.quantity_delta) == Decimal("10000.000000000000")
        balance = session.execute(
            select(StockBalance).where(StockBalance.lot_id == UUID(posted.json()["lot_id"]))
        ).scalar_one()
        assert Decimal(balance.on_hand_qty) == Decimal("10000.000000000000")
    finally:
        session.close()


def test_unit_conversion_and_remaining_receivable_quantity(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    contract_id, po_id, po_line_id = _create_contract_po(
        seed,
        contracted="300",
        ordered="300",
        unit_id=seed["maund_id"],
    )
    parameter_id, spec_id = _create_spec(admin, seed, contract_id=contract_id)
    first = _finalized_inspection(
        admin,
        seed,
        vehicle="PR-03",
        parameter_id=parameter_id,
        spec_id=spec_id,
        contract_id=contract_id,
        po_id=po_id,
        po_line_id=po_line_id,
        loaded="18000",
        empty="8000",
    )
    draft = _create_receipt(admin, seed, first["inspection_id"]).json()
    assert Decimal(draft["physical_quantity"]) == Decimal("10000")
    posted = _post_receipt(admin, seed, UUID(draft["id"]))
    assert posted.status_code == 200, posted.text
    detail = admin.get(f"/api/v1/procurement/purchase-orders/{po_id}", params=_params(seed))
    assert detail.status_code == 200, detail.text
    line = detail.json()["lines"][0]
    # 300 maunds x 37.32417216 = 11197.251648 kg; remaining 1197.251648 kg.
    assert Decimal(line["received_quantity_kg"]) == Decimal("10000")
    assert Decimal(line["remaining_receivable_quantity_kg"]) == Decimal("1197.251648")
    second = _finalized_inspection(
        admin,
        seed,
        vehicle="PR-04",
        parameter_id=parameter_id,
        spec_id=spec_id,
        contract_id=contract_id,
        po_id=po_id,
        po_line_id=po_line_id,
        loaded="7500",
        empty="6000",
    )
    over = _create_receipt(admin, seed, second["inspection_id"])
    assert over.status_code == 409, over.text
    assert "procurement.receipt_exceeds_remaining" in over.text


def test_contract_tolerance_allows_approved_over_receipt(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    contract_id, _po_id, _po_line_id = _create_contract_po(
        seed,
        contracted="10000",
        tolerance="2",
        create_po=False,
    )
    parameter_id, spec_id = _create_spec(admin, seed, contract_id=contract_id)
    within = _finalized_inspection(
        admin,
        seed,
        vehicle="PR-05",
        parameter_id=parameter_id,
        spec_id=spec_id,
        contract_id=contract_id,
        loaded="18100",
        empty="8000",
    )
    # 10100 kg <= 10200 kg contract tolerance.
    draft = _create_receipt(admin, seed, within["inspection_id"])
    assert draft.status_code == 201, draft.text
    over = _finalized_inspection(
        admin,
        seed,
        vehicle="PR-06",
        parameter_id=parameter_id,
        spec_id=spec_id,
        contract_id=contract_id,
        loaded="18300",
        empty="8000",
    )
    rejected = _create_receipt(admin, seed, over["inspection_id"])
    assert rejected.status_code == 409, rejected.text
    assert "procurement.receipt_exceeds_remaining" in rejected.text
    exact = _finalized_inspection(
        admin,
        seed,
        vehicle="PR-07",
        parameter_id=parameter_id,
        spec_id=spec_id,
        contract_id=contract_id,
        loaded="18200",
        empty="8000",
    )
    exact_draft = _create_receipt(admin, seed, exact["inspection_id"])
    assert exact_draft.status_code == 201, exact_draft.text
    assert Decimal(exact_draft.json()["physical_quantity"]) == Decimal("10200")
    just_over = _finalized_inspection(
        admin,
        seed,
        vehicle="PR-08",
        parameter_id=parameter_id,
        spec_id=spec_id,
        contract_id=contract_id,
        loaded="18200.001",
        empty="8000",
    )
    just_over_draft = _create_receipt(admin, seed, just_over["inspection_id"])
    assert just_over_draft.status_code == 409, just_over_draft.text
    assert "procurement.receipt_exceeds_remaining" in just_over_draft.text


# --- Eligibility failures ---------------------------------------------------


def test_receipt_rejects_ineligible_quality_ticket_and_commitment(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    contract_id, po_id, po_line_id = _create_contract_po(seed)
    parameter_id, spec_id = _create_spec(admin, seed, contract_id=contract_id)
    # Pending/evaluated-only inspection is not finalized.
    pending = _finalized_inspection(
        admin,
        seed,
        vehicle="PR-10",
        parameter_id=parameter_id,
        spec_id=spec_id,
        contract_id=contract_id,
        po_id=po_id,
        po_line_id=po_line_id,
        finalize=False,
    )
    r = _create_receipt(admin, seed, pending["inspection_id"])
    assert r.status_code == 409, r.text
    assert "procurement.receipt_quality_not_eligible" in r.text
    # Rejected decision is not receivable.
    rejected = _finalized_inspection(
        admin,
        seed,
        vehicle="PR-11",
        parameter_id=parameter_id,
        spec_id=spec_id,
        contract_id=contract_id,
        po_id=po_id,
        po_line_id=po_line_id,
        outcome="rejected",
    )
    r = _create_receipt(admin, seed, rejected["inspection_id"])
    assert r.status_code == 409, r.text
    assert "procurement.receipt_quality_not_eligible" in r.text
    # Accepted decision on a ticket voided later is no longer eligible.
    voided = _finalized_inspection(
        admin,
        seed,
        vehicle="PR-12",
        parameter_id=parameter_id,
        spec_id=spec_id,
        contract_id=contract_id,
        po_id=po_id,
        po_line_id=po_line_id,
    )
    void = admin.post(
        f"/api/v1/procurement/tickets/{voided['ticket_id']}/void",
        params=_params(seed),
        json={"reason": "Ticket voided after inspection"},
        headers={"Idempotency-Key": f"vt-{uuid7()}"},
    )
    assert void.status_code == 200, void.text
    r = _create_receipt(admin, seed, voided["inspection_id"])
    assert r.status_code == 409, r.text
    assert (
        "procurement.ticket_not_eligible" in r.text
        or "procurement.receipt_quality_not_eligible" in r.text
    )
    # Cancelled purchase order is not an eligible commitment.
    cancelled_delivery = _finalized_inspection(
        admin,
        seed,
        vehicle="PR-13",
        parameter_id=parameter_id,
        spec_id=spec_id,
        contract_id=contract_id,
        po_id=po_id,
        po_line_id=po_line_id,
    )
    session = seed["factory"]()
    try:
        purchase_orders.handle_cancel_purchase_order(
            session, seed["context"], po_id=po_id, reason="Cancelled before receiving"
        )
    finally:
        session.close()
    r = _create_receipt(admin, seed, cancelled_delivery["inspection_id"])
    assert r.status_code == 409, r.text
    assert "procurement.receipt_commitment_not_eligible" in r.text


def test_receipt_requires_commitment_and_valid_warehouse_location(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    parameter_id, spec_id = _create_spec(admin, seed)
    unscheduled = _finalized_inspection(
        admin,
        seed,
        vehicle="PR-14",
        parameter_id=parameter_id,
        spec_id=spec_id,
    )
    r = _create_receipt(admin, seed, unscheduled["inspection_id"])
    assert r.status_code == 422, r.text
    assert "procurement.receipt_commitment_required" in r.text

    contract_id, po_id, po_line_id = _create_contract_po(seed)
    parameter_id2, spec_id2 = _create_spec(admin, seed, contract_id=contract_id, suffix="2")
    delivery = _finalized_inspection(
        admin,
        seed,
        vehicle="PR-15",
        parameter_id=parameter_id2,
        spec_id=spec_id2,
        contract_id=contract_id,
        po_id=po_id,
        po_line_id=po_line_id,
    )
    bad_wh = _create_receipt(
        admin, seed, delivery["inspection_id"], warehouse_id=seed["other_warehouse_id"]
    )
    assert bad_wh.status_code == 422, bad_wh.text
    assert "procurement.receipt_warehouse_invalid" in bad_wh.text
    cross_org_wh = _create_receipt(
        admin,
        seed,
        delivery["inspection_id"],
        warehouse_id=seed["other_org_warehouse_id"],
        location_id=seed["other_org_location_id"],
    )
    assert cross_org_wh.status_code == 422, cross_org_wh.text
    assert "procurement.receipt_warehouse_invalid" in cross_org_wh.text
    bad_loc = _create_receipt(
        admin,
        seed,
        delivery["inspection_id"],
        location_id=seed["inactive_location_id"],
    )
    assert bad_loc.status_code == 422, bad_loc.text
    assert "procurement.receipt_location_invalid" in bad_loc.text
    wrong_purpose = _create_receipt(
        admin,
        seed,
        delivery["inspection_id"],
        location_id=seed["wrong_purpose_location_id"],
    )
    assert wrong_purpose.status_code == 422, wrong_purpose.text
    assert "procurement.receipt_location_invalid" in wrong_purpose.text
    wrong_wh_loc = _create_receipt(
        admin,
        seed,
        delivery["inspection_id"],
        location_id=seed["other_location_id"],
    )
    assert wrong_wh_loc.status_code == 422, wrong_wh_loc.text
    assert "procurement.receipt_location_invalid" in wrong_wh_loc.text
    cross_org_loc = _create_receipt(
        admin,
        seed,
        delivery["inspection_id"],
        warehouse_id=seed["other_org_warehouse_id"],
        location_id=seed["other_org_location_id"],
    )
    assert cross_org_loc.status_code == 422, cross_org_loc.text


def test_receipt_revalidates_supplier_and_material_against_commitment(
    db_settings, db_engine
) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    contract_id, po_id, po_line_id = _create_contract_po(seed)
    parameter_id, spec_id = _create_spec(admin, seed, contract_id=contract_id)
    delivery = _finalized_inspection(
        admin,
        seed,
        vehicle="PR-16",
        parameter_id=parameter_id,
        spec_id=spec_id,
        contract_id=contract_id,
        po_id=po_id,
        po_line_id=po_line_id,
    )
    session = seed["factory"]()
    try:
        inspection = session.get(QualityInspection, delivery["inspection_id"])
        inspection.supplier_party_id = seed["other_supplier_id"]
        session.commit()
    finally:
        session.close()
    r = _create_receipt(admin, seed, delivery["inspection_id"])
    assert r.status_code == 409, r.text
    assert "procurement.receipt_source_not_eligible" in r.text

    session = seed["factory"]()
    try:
        inspection = session.get(QualityInspection, delivery["inspection_id"])
        inspection.supplier_party_id = seed["supplier_id"]
        inspection.product_id = seed["other_product_id"]
        session.commit()
    finally:
        session.close()
    r = _create_receipt(admin, seed, delivery["inspection_id"])
    assert r.status_code == 409, r.text
    assert "procurement.receipt_source_not_eligible" in r.text


# --- Lifecycle, immutability, reversal, idempotency -------------------------


def test_receipt_lifecycle_update_cancel_post_reverse_and_idempotency(
    db_settings, db_engine
) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    contract_id, po_id, po_line_id = _create_contract_po(seed)
    parameter_id, spec_id = _create_spec(admin, seed, contract_id=contract_id)
    delivery = _finalized_inspection(
        admin,
        seed,
        vehicle="PR-20",
        parameter_id=parameter_id,
        spec_id=spec_id,
        contract_id=contract_id,
        po_id=po_id,
        po_line_id=po_line_id,
    )
    create_key = f"pr-idem-{uuid7()}"
    first = _create_receipt(admin, seed, delivery["inspection_id"], key=create_key)
    assert first.status_code == 201, first.text
    receipt_id = first.json()["id"]
    same = _create_receipt(admin, seed, delivery["inspection_id"], key=create_key)
    assert same.status_code == 201, same.text
    assert same.json()["id"] == receipt_id
    conflict = _create_receipt(
        admin,
        seed,
        delivery["inspection_id"],
        key=create_key,
        notes="different payload",
    )
    assert conflict.status_code == 409, conflict.text
    assert "procurement.idempotency_conflict" in conflict.text
    # Duplicate active receipt from same inspection is rejected.
    duplicate = _create_receipt(admin, seed, delivery["inspection_id"])
    assert duplicate.status_code == 409, duplicate.text
    assert "procurement.receipt_duplicate" in duplicate.text
    # Draft update allowed; protected field smuggling rejected.
    patch = admin.patch(
        f"/api/v1/procurement/purchase-receipts/{receipt_id}",
        params=_params(seed),
        json={"location_id": str(seed["location_id"]), "notes": "Updated dock"},
    )
    assert patch.status_code == 200, patch.text
    assert patch.json()["notes"] == "Updated dock"
    spoof = admin.patch(
        f"/api/v1/procurement/purchase-receipts/{receipt_id}",
        params=_params(seed),
        json={"physical_quantity": "1"},
    )
    assert spoof.status_code == 422, spoof.text
    # Cancel draft, then a fresh draft from the same source is allowed.
    cancel = admin.post(
        f"/api/v1/procurement/purchase-receipts/{receipt_id}/cancel",
        params=_params(seed),
        json={"reason": "Wrong dock"},
        headers={"Idempotency-Key": f"cancel-{uuid7()}"},
    )
    assert cancel.status_code == 200, cancel.text
    assert cancel.json()["status"] == "cancelled"
    session = seed["factory"]()
    try:
        assert (
            session.execute(
                select(func.count())
                .select_from(InventoryLot)
                .where(InventoryLot.origin_document_id == UUID(receipt_id))
            ).scalar_one()
            == 0
        )
        assert (
            session.execute(
                select(func.count())
                .select_from(StockMovement)
                .where(StockMovement.source_document_id == UUID(receipt_id))
            ).scalar_one()
            == 0
        )
    finally:
        session.close()
    post_cancelled = _post_receipt(admin, seed, receipt_id)
    assert post_cancelled.status_code == 409, post_cancelled.text
    assert "procurement.receipt_not_draft" in post_cancelled.text

    second = _create_receipt(admin, seed, delivery["inspection_id"])
    assert second.status_code == 201, second.text
    receipt2 = second.json()["id"]
    post_key = f"post-idem-{uuid7()}"
    posted = _post_receipt(admin, seed, receipt2, key=post_key)
    assert posted.status_code == 200, posted.text
    assert posted.json()["status"] == "posted"
    retry = _post_receipt(admin, seed, receipt2, key=post_key)
    assert retry.status_code == 200, retry.text
    assert retry.json()["id"] == receipt2
    assert retry.json()["inventory_movement_id"] == posted.json()["inventory_movement_id"]
    repost = _post_receipt(admin, seed, receipt2)
    assert repost.status_code == 409, repost.text
    assert "procurement.receipt_not_draft" in repost.text
    patch_posted = admin.patch(
        f"/api/v1/procurement/purchase-receipts/{receipt2}",
        params=_params(seed),
        json={"notes": "cannot edit"},
    )
    assert patch_posted.status_code == 409, patch_posted.text
    session = seed["factory"]()
    try:
        movements = (
            session.execute(
                select(StockMovement).where(StockMovement.source_document_id == UUID(receipt2))
            )
            .scalars()
            .all()
        )
        assert len(movements) == 1
    finally:
        session.close()
    # Reverse posted receipt with compensating movement; duplicate rejected.
    reverse_key = f"rev-{uuid7()}"
    reversed_resp = admin.post(
        f"/api/v1/procurement/purchase-receipts/{receipt2}/reverse",
        params=_params(seed),
        json={"reason": "Supplier load returned"},
        headers={"Idempotency-Key": reverse_key},
    )
    assert reversed_resp.status_code == 200, reversed_resp.text
    rev = reversed_resp.json()
    assert rev["status"] == "reversed"
    assert rev["reversal_movement_id"] is not None
    retry_rev = admin.post(
        f"/api/v1/procurement/purchase-receipts/{receipt2}/reverse",
        params=_params(seed),
        json={"reason": "Supplier load returned"},
        headers={"Idempotency-Key": reverse_key},
    )
    assert retry_rev.status_code == 200, retry_rev.text
    assert retry_rev.json()["reversal_movement_id"] == rev["reversal_movement_id"]
    duplicate_rev = admin.post(
        f"/api/v1/procurement/purchase-receipts/{receipt2}/reverse",
        params=_params(seed),
        json={"reason": "Second reversal"},
        headers={"Idempotency-Key": f"rev2-{uuid7()}"},
    )
    assert duplicate_rev.status_code == 409, duplicate_rev.text
    assert "procurement.receipt_not_posted" in duplicate_rev.text
    session = seed["factory"]()
    try:
        all_movements = (
            session.execute(
                select(StockMovement)
                .where(StockMovement.source_document_id == UUID(receipt2))
                .order_by(StockMovement.movement_kind)
            )
            .scalars()
            .all()
        )
        assert len(all_movements) == 2
        by_kind = {row.movement_kind: row for row in all_movements}
        assert Decimal(by_kind["receipt"].quantity_delta) == Decimal("10000")
        assert Decimal(by_kind["reversal"].quantity_delta) == Decimal("-10000")
        balance = session.execute(
            select(StockBalance).where(StockBalance.lot_id == UUID(rev["lot_id"]))
        ).scalar_one()
        assert Decimal(balance.on_hand_qty) == Decimal("0")
        reversal_txn = session.get(StockTransaction, UUID(rev["reversal_transaction_id"]))
        assert reversal_txn is not None
        assert reversal_txn.transaction_type == "purchase_receipt_reversal"
        assert reversal_txn.reversal_of_transaction_id == UUID(rev["inventory_transaction_id"])
        assert session.get(StockTransaction, UUID(rev["inventory_transaction_id"])) is not None
    finally:
        session.close()
    po_detail = admin.get(f"/api/v1/procurement/purchase-orders/{po_id}", params=_params(seed))
    assert po_detail.status_code == 200, po_detail.text
    assert Decimal(po_detail.json()["lines"][0]["received_quantity_kg"]) == Decimal("0")
    assert Decimal(po_detail.json()["lines"][0]["remaining_receivable_quantity_kg"]) == Decimal(
        "10000"
    )


def test_conditional_acceptance_requires_approval_metadata(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    contract_id, po_id, po_line_id = _create_contract_po(seed)
    parameter_id, spec_id = _create_spec(admin, seed, contract_id=contract_id)
    delivery = _finalized_inspection(
        admin,
        seed,
        vehicle="PR-21",
        parameter_id=parameter_id,
        spec_id=spec_id,
        contract_id=contract_id,
        po_id=po_id,
        po_line_id=po_line_id,
        outcome="conditionally_accepted",
    )
    r = _create_receipt(admin, seed, delivery["inspection_id"])
    assert r.status_code == 201, r.text
    assert Decimal(r.json()["quality_adjusted_quantity"]) == Decimal("9600")
    assert r.json()["quality_snapshot"]["outcome"] == "conditionally_accepted"


# --- Authorization and tenant isolation -------------------------------------


def test_receipt_authorization_tenant_isolation_and_spoofing(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    reader = _client(db_settings, seed["reader"])
    poster = _client(db_settings, seed["poster"])
    other_admin = _client(db_settings, seed["other_admin"])
    contract_id, po_id, po_line_id = _create_contract_po(seed)
    parameter_id, spec_id = _create_spec(admin, seed, contract_id=contract_id)
    delivery = _finalized_inspection(
        admin,
        seed,
        vehicle="PR-30",
        parameter_id=parameter_id,
        spec_id=spec_id,
        contract_id=contract_id,
        po_id=po_id,
        po_line_id=po_line_id,
    )
    created = _create_receipt(admin, seed, delivery["inspection_id"])
    assert created.status_code == 201, created.text
    receipt_id = created.json()["id"]
    assert (
        reader.get(
            f"/api/v1/procurement/purchase-receipts/{receipt_id}", params=_params(seed)
        ).status_code
        == 200
    )
    assert (
        reader.post(
            "/api/v1/procurement/purchase-receipts",
            params=_params(seed),
            json={
                "quality_inspection_id": str(delivery["inspection_id"]),
                "warehouse_id": str(seed["warehouse_id"]),
                "location_id": str(seed["location_id"]),
            },
        ).status_code
        == 403
    )
    assert (
        reader.patch(
            f"/api/v1/procurement/purchase-receipts/{receipt_id}",
            params=_params(seed),
            json={"notes": "no"},
        ).status_code
        == 403
    )
    assert (
        reader.post(
            f"/api/v1/procurement/purchase-receipts/{receipt_id}/post",
            params=_params(seed),
            json={},
        ).status_code
        == 403
    )
    assert (
        reader.post(
            f"/api/v1/procurement/purchase-receipts/{receipt_id}/cancel",
            params=_params(seed),
            json={"reason": "no"},
        ).status_code
        == 403
    )
    assert (
        reader.post(
            f"/api/v1/procurement/purchase-receipts/{receipt_id}/reverse",
            params=_params(seed),
            json={"reason": "no"},
        ).status_code
        == 403
    )
    # Poster can post but cannot reverse or create.
    assert (
        poster.post(
            "/api/v1/procurement/purchase-receipts",
            params=_params(seed),
            json={
                "quality_inspection_id": str(delivery["inspection_id"]),
                "warehouse_id": str(seed["warehouse_id"]),
                "location_id": str(seed["location_id"]),
            },
        ).status_code
        == 403
    )
    posted = _post_receipt(poster, seed, receipt_id)
    assert posted.status_code == 200, posted.text
    assert (
        poster.post(
            f"/api/v1/procurement/purchase-receipts/{receipt_id}/reverse",
            params=_params(seed),
            json={"reason": "no permission"},
        ).status_code
        == 403
    )
    # Cross-tenant lookup is indistinguishable from missing (404).
    foreign_get = other_admin.get(
        f"/api/v1/procurement/purchase-receipts/{receipt_id}",
        params={"org_id": str(seed["other_org_id"])},
    )
    assert foreign_get.status_code == 404, foreign_get.text
    foreign_source = other_admin.post(
        "/api/v1/procurement/purchase-receipts",
        params={"org_id": str(seed["other_org_id"])},
        json={
            "quality_inspection_id": str(delivery["inspection_id"]),
            "warehouse_id": str(seed["other_org_warehouse_id"]),
            "location_id": str(seed["other_org_location_id"]),
        },
    )
    assert foreign_source.status_code == 404, foreign_source.text
    # Client cannot spoof protected fields.
    spoof = admin.post(
        "/api/v1/procurement/purchase-receipts",
        params=_params(seed),
        json={
            "quality_inspection_id": str(delivery["inspection_id"]),
            "warehouse_id": str(seed["warehouse_id"]),
            "location_id": str(seed["location_id"]),
            "physical_quantity": "1",
            "status": "posted",
            "organization_id": str(seed["other_org_id"]),
            "lot_id": str(seed["location_id"]),
            "posted_by_id": str(seed["other_admin_id"]),
            "created_by_id": str(seed["other_admin_id"]),
        },
    )
    assert spoof.status_code == 422, spoof.text
    for bad_quantity in ("0", "-1", "NaN"):
        bad = admin.post(
            "/api/v1/procurement/purchase-receipts",
            params=_params(seed),
            json={
                "quality_inspection_id": str(delivery["inspection_id"]),
                "warehouse_id": str(seed["warehouse_id"]),
                "location_id": str(seed["location_id"]),
                "physical_quantity": bad_quantity,
            },
        )
        assert bad.status_code == 422, bad.text
    # Cross-tenant list filtering: own org list never exposes foreign rows.
    other_list = other_admin.get(
        "/api/v1/procurement/purchase-receipts",
        params={"org_id": str(seed["other_org_id"])},
    )
    assert other_list.status_code == 200, other_list.text
    assert receipt_id not in {row["id"] for row in other_list.json()}


# --- DB immutability, triggers, and rollback --------------------------------


def test_database_immutability_append_only_and_receipt_guards(
    db_settings, db_engine, privileged_engine
) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    contract_id, po_id, po_line_id = _create_contract_po(seed)
    parameter_id, spec_id = _create_spec(admin, seed, contract_id=contract_id)
    delivery = _finalized_inspection(
        admin,
        seed,
        vehicle="PR-40",
        parameter_id=parameter_id,
        spec_id=spec_id,
        contract_id=contract_id,
        po_id=po_id,
        po_line_id=po_line_id,
    )
    draft = _create_receipt(admin, seed, delivery["inspection_id"]).json()
    posted = _post_receipt(admin, seed, UUID(draft["id"]))
    assert posted.status_code == 200, posted.text
    body = posted.json()

    def expect_rejected(sql: str, params: dict, *, engine=None) -> None:
        target = privileged_engine if engine is None else engine
        with pytest.raises(sa.exc.DBAPIError) as caught, target.begin() as conn:
            conn.execute(sa.text(sql), params)
        assert getattr(caught.value.orig, "sqlstate", None) in ("23514", "23505")

    expect_rejected(
        "UPDATE inventory.lot SET supplier_party_id = :s WHERE id = :id",
        {"s": seed["other_supplier_id"], "id": body["lot_id"]},
    )
    expect_rejected(
        "UPDATE inventory.stock_transaction SET source_document_number = 'X' WHERE id = :id",
        {"id": body["inventory_transaction_id"]},
    )
    expect_rejected(
        "UPDATE inventory.stock_movement SET quantity_delta = 1 WHERE id = :id",
        {"id": body["inventory_movement_id"]},
    )
    expect_rejected(
        "DELETE FROM inventory.stock_movement WHERE id = :id",
        {"id": body["inventory_movement_id"]},
    )
    expect_rejected(
        "UPDATE inventory.stock_balance SET location_id = :loc WHERE lot_id = :id",
        {"loc": seed["other_location_id"], "id": body["lot_id"]},
    )
    expect_rejected(
        "UPDATE procurement.purchase_receipt SET physical_quantity = 1 WHERE id = :id",
        {"id": body["id"]},
    )
    expect_rejected(
        "UPDATE procurement.purchase_receipt SET physical_quantity = 1 WHERE id = :id",
        {"id": body["id"]},
        engine=db_engine,
    )
    with pytest.raises(sa.exc.DBAPIError) as caught, db_engine.begin() as conn:
        conn.execute(
            sa.text("UPDATE inventory.lot SET supplier_party_id = :s WHERE id = :id"),
            {"s": seed["other_supplier_id"], "id": body["lot_id"]},
        )
    assert getattr(caught.value.orig, "sqlstate", None) == "42501"
    expect_rejected(
        "DELETE FROM procurement.purchase_receipt WHERE id = :id",
        {"id": body["id"]},
    )
    expect_rejected(
        "UPDATE procurement.purchase_receipt SET status = 'draft' WHERE id = :id",
        {"id": body["id"]},
    )
    # Duplicate lot code/origin is rejected by unique keys.
    with pytest.raises(sa.exc.DBAPIError) as caught, privileged_engine.begin() as conn:
        conn.execute(
            sa.text(
                "INSERT INTO inventory.lot "
                "(id, organization_id, branch_id, lot_code, product_id, "
                " product_variant_id, supplier_party_id, owner_party_id, "
                " custody_class, stage_code, condition_code, origin_module, "
                " origin_document_id, origin_document_number, created_by_id) "
                "SELECT :new_id, organization_id, branch_id, lot_code, product_id, "
                "       product_variant_id, supplier_party_id, owner_party_id, "
                "       custody_class, stage_code, condition_code, origin_module, "
                "       origin_document_id, origin_document_number, created_by_id "
                "FROM inventory.lot WHERE id = :id"
            ),
            {"new_id": uuid7(), "id": body["lot_id"]},
        )
    assert getattr(caught.value.orig, "sqlstate", None) == "23505"
    # Duplicate movement for the same receipt source/kind is rejected by unique key.
    with pytest.raises(sa.exc.DBAPIError) as caught, privileged_engine.begin() as conn:
        conn.execute(
            sa.text(
                "INSERT INTO inventory.stock_movement "
                "(id, organization_id, branch_id, transaction_id, sequence_no, "
                " movement_kind, location_id, product_id, lot_id, custody_class, "
                " stage_code, condition_code, quantity_delta, unit_code, "
                " source_module, source_document_id, source_line_no, "
                " source_document_number, posted_at, posted_by_id) "
                "SELECT :new_id, organization_id, branch_id, transaction_id, 2, "
                "       'receipt', location_id, product_id, lot_id, custody_class, "
                "       stage_code, condition_code, quantity_delta, unit_code, "
                "       source_module, source_document_id, source_line_no, "
                "       source_document_number, posted_at, posted_by_id "
                "FROM inventory.stock_movement WHERE id = :id"
            ),
            {"new_id": uuid7(), "id": body["inventory_movement_id"]},
        )
    assert getattr(caught.value.orig, "sqlstate", None) == "23505"


def test_receipt_posting_rolls_back_after_inventory_staging_failure(
    db_settings, db_engine, monkeypatch
) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    contract_id, po_id, po_line_id = _create_contract_po(seed)
    parameter_id, spec_id = _create_spec(admin, seed, contract_id=contract_id)
    delivery = _finalized_inspection(
        admin,
        seed,
        vehicle="PR-50",
        parameter_id=parameter_id,
        spec_id=spec_id,
        contract_id=contract_id,
        po_id=po_id,
        po_line_id=po_line_id,
    )
    draft = _create_receipt(admin, seed, delivery["inspection_id"]).json()
    receipt_id = UUID(draft["id"])
    original_audit = receipt_commands._audit_receipt

    def fail_on_post(*args, **kwargs):
        if kwargs.get("action") == "procurement.purchase_receipt.posted":
            raise RuntimeError("simulated post-audit failure")
        return original_audit(*args, **kwargs)

    monkeypatch.setattr(receipt_commands, "_audit_receipt", fail_on_post)
    session = seed["factory"]()
    try:
        with pytest.raises(RuntimeError, match="simulated post-audit failure"):
            receipt_commands.handle_post_receipt(
                session,
                seed["context"],
                receipt_id=receipt_id,
            )
        session.rollback()
    finally:
        session.close()
    session = seed["factory"]()
    try:
        receipt = session.get(PurchaseReceipt, receipt_id)
        assert receipt is not None
        assert receipt.status == "draft"
        assert receipt.lot_id is None
        assert (
            session.execute(
                select(func.count())
                .select_from(InventoryLot)
                .where(InventoryLot.organization_id == seed["org_id"])
            ).scalar_one()
            == 0
        )
        assert (
            session.execute(
                select(func.count())
                .select_from(StockMovement)
                .where(StockMovement.organization_id == seed["org_id"])
            ).scalar_one()
            == 0
        )
        assert (
            session.execute(
                select(func.count())
                .select_from(AuditEvent)
                .where(
                    AuditEvent.org_id == seed["org_id"],
                    AuditEvent.action == "procurement.purchase_receipt.posted",
                )
            ).scalar_one()
            == 0
        )
    finally:
        session.close()
    po_detail = admin.get(f"/api/v1/procurement/purchase-orders/{po_id}", params=_params(seed))
    assert po_detail.status_code == 200, po_detail.text
    assert Decimal(po_detail.json()["lines"][0]["received_quantity_kg"]) == Decimal("0")
    monkeypatch.setattr(receipt_commands, "_audit_receipt", original_audit)
    retry = _post_receipt(admin, seed, receipt_id)
    assert retry.status_code == 200, retry.text
    assert retry.json()["status"] == "posted"


def test_receipt_rejects_superseded_quality_and_allows_departed_gate(
    db_settings, db_engine
) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    contract_id, po_id, po_line_id = _create_contract_po(seed)
    parameter_id, spec_id = _create_spec(admin, seed, contract_id=contract_id)
    delivery = _finalized_inspection(
        admin,
        seed,
        vehicle="PR-60",
        parameter_id=parameter_id,
        spec_id=spec_id,
        contract_id=contract_id,
        po_id=po_id,
        po_line_id=po_line_id,
    )
    reinspect = admin.post(
        f"/api/v1/procurement/quality-inspections/{delivery['inspection_id']}/reinspect",
        params=_params(seed),
        json={"reason": "Replacement inspection"},
        headers={"Idempotency-Key": f"qr-{uuid7()}"},
    )
    assert reinspect.status_code == 201, reinspect.text
    old = _create_receipt(admin, seed, delivery["inspection_id"])
    assert old.status_code == 409, old.text
    assert "procurement.receipt_quality_not_eligible" in old.text
    replacement_id = reinspect.json()["id"]
    pending = _create_receipt(admin, seed, UUID(replacement_id))
    assert pending.status_code == 409, pending.text
    assert "procurement.receipt_quality_not_eligible" in pending.text

    # A departed gate after finalized weighing remains eligible.
    departed = _finalized_inspection(
        admin,
        seed,
        vehicle="PR-61",
        parameter_id=parameter_id,
        spec_id=spec_id,
        contract_id=contract_id,
        po_id=po_id,
        po_line_id=po_line_id,
    )
    depart = admin.post(
        f"/api/v1/procurement/gate-entries/{departed['gate_id']}/depart",
        params=_params(seed),
        json={},
        headers={"Idempotency-Key": f"dep-{uuid7()}"},
    )
    assert depart.status_code == 200, depart.text
    draft = _create_receipt(admin, seed, departed["inspection_id"])
    assert draft.status_code == 201, draft.text
    posted = _post_receipt(admin, seed, UUID(draft.json()["id"]))
    assert posted.status_code == 200, posted.text


def test_retired_policy_snapshot_and_multiple_receipts_per_commitment(
    db_settings, db_engine
) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    contract_id, po_id, po_line_id = _create_contract_po(seed, contracted="20000", ordered="20000")
    parameter_id, spec_id = _create_spec(admin, seed, contract_id=contract_id)
    first = _finalized_inspection(
        admin,
        seed,
        vehicle="PR-70",
        parameter_id=parameter_id,
        spec_id=spec_id,
        contract_id=contract_id,
        po_id=po_id,
        po_line_id=po_line_id,
    )
    second = _finalized_inspection(
        admin,
        seed,
        vehicle="PR-71",
        parameter_id=parameter_id,
        spec_id=spec_id,
        contract_id=contract_id,
        po_id=po_id,
        po_line_id=po_line_id,
        loaded="16000",
        empty="8000",
    )
    # Retire the pinned spec/policy after both inspections are finalized. The
    # historical evaluations remain valid for receiving and are not recalculated.
    spec_detail = admin.get(
        f"/api/v1/procurement/quality-specifications/{spec_id}", params=_params(seed)
    )
    assert spec_detail.status_code == 200, spec_detail.text
    policy_id = spec_detail.json()["requirements"][0]["deduction_policy_id"]
    r = admin.post(
        f"/api/v1/procurement/quality-specifications/{spec_id}/retire",
        params=_params(seed),
        json={"reason": "Historical policy retired"},
    )
    assert r.status_code == 200, r.text
    r = admin.post(
        f"/api/v1/procurement/quality-deduction-policies/{policy_id}/retire",
        params=_params(seed),
        json={"reason": "Historical policy retired"},
    )
    assert r.status_code == 200, r.text
    draft1 = _create_receipt(admin, seed, first["inspection_id"])
    assert draft1.status_code == 201, draft1.text
    assert Decimal(draft1.json()["quality_adjusted_quantity"]) == Decimal("9600")
    assert draft1.json()["quality_snapshot"]["specification_version"] == 1
    assert draft1.json()["quality_snapshot"]["deduction_lines"][0]["deduction_amount"] == (
        "400.000000000000"
    )
    post1 = _post_receipt(admin, seed, UUID(draft1.json()["id"]))
    assert post1.status_code == 200, post1.text

    draft2 = _create_receipt(admin, seed, second["inspection_id"])
    assert draft2.status_code == 201, draft2.text
    assert Decimal(draft2.json()["physical_quantity"]) == Decimal("8000")
    post2 = _post_receipt(admin, seed, UUID(draft2.json()["id"]))
    assert post2.status_code == 200, post2.text
    assert post2.json()["lot_id"] != post1.json()["lot_id"]
    detail = admin.get(f"/api/v1/procurement/purchase-orders/{po_id}", params=_params(seed))
    assert detail.status_code == 200, detail.text
    assert Decimal(detail.json()["lines"][0]["received_quantity_kg"]) == Decimal("18000")
    assert Decimal(detail.json()["lines"][0]["remaining_receivable_quantity_kg"]) == Decimal("2000")
    session = seed["factory"]()
    try:
        lots = (
            session.execute(
                select(InventoryLot).where(
                    InventoryLot.origin_document_id.in_(
                        (UUID(draft1.json()["id"]), UUID(draft2.json()["id"]))
                    )
                )
            )
            .scalars()
            .all()
        )
        assert len(lots) == 2
        assert len({lot.lot_code for lot in lots}) == 2
    finally:
        session.close()


def test_reversal_blocked_when_inventory_is_reserved(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    contract_id, po_id, po_line_id = _create_contract_po(seed)
    parameter_id, spec_id = _create_spec(admin, seed, contract_id=contract_id)
    delivery = _finalized_inspection(
        admin,
        seed,
        vehicle="PR-80",
        parameter_id=parameter_id,
        spec_id=spec_id,
        contract_id=contract_id,
        po_id=po_id,
        po_line_id=po_line_id,
    )
    draft = _create_receipt(admin, seed, delivery["inspection_id"]).json()
    posted = _post_receipt(admin, seed, UUID(draft["id"]))
    assert posted.status_code == 200, posted.text
    receipt_id = posted.json()["id"]
    session = seed["factory"]()
    try:
        balance = session.execute(
            select(StockBalance).where(StockBalance.lot_id == UUID(posted.json()["lot_id"]))
        ).scalar_one()
        balance.reserved_qty = Decimal("10000")
        session.commit()
    finally:
        session.close()
    blocked = admin.post(
        f"/api/v1/procurement/purchase-receipts/{receipt_id}/reverse",
        params=_params(seed),
        json={"reason": "Cannot reverse reserved stock"},
        headers={"Idempotency-Key": f"rev-{uuid7()}"},
    )
    assert blocked.status_code == 409, blocked.text
    assert "procurement.receipt_reversal_not_allowed" in blocked.text
    session = seed["factory"]()
    try:
        receipt = session.get(PurchaseReceipt, UUID(receipt_id))
        assert receipt.status == "posted"
        assert receipt.reversed_at is None
        balance = session.execute(
            select(StockBalance).where(StockBalance.lot_id == UUID(posted.json()["lot_id"]))
        ).scalar_one()
        assert Decimal(balance.on_hand_qty) == Decimal("10000")
        assert Decimal(balance.reserved_qty) == Decimal("10000")
        movements = (
            session.execute(
                select(StockMovement).where(StockMovement.source_document_id == UUID(receipt_id))
            )
            .scalars()
            .all()
        )
        assert len(movements) == 1
    finally:
        session.close()


def test_create_and_reverse_failure_boundaries_roll_back(
    db_settings, db_engine, monkeypatch
) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    contract_id, po_id, po_line_id = _create_contract_po(seed)
    parameter_id, spec_id = _create_spec(admin, seed, contract_id=contract_id)
    delivery = _finalized_inspection(
        admin,
        seed,
        vehicle="PR-90",
        parameter_id=parameter_id,
        spec_id=spec_id,
        contract_id=contract_id,
        po_id=po_id,
        po_line_id=po_line_id,
    )
    original_audit = receipt_commands._audit_receipt

    def fail_on_created(*args, **kwargs):
        if kwargs.get("action") == "procurement.purchase_receipt.created":
            raise RuntimeError("simulated create-audit failure")
        return original_audit(*args, **kwargs)

    monkeypatch.setattr(receipt_commands, "_audit_receipt", fail_on_created)
    session = seed["factory"]()
    try:
        with pytest.raises(RuntimeError, match="simulated create-audit failure"):
            receipt_commands.handle_create_receipt(
                session,
                seed["context"],
                quality_inspection_id=delivery["inspection_id"],
                warehouse_id=seed["warehouse_id"],
                location_id=seed["location_id"],
                idempotency_key=f"create-fail-{uuid7()}",
            )
        session.rollback()
    finally:
        session.close()
    session = seed["factory"]()
    try:
        assert (
            session.execute(
                select(func.count())
                .select_from(PurchaseReceipt)
                .where(PurchaseReceipt.quality_inspection_id == delivery["inspection_id"])
            ).scalar_one()
            == 0
        )
    finally:
        session.close()
    monkeypatch.setattr(receipt_commands, "_audit_receipt", original_audit)

    draft = _create_receipt(admin, seed, delivery["inspection_id"])
    assert draft.status_code == 201, draft.text
    receipt_id = UUID(draft.json()["id"])
    posted = _post_receipt(admin, seed, receipt_id)
    assert posted.status_code == 200, posted.text

    def fail_on_reversed(*args, **kwargs):
        if kwargs.get("action") == "procurement.purchase_receipt.reversed":
            raise RuntimeError("simulated reverse-audit failure")
        return original_audit(*args, **kwargs)

    monkeypatch.setattr(receipt_commands, "_audit_receipt", fail_on_reversed)
    session = seed["factory"]()
    try:
        with pytest.raises(RuntimeError, match="simulated reverse-audit failure"):
            receipt_commands.handle_reverse_receipt(
                session,
                seed["context"],
                receipt_id=receipt_id,
                reason="Failure boundary",
                idempotency_key=f"rev-fail-{uuid7()}",
            )
        session.rollback()
    finally:
        session.close()
    session = seed["factory"]()
    try:
        receipt = session.get(PurchaseReceipt, receipt_id)
        assert receipt.status == "posted"
        assert receipt.reversed_at is None
        balance = session.execute(
            select(StockBalance).where(StockBalance.lot_id == receipt.lot_id)
        ).scalar_one()
        assert Decimal(balance.on_hand_qty) == Decimal("10000")
        movements = (
            session.execute(
                select(StockMovement).where(StockMovement.source_document_id == receipt_id)
            )
            .scalars()
            .all()
        )
        assert len(movements) == 1
        reversal_txns = (
            session.execute(
                select(StockTransaction).where(
                    StockTransaction.source_document_id == receipt_id,
                    StockTransaction.transaction_type == "purchase_receipt_reversal",
                )
            )
            .scalars()
            .all()
        )
        assert reversal_txns == []
    finally:
        session.close()
    monkeypatch.setattr(receipt_commands, "_audit_receipt", original_audit)
    retry = admin.post(
        f"/api/v1/procurement/purchase-receipts/{receipt_id}/reverse",
        params=_params(seed),
        json={"reason": "Recovered reversal"},
        headers={"Idempotency-Key": f"rev-ok-{uuid7()}"},
    )
    assert retry.status_code == 200, retry.text


def test_post_revalidates_draft_eligibility_after_upstream_changes(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    contract_id, po_id, po_line_id = _create_contract_po(seed)
    parameter_id, spec_id = _create_spec(admin, seed, contract_id=contract_id)
    delivery = _finalized_inspection(
        admin,
        seed,
        vehicle="PR-95",
        parameter_id=parameter_id,
        spec_id=spec_id,
        contract_id=contract_id,
        po_id=po_id,
        po_line_id=po_line_id,
    )
    draft = _create_receipt(admin, seed, delivery["inspection_id"])
    assert draft.status_code == 201, draft.text
    receipt_id = draft.json()["id"]
    session = seed["factory"]()
    try:
        purchase_orders.handle_cancel_purchase_order(
            session, seed["context"], po_id=po_id, reason="Cancelled after draft"
        )
    finally:
        session.close()
    blocked = _post_receipt(admin, seed, UUID(receipt_id))
    assert blocked.status_code == 409, blocked.text
    assert "procurement.receipt_commitment_not_eligible" in blocked.text
    session = seed["factory"]()
    try:
        receipt = session.get(PurchaseReceipt, UUID(receipt_id))
        assert receipt.status == "draft"
        assert receipt.lot_id is None
        assert (
            session.execute(
                select(func.count())
                .select_from(StockMovement)
                .where(StockMovement.source_document_id == UUID(receipt_id))
            ).scalar_one()
            == 0
        )
    finally:
        session.close()

    contract_id2, po_id2, po_line_id2 = _create_contract_po(seed, contracted="5000", ordered="5000")
    parameter_id2, spec_id2 = _create_spec(admin, seed, contract_id=contract_id2, suffix="2")
    delivery2 = _finalized_inspection(
        admin,
        seed,
        vehicle="PR-96",
        parameter_id=parameter_id2,
        spec_id=spec_id2,
        contract_id=contract_id2,
        po_id=po_id2,
        po_line_id=po_line_id2,
        loaded="9000",
        empty="8000",
    )
    draft2 = _create_receipt(admin, seed, delivery2["inspection_id"])
    assert draft2.status_code == 201, draft2.text
    void = admin.post(
        f"/api/v1/procurement/tickets/{delivery2['ticket_id']}/void",
        params=_params(seed),
        json={"reason": "Voided after draft"},
        headers={"Idempotency-Key": f"vt-{uuid7()}"},
    )
    assert void.status_code == 200, void.text
    blocked2 = _post_receipt(admin, seed, UUID(draft2.json()["id"]))
    assert blocked2.status_code == 409, blocked2.text
    assert (
        "procurement.ticket_not_eligible" in blocked2.text
        or "procurement.receipt_quality_not_eligible" in blocked2.text
    )


def test_gate_level_active_receipt_guard_blocks_replacement_double_receiving(
    db_settings, db_engine
) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    contract_id, po_id, po_line_id = _create_contract_po(seed)
    parameter_id, spec_id = _create_spec(admin, seed, contract_id=contract_id)
    delivery = _finalized_inspection(
        admin,
        seed,
        vehicle="PR-GATE-1",
        parameter_id=parameter_id,
        spec_id=spec_id,
        contract_id=contract_id,
        po_id=po_id,
        po_line_id=po_line_id,
    )
    draft = _create_receipt(admin, seed, delivery["inspection_id"])
    assert draft.status_code == 201, draft.text
    receipt_id = UUID(draft.json()["id"])
    posted = _post_receipt(admin, seed, receipt_id)
    assert posted.status_code == 200, posted.text
    void = admin.post(
        f"/api/v1/procurement/tickets/{delivery['ticket_id']}/void",
        params=_params(seed),
        json={"reason": "Ticket voided after receipt"},
        headers={"Idempotency-Key": f"vt-{uuid7()}"},
    )
    assert void.status_code == 200, void.text
    replacement = admin.post(
        "/api/v1/procurement/tickets",
        params=_params(seed),
        json={
            "gate_entry_id": str(delivery["gate_id"]),
            "station_id": str(seed["station_id"]),
            "replaces_ticket_id": str(delivery["ticket_id"]),
        },
        headers={"Idempotency-Key": f"wt-{uuid7()}"},
    )
    assert replacement.status_code == 201, replacement.text
    ticket2 = UUID(replacement.json()["id"])
    for role, weight in (("loaded", "18000"), ("empty", "8000")):
        r = admin.post(
            f"/api/v1/procurement/tickets/{ticket2}/measurements",
            params=_params(seed),
            json={
                "measurement_role": role,
                "weight_value": weight,
                "unit_id": str(seed["kg_id"]),
                "measured_at": datetime.now(UTC).isoformat(),
            },
            headers={"Idempotency-Key": f"m-{uuid7()}"},
        )
        assert r.status_code == 201, r.text
    r = admin.post(
        f"/api/v1/procurement/tickets/{ticket2}/finalize",
        params=_params(seed),
        json={},
        headers={"Idempotency-Key": f"fin-{uuid7()}"},
    )
    assert r.status_code == 200, r.text
    insp = admin.post(
        "/api/v1/procurement/quality-inspections",
        params=_params(seed),
        json={"weighbridge_ticket_id": str(ticket2), "specification_id": str(spec_id)},
        headers={"Idempotency-Key": f"qi-{uuid7()}"},
    )
    assert insp.status_code == 201, insp.text
    inspection2 = UUID(insp.json()["id"])
    sample = admin.post(
        f"/api/v1/procurement/quality-inspections/{inspection2}/samples",
        params=_params(seed),
        json={},
        headers={"Idempotency-Key": f"qs-{uuid7()}"},
    )
    assert sample.status_code == 201, sample.text
    obs = admin.post(
        f"/api/v1/procurement/quality-inspections/{inspection2}/observations",
        params=_params(seed),
        json={
            "sample_id": sample.json()["id"],
            "parameter_id": str(parameter_id),
            "value": "18",
        },
        headers={"Idempotency-Key": f"qo-{uuid7()}"},
    )
    assert obs.status_code == 201, obs.text
    ev = admin.post(
        f"/api/v1/procurement/quality-inspections/{inspection2}/evaluate",
        params=_params(seed),
        json={},
        headers={"Idempotency-Key": f"qe-{uuid7()}"},
    )
    assert ev.status_code == 201, ev.text
    fin = admin.post(
        f"/api/v1/procurement/quality-inspections/{inspection2}/finalize",
        params=_params(seed),
        json={"outcome": "accepted"},
        headers={"Idempotency-Key": f"qd-{uuid7()}"},
    )
    assert fin.status_code == 201, fin.text
    blocked = _create_receipt(admin, seed, inspection2)
    assert blocked.status_code == 409, blocked.text
    assert "procurement.receipt_duplicate" in blocked.text
    # Reversing the original receipt releases the gate for a corrected receipt.
    rev = admin.post(
        f"/api/v1/procurement/purchase-receipts/{receipt_id}/reverse",
        params=_params(seed),
        json={"reason": "Allow replacement receipt"},
        headers={"Idempotency-Key": f"rev-{uuid7()}"},
    )
    assert rev.status_code == 200, rev.text
    allowed = _create_receipt(admin, seed, inspection2)
    assert allowed.status_code == 201, allowed.text


def test_receipt_revalidates_gate_expected_product_against_inspection(
    db_settings, db_engine
) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    contract_id, po_id, po_line_id = _create_contract_po(seed)
    parameter_id, spec_id = _create_spec(admin, seed, contract_id=contract_id)
    delivery = _finalized_inspection(
        admin,
        seed,
        vehicle="PR-17",
        parameter_id=parameter_id,
        spec_id=spec_id,
        contract_id=contract_id,
        po_id=po_id,
        po_line_id=po_line_id,
    )
    from pyrb.modules.procurement.infrastructure.weighbridge_models import GateEntry

    session = seed["factory"]()
    try:
        gate = session.get(GateEntry, delivery["gate_id"])
        gate.expected_product_id = seed["other_product_id"]
        session.commit()
    finally:
        session.close()
    r = _create_receipt(admin, seed, delivery["inspection_id"])
    assert r.status_code == 409, r.text
    assert "procurement.receipt_source_not_eligible" in r.text


def test_draft_receipt_date_update_revalidates_contract_window(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    contract_id, po_id, po_line_id = _create_contract_po(seed)
    parameter_id, spec_id = _create_spec(admin, seed, contract_id=contract_id)
    delivery = _finalized_inspection(
        admin,
        seed,
        vehicle="PR-18",
        parameter_id=parameter_id,
        spec_id=spec_id,
        contract_id=contract_id,
        po_id=po_id,
        po_line_id=po_line_id,
    )
    draft = _create_receipt(admin, seed, delivery["inspection_id"])
    assert draft.status_code == 201, draft.text
    receipt_id = draft.json()["id"]
    outside = (_today() - timedelta(days=31)).isoformat()
    rejected = admin.patch(
        f"/api/v1/procurement/purchase-receipts/{receipt_id}",
        params=_params(seed),
        json={"receipt_date": outside},
    )
    assert rejected.status_code == 409, rejected.text
    assert "procurement.receipt_commitment_not_eligible" in rejected.text
    valid = admin.patch(
        f"/api/v1/procurement/purchase-receipts/{receipt_id}",
        params=_params(seed),
        json={"receipt_date": (_today() - timedelta(days=1)).isoformat()},
    )
    assert valid.status_code == 200, valid.text


def test_database_destination_branch_and_owner_custody_guards(
    db_settings, db_engine, privileged_engine
) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    contract_id, po_id, po_line_id = _create_contract_po(seed)
    parameter_id, spec_id = _create_spec(admin, seed, contract_id=contract_id)
    delivery = _finalized_inspection(
        admin,
        seed,
        vehicle="PR-DBGUARD",
        parameter_id=parameter_id,
        spec_id=spec_id,
        contract_id=contract_id,
        po_id=po_id,
        po_line_id=po_line_id,
    )
    draft = _create_receipt(admin, seed, delivery["inspection_id"]).json()
    receipt_id = draft["id"]
    with pytest.raises(sa.exc.DBAPIError) as caught, privileged_engine.begin() as conn:
        conn.execute(
            sa.text("UPDATE procurement.purchase_receipt SET location_id = :loc WHERE id = :id"),
            {"loc": seed["other_location_id"], "id": receipt_id},
        )
    assert getattr(caught.value.orig, "sqlstate", None) == "23514"
    posted = _post_receipt(admin, seed, UUID(receipt_id))
    assert posted.status_code == 200, posted.text
    body = posted.json()
    # Movement branch must match the location's warehouse branch.
    with pytest.raises(sa.exc.DBAPIError) as caught, privileged_engine.begin() as conn:
        conn.execute(
            sa.text(
                "INSERT INTO inventory.stock_movement "
                "(id, organization_id, branch_id, transaction_id, sequence_no, "
                " movement_kind, location_id, product_id, product_variant_id, "
                " lot_id, owner_party_id, custody_class, stage_code, "
                " condition_code, quantity_delta, unit_code, source_module, "
                " source_document_id, source_line_no, source_document_number, "
                " posted_at, posted_by_id) "
                "SELECT :new_id, organization_id, :branch, transaction_id, 2, "
                "       'receipt', location_id, product_id, product_variant_id, "
                "       lot_id, owner_party_id, custody_class, stage_code, "
                "       condition_code, quantity_delta, unit_code, source_module, "
                "       :doc, 1, source_document_number, posted_at, posted_by_id "
                "FROM inventory.stock_movement WHERE id = :id"
            ),
            {
                "new_id": uuid7(),
                "branch": seed["other_branch_id"],
                "doc": uuid7(),
                "id": body["inventory_movement_id"],
            },
        )
    assert getattr(caught.value.orig, "sqlstate", None) == "23514"
    # Owned custody cannot carry an owner party.
    with pytest.raises(sa.exc.DBAPIError) as caught, privileged_engine.begin() as conn:
        conn.execute(
            sa.text(
                "INSERT INTO inventory.stock_movement "
                "(id, organization_id, branch_id, transaction_id, sequence_no, "
                " movement_kind, location_id, product_id, product_variant_id, "
                " lot_id, owner_party_id, custody_class, stage_code, "
                " condition_code, quantity_delta, unit_code, source_module, "
                " source_document_id, source_line_no, source_document_number, "
                " posted_at, posted_by_id) "
                "SELECT :new_id, organization_id, branch_id, transaction_id, 2, "
                "       'receipt', location_id, product_id, product_variant_id, "
                "       lot_id, :owner, custody_class, stage_code, "
                "       condition_code, quantity_delta, unit_code, source_module, "
                "       :doc, 1, source_document_number, posted_at, posted_by_id "
                "FROM inventory.stock_movement WHERE id = :id"
            ),
            {
                "new_id": uuid7(),
                "owner": seed["supplier_id"],
                "doc": uuid7(),
                "id": body["inventory_movement_id"],
            },
        )
    assert getattr(caught.value.orig, "sqlstate", None) == "23514"


def test_receipt_detail_exposes_lot_movement_trace_and_reverse_filters(
    db_settings, db_engine
) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    contract_id, po_id, po_line_id = _create_contract_po(seed)
    parameter_id, spec_id = _create_spec(admin, seed, contract_id=contract_id)
    delivery = _finalized_inspection(
        admin,
        seed,
        vehicle="PR-TRACE",
        parameter_id=parameter_id,
        spec_id=spec_id,
        contract_id=contract_id,
        po_id=po_id,
        po_line_id=po_line_id,
    )
    draft = _create_receipt(admin, seed, delivery["inspection_id"]).json()
    receipt_id = draft["id"]
    posted = _post_receipt(admin, seed, UUID(receipt_id))
    assert posted.status_code == 200, posted.text
    body = posted.json()
    detail = admin.get(f"/api/v1/procurement/purchase-receipts/{receipt_id}", params=_params(seed))
    assert detail.status_code == 200, detail.text
    detail_body = detail.json()
    assert detail_body["lot_code"] == f"LOT-{draft['receipt_number']}"
    movements = detail_body["inventory_movements"]
    assert len(movements) == 1
    assert movements[0]["movement_kind"] == "receipt"
    assert Decimal(movements[0]["quantity_delta"]) == Decimal("10000")
    assert movements[0]["source_document_id"] == receipt_id
    by_lot = admin.get(
        "/api/v1/procurement/purchase-receipts",
        params={**_params(seed), "lot_id": body["lot_id"]},
    )
    assert by_lot.status_code == 200, by_lot.text
    assert [row["id"] for row in by_lot.json()] == [receipt_id]
    by_movement = admin.get(
        "/api/v1/procurement/purchase-receipts",
        params={
            **_params(seed),
            "inventory_movement_id": body["inventory_movement_id"],
        },
    )
    assert by_movement.status_code == 200, by_movement.text
    assert [row["id"] for row in by_movement.json()] == [receipt_id]
    rev = admin.post(
        f"/api/v1/procurement/purchase-receipts/{receipt_id}/reverse",
        params=_params(seed),
        json={"reason": "Trace reversal"},
        headers={"Idempotency-Key": f"rev-{uuid7()}"},
    )
    assert rev.status_code == 200, rev.text
    rev_body = rev.json()
    detail2 = admin.get(f"/api/v1/procurement/purchase-receipts/{receipt_id}", params=_params(seed))
    assert detail2.status_code == 200, detail2.text
    movements2 = detail2.json()["inventory_movements"]
    assert len(movements2) == 2
    assert {m["movement_kind"] for m in movements2} == {"receipt", "reversal"}
    by_reversal = admin.get(
        "/api/v1/procurement/purchase-receipts",
        params={
            **_params(seed),
            "inventory_movement_id": rev_body["reversal_movement_id"],
        },
    )
    assert by_reversal.status_code == 200, by_reversal.text
    assert [row["id"] for row in by_reversal.json()] == [receipt_id]


def test_commitment_cancellation_blocked_while_posted_receipts_exist(
    db_settings, db_engine
) -> None:
    from pyrb.modules.procurement.domain.errors import (
        ContractInUseByReceiptsError,
        PurchaseOrderInUseError,
    )

    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    contract_id, po_id, po_line_id = _create_contract_po(seed)
    parameter_id, spec_id = _create_spec(admin, seed, contract_id=contract_id)
    delivery = _finalized_inspection(
        admin,
        seed,
        vehicle="PR-CANCEL-GUARD",
        parameter_id=parameter_id,
        spec_id=spec_id,
        contract_id=contract_id,
        po_id=po_id,
        po_line_id=po_line_id,
    )
    draft = _create_receipt(admin, seed, delivery["inspection_id"]).json()
    receipt_id = UUID(draft["id"])
    posted = _post_receipt(admin, seed, receipt_id)
    assert posted.status_code == 200, posted.text
    session = seed["factory"]()
    try:
        with pytest.raises(PurchaseOrderInUseError):
            purchase_orders.handle_cancel_purchase_order(
                session, seed["context"], po_id=po_id, reason="Blocked"
            )
        session.rollback()
    finally:
        session.close()
    rev = admin.post(
        f"/api/v1/procurement/purchase-receipts/{receipt_id}/reverse",
        params=_params(seed),
        json={"reason": "Allow commitment cancellation"},
        headers={"Idempotency-Key": f"rev-{uuid7()}"},
    )
    assert rev.status_code == 200, rev.text
    session = seed["factory"]()
    try:
        cancelled = purchase_orders.handle_cancel_purchase_order(
            session, seed["context"], po_id=po_id, reason="Reversed"
        )
        assert cancelled.status == "cancelled"
    finally:
        session.close()

    # Contract-only receipt also blocks contract cancellation until reversed.
    contract2, _po2, _line2 = _create_contract_po(seed, create_po=False)
    parameter2, spec2 = _create_spec(admin, seed, contract_id=contract2, suffix="2")
    delivery2 = _finalized_inspection(
        admin,
        seed,
        vehicle="PR-CANCEL-GUARD-2",
        parameter_id=parameter2,
        spec_id=spec2,
        contract_id=contract2,
        loaded="16000",
        empty="8000",
    )
    draft2 = _create_receipt(admin, seed, delivery2["inspection_id"]).json()
    post2 = _post_receipt(admin, seed, UUID(draft2["id"]))
    assert post2.status_code == 200, post2.text
    session = seed["factory"]()
    try:
        with pytest.raises(ContractInUseByReceiptsError):
            contracts.handle_cancel_contract(
                session, seed["context"], contract_id=contract2, reason="Blocked"
            )
        session.rollback()
    finally:
        session.close()
    rev2 = admin.post(
        f"/api/v1/procurement/purchase-receipts/{draft2['id']}/reverse",
        params=_params(seed),
        json={"reason": "Allow contract cancellation"},
        headers={"Idempotency-Key": f"rev-{uuid7()}"},
    )
    assert rev2.status_code == 200, rev2.text
    session = seed["factory"]()
    try:
        cancelled_contract = contracts.handle_cancel_contract(
            session, seed["context"], contract_id=contract2, reason="Reversed"
        )
        assert cancelled_contract.status == "cancelled"
    finally:
        session.close()


def test_posted_receipt_exposes_later_source_invalidation_without_rewrite(
    db_settings, db_engine
) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    contract_id, po_id, po_line_id = _create_contract_po(seed)
    parameter_id, spec_id = _create_spec(admin, seed, contract_id=contract_id)
    delivery = _finalized_inspection(
        admin,
        seed,
        vehicle="PR-INVALIDATION",
        parameter_id=parameter_id,
        spec_id=spec_id,
        contract_id=contract_id,
        po_id=po_id,
        po_line_id=po_line_id,
    )
    draft = _create_receipt(admin, seed, delivery["inspection_id"]).json()
    receipt_id = draft["id"]
    posted = _post_receipt(admin, seed, UUID(receipt_id))
    assert posted.status_code == 200, posted.text
    detail = admin.get(f"/api/v1/procurement/purchase-receipts/{receipt_id}", params=_params(seed))
    assert detail.status_code == 200, detail.text
    assert detail.json()["source_evidence_valid"] is True
    assert detail.json()["source_ticket_status"] == "finalized"
    assert detail.json()["quality_decision_authoritative"] is True
    void = admin.post(
        f"/api/v1/procurement/tickets/{delivery['ticket_id']}/void",
        params=_params(seed),
        json={"reason": "Void after receipt posting"},
        headers={"Idempotency-Key": f"vt-{uuid7()}"},
    )
    assert void.status_code == 200, void.text
    detail2 = admin.get(f"/api/v1/procurement/purchase-receipts/{receipt_id}", params=_params(seed))
    assert detail2.status_code == 200, detail2.text
    body = detail2.json()
    assert body["status"] == "posted"
    assert body["source_evidence_valid"] is False
    assert body["source_ticket_status"] == "voided"
    assert body["quality_decision_authoritative"] is False
    assert len(body["inventory_movements"]) == 1


def test_inventory_balance_verification_and_rebuild_from_ledger(db_settings, db_engine) -> None:
    from pyrb.modules.inventory import rebuild_stock_balances, verify_stock_balances

    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    contract_id, po_id, po_line_id = _create_contract_po(seed)
    parameter_id, spec_id = _create_spec(admin, seed, contract_id=contract_id)
    delivery = _finalized_inspection(
        admin,
        seed,
        vehicle="PR-RECON",
        parameter_id=parameter_id,
        spec_id=spec_id,
        contract_id=contract_id,
        po_id=po_id,
        po_line_id=po_line_id,
    )
    draft = _create_receipt(admin, seed, delivery["inspection_id"]).json()
    posted = _post_receipt(admin, seed, UUID(draft["id"]))
    assert posted.status_code == 200, posted.text
    session = seed["factory"]()
    try:
        assert verify_stock_balances(session, seed["org_id"]) == []
        balance = session.execute(
            select(StockBalance).where(StockBalance.lot_id == UUID(posted.json()["lot_id"]))
        ).scalar_one()
        balance.on_hand_qty = Decimal("9999")
        session.commit()
    finally:
        session.close()
    session = seed["factory"]()
    try:
        drifts = verify_stock_balances(session, seed["org_id"])
        assert len(drifts) == 1
        assert drifts[0].expected_on_hand_qty == Decimal("10000")
        assert drifts[0].actual_on_hand_qty == Decimal("9999")
        assert rebuild_stock_balances(session, seed["org_id"]) == 1
        session.commit()
    finally:
        session.close()
    session = seed["factory"]()
    try:
        assert verify_stock_balances(session, seed["org_id"]) == []
        balance = session.execute(
            select(StockBalance).where(StockBalance.lot_id == UUID(posted.json()["lot_id"]))
        ).scalar_one()
        assert Decimal(balance.on_hand_qty) == Decimal("10000")
    finally:
        session.close()


def test_receipt_rejects_pending_review_invalid_gate_and_incomplete_ticket(
    db_settings, db_engine
) -> None:
    from pyrb.modules.procurement.infrastructure.weighbridge_models import (
        GateEntry,
        WeighbridgeTicket,
    )

    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    contract_id, po_id, po_line_id = _create_contract_po(seed)
    parameter_id, spec_id = _create_spec(admin, seed, contract_id=contract_id)
    pending_review = _finalized_inspection(
        admin,
        seed,
        vehicle="PR-REVIEW",
        parameter_id=parameter_id,
        spec_id=spec_id,
        contract_id=contract_id,
        po_id=po_id,
        po_line_id=po_line_id,
        finalize=False,
    )
    submit = admin.post(
        f"/api/v1/procurement/quality-inspections/{pending_review['inspection_id']}/submit-review",
        params=_params(seed),
        json={},
        headers={"Idempotency-Key": f"qsr-{uuid7()}"},
    )
    assert submit.status_code == 200, submit.text
    r = _create_receipt(admin, seed, pending_review["inspection_id"])
    assert r.status_code == 409, r.text
    assert "procurement.receipt_quality_not_eligible" in r.text

    invalid_gate = _finalized_inspection(
        admin,
        seed,
        vehicle="PR-BADGATE",
        parameter_id=parameter_id,
        spec_id=spec_id,
        contract_id=contract_id,
        po_id=po_id,
        po_line_id=po_line_id,
    )
    session = seed["factory"]()
    try:
        gate = session.get(GateEntry, invalid_gate["gate_id"])
        gate.status = "registered"
        session.commit()
    finally:
        session.close()
    r = _create_receipt(admin, seed, invalid_gate["inspection_id"])
    assert r.status_code == 409, r.text
    assert "procurement.receipt_source_not_eligible" in r.text

    incomplete_ticket = _finalized_inspection(
        admin,
        seed,
        vehicle="PR-BADTICKET",
        parameter_id=parameter_id,
        spec_id=spec_id,
        contract_id=contract_id,
        po_id=po_id,
        po_line_id=po_line_id,
    )
    session = seed["factory"]()
    try:
        ticket = session.get(WeighbridgeTicket, incomplete_ticket["ticket_id"])
        ticket.status = "ready_for_finalization"
        session.commit()
    finally:
        session.close()
    r = _create_receipt(admin, seed, incomplete_ticket["inspection_id"])
    assert r.status_code == 409, r.text
    assert "procurement.ticket_not_eligible" in r.text


def test_receipt_rejects_inactive_warehouse(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    contract_id, po_id, po_line_id = _create_contract_po(seed)
    parameter_id, spec_id = _create_spec(admin, seed, contract_id=contract_id)
    delivery = _finalized_inspection(
        admin,
        seed,
        vehicle="PR-INACTIVE-WH",
        parameter_id=parameter_id,
        spec_id=spec_id,
        contract_id=contract_id,
        po_id=po_id,
        po_line_id=po_line_id,
    )
    session = seed["factory"]()
    try:
        inactive_wh = Warehouse(
            id=uuid7(),
            organization_id=seed["org_id"],
            branch_id=seed["branch_id"],
            code=_uniq("WHOFF"),
            name="Inactive Warehouse",
            status="inactive",
        )
        session.add(inactive_wh)
        session.commit()
        inactive_id = inactive_wh.id
    finally:
        session.close()
    r = _create_receipt(admin, seed, delivery["inspection_id"], warehouse_id=inactive_id)
    assert r.status_code == 422, r.text
    assert "procurement.receipt_warehouse_invalid" in r.text


def test_receipt_idempotency_conflicts_for_post_cancel_and_reverse(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    contract_id, po_id, po_line_id = _create_contract_po(seed)
    parameter_id, spec_id = _create_spec(admin, seed, contract_id=contract_id)
    delivery = _finalized_inspection(
        admin,
        seed,
        vehicle="PR-IDEM-CONFLICT",
        parameter_id=parameter_id,
        spec_id=spec_id,
        contract_id=contract_id,
        po_id=po_id,
        po_line_id=po_line_id,
    )
    first = _create_receipt(admin, seed, delivery["inspection_id"]).json()
    cancel_key = f"cancel-{uuid7()}"
    cancel = admin.post(
        f"/api/v1/procurement/purchase-receipts/{first['id']}/cancel",
        params=_params(seed),
        json={"reason": "First cancel"},
        headers={"Idempotency-Key": cancel_key},
    )
    assert cancel.status_code == 200, cancel.text
    cancel_conflict = admin.post(
        f"/api/v1/procurement/purchase-receipts/{first['id']}/cancel",
        params=_params(seed),
        json={"reason": "Different cancel"},
        headers={"Idempotency-Key": cancel_key},
    )
    assert cancel_conflict.status_code == 409, cancel_conflict.text
    assert "procurement.idempotency_conflict" in cancel_conflict.text
    second = _create_receipt(admin, seed, delivery["inspection_id"]).json()
    post_key = f"post-{uuid7()}"
    post = _post_receipt(admin, seed, UUID(second["id"]), key=post_key)
    assert post.status_code == 200, post.text
    post_conflict = admin.post(
        f"/api/v1/procurement/purchase-receipts/{second['id']}/post",
        params={**_params(seed), "expected_version": 999},
        json={},
        headers={"Idempotency-Key": post_key},
    )
    assert post_conflict.status_code == 409, post_conflict.text
    assert "procurement.idempotency_conflict" in post_conflict.text
    reverse_key = f"reverse-{uuid7()}"
    rev = admin.post(
        f"/api/v1/procurement/purchase-receipts/{second['id']}/reverse",
        params=_params(seed),
        json={"reason": "First reverse"},
        headers={"Idempotency-Key": reverse_key},
    )
    assert rev.status_code == 200, rev.text
    rev_conflict = admin.post(
        f"/api/v1/procurement/purchase-receipts/{second['id']}/reverse",
        params=_params(seed),
        json={"reason": "Different reverse"},
        headers={"Idempotency-Key": reverse_key},
    )
    assert rev_conflict.status_code == 409, rev_conflict.text
    assert "procurement.idempotency_conflict" in rev_conflict.text
