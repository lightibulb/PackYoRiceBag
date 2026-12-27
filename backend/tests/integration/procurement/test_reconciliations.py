"""P3.5 HTTP + DB integration tests for reconciliation and settlement preparation.

Real PostgreSQL. Marker db/security. Verify: P3.1 prices, P3.2/P3.3/P3.4 source
evidence, physical vs commercial quantities, discrepancy blocking/resolution,
immutable snapshots, approval gating, idempotent settlement preparation, supplier
summaries, tenant isolation, DB guards, and rollback boundaries.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy import select

from pyrb.config import Settings
from pyrb.main import create_app
from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.infrastructure.authorization_repositories import PermissionRepository
from pyrb.modules.iam.infrastructure.models import Grant, Membership, Role, RolePermission, User
from pyrb.modules.inventory.infrastructure.models import StockBalance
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
from pyrb.modules.procurement.application.commands import (
    reconciliations as reconciliation_commands,
)
from pyrb.modules.procurement.infrastructure.receipt_models import PurchaseReceipt
from pyrb.modules.procurement.infrastructure.reconciliation_models import (
    Reconciliation,
    ReconciliationAdjustment,
    ReconciliationCalculation,
    ReconciliationDiscrepancy,
    ReconciliationLine,
    SettlementPreparation,
)
from pyrb.modules.procurement.infrastructure.weighbridge_models import WeighbridgeStation
from pyrb.platform.audit.models import AuditEvent
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = [pytest.mark.db, pytest.mark.security]
PASSWORD = "p35-api-password"


def _uniq(prefix: str) -> str:
    return f"{prefix}{uuid7().hex[-12:].upper()}"


def _today():
    return datetime.now(UTC).date()


def _add_user(session, org_id, codes):
    user = User(
        id=uuid7(),
        login_identity=f"p35-{uuid7()}@example.com",
        password_hash=hash_password(PASSWORD),
        display_name="P35 API",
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
            login_identity=f"seed35-{uuid7()}@example.com",
            password_hash=hash_password(PASSWORD),
            display_name="Seed",
            is_active=True,
        )
        session.add(actor)
        session.flush()
        org = Organization(id=uuid7(), code=_uniq("P35"), name="P35 Org", status="active")
        other_org = Organization(id=uuid7(), code=_uniq("P3Z"), name="Other Org", status="active")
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
        piece = UnitOfMeasure(
            id=uuid7(),
            organization_id=org.id,
            code="PIECE",
            name="Piece",
            dimension_code="count",
            factor_to_canonical=Decimal("1"),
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
        session.add_all(
            [
                product,
                other_product,
                kg,
                maund,
                piece,
                station,
                warehouse,
                other_warehouse,
                other_org_warehouse,
            ]
        )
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
        session.add_all([location, other_location, other_org_location])
        session.flush()
        all_codes = frozenset(code for code, _ in pperms.PERMISSIONS)
        reader_codes = frozenset({pperms.RECONCILIATIONS_READ, pperms.SETTLEMENT_PREPARATIONS_READ})
        admin = _add_user(session, org.id, all_codes)
        reader = _add_user(session, org.id, reader_codes)
        settlement_reader = _add_user(
            session,
            org.id,
            frozenset({pperms.SETTLEMENT_PREPARATIONS_READ}),
        )
        nobody = _add_user(session, org.id, frozenset())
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
            "piece_id": piece.id,
            "station_id": station.id,
            "warehouse_id": warehouse.id,
            "location_id": location.id,
            "other_warehouse_id": other_warehouse.id,
            "other_location_id": other_location.id,
            "other_org_warehouse_id": other_org_warehouse.id,
            "other_org_location_id": other_org_location.id,
            "admin": admin.login_identity,
            "admin_id": admin.id,
            "reader": reader.login_identity,
            "settlement_reader": settlement_reader.login_identity,
            "nobody": nobody.login_identity,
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


def _create_commitment(
    seed,
    *,
    supplier_id=None,
    product_id=None,
    contracted="10000",
    ordered="10000",
    tolerance=None,
    unit_id=None,
    basis_unit_id=None,
    price_basis_quantity="1",
    unit_price="100",
    contract_price=None,
    po_price=None,
    currency="PKR",
    create_contract=True,
    create_po=True,
):
    supplier_id = supplier_id or seed["supplier_id"]
    product_id = product_id or seed["product_id"]
    unit_id = unit_id or seed["kg_id"]
    basis_unit_id = basis_unit_id or unit_id
    contract_price = contract_price if contract_price is not None else unit_price
    po_price = po_price if po_price is not None else unit_price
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
                currency=currency,
            )
            contract_line = contracts.handle_add_contract_line(
                session,
                context,
                contract_id=contract.id,
                product_id=product_id,
                contracted_quantity=contracted,
                unit_id=unit_id,
                price_basis_quantity=price_basis_quantity,
                price_basis_unit_id=basis_unit_id,
                unit_price=contract_price,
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
                currency=currency,
            )
            po_line = purchase_orders.handle_add_purchase_order_line(
                session,
                context,
                po_id=po.id,
                product_id=product_id,
                contract_line_id=contract_line_id,
                ordered_quantity=ordered,
                unit_id=unit_id,
                price_basis_quantity=price_basis_quantity,
                price_basis_unit_id=basis_unit_id,
                unit_price=po_price,
            )
            purchase_orders.handle_submit_purchase_order(session, context, po_id=po.id)
            purchase_orders.handle_approve_purchase_order(session, context, po_id=po.id)
            purchase_orders.handle_issue_purchase_order(session, context, po_id=po.id)
            po_id = po.id
            po_line_id = po_line.id
        session.commit()
        return {
            "contract_id": contract_id,
            "contract_line_id": contract_line_id,
            "po_id": po_id,
            "po_line_id": po_line_id,
        }
    finally:
        session.close()


def _create_spec(
    client,
    seed,
    *,
    contract_id=None,
    product_id=None,
    suffix="",
    components=None,
):
    if components is None:
        components = [
            {
                "param_code": f"MOIST{suffix}",
                "policy_code": f"MDIR{suffix}",
                "policy_type": "moisture_direct_percentage_point",
                "reference": "14",
                "basis": "original_net_load",
            }
        ]
    parameters: list[UUID] = []
    requirements = []
    for index, component in enumerate(components):
        code_suffix = f"{suffix}{index}" if len(components) > 1 else suffix
        r = client.post(
            "/api/v1/procurement/quality-parameters",
            params=_params(seed),
            json={
                "code": _uniq(f"M{component['param_code']}"),
                "name": f"Parameter {code_suffix}",
            },
        )
        assert r.status_code == 201, r.text
        parameter_id = UUID(r.json()["id"])
        parameters.append(parameter_id)
        policy_payload = {
            "code": _uniq(f"{component['policy_code']}{code_suffix}"),
            "policy_type": component["policy_type"],
            "calculation_basis": component.get("basis", "original_net_load"),
            "effective_from": (_today() - timedelta(days=1)).isoformat(),
            "effective_to": (_today() + timedelta(days=365)).isoformat(),
            "parameter_id": str(parameter_id),
        }
        if component.get("reference") is not None:
            policy_payload["reference_value"] = component["reference"]
        r = client.post(
            "/api/v1/procurement/quality-deduction-policies",
            params=_params(seed),
            json=policy_payload,
        )
        assert r.status_code == 201, r.text
        policy_id = UUID(r.json()["id"])
        for target in ("approve", "activate"):
            r = client.post(
                f"/api/v1/procurement/quality-deduction-policies/{policy_id}/{target}",
                params=_params(seed),
            )
            assert r.status_code == 200, r.text
        requirements.append(
            {
                "parameter_id": str(parameter_id),
                "required": True,
                "deduction_policy_id": str(policy_id),
            }
        )
    payload = {
        "code": _uniq(f"SPEC{suffix}"),
        "effective_from": (_today() - timedelta(days=1)).isoformat(),
        "effective_to": (_today() + timedelta(days=365)).isoformat(),
        "contract_id": None if contract_id is None else str(contract_id),
        "product_id": None if contract_id is not None else str(product_id or seed["product_id"]),
        "requirements": requirements,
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
    return parameters, spec_id


def _finalized_inspection(
    client,
    seed,
    *,
    vehicle,
    parameter_ids,
    spec_id,
    values=None,
    contract_id=None,
    po_id=None,
    po_line_id=None,
    supplier_id=None,
    product_id=None,
    loaded="18000",
    empty="8000",
    outcome="accepted",
    reason=None,
    finalize=True,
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
    values = values or {}
    for parameter_id in parameter_ids:
        value = values.get(str(parameter_id), "18")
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
        body = {"outcome": outcome}
        if reason is not None:
            body["reason"] = reason
        if outcome == "rejected":
            body["reason"] = reason or "Rejected by quality"
        if outcome == "conditionally_accepted":
            body["reason"] = reason or "Accepted subject to drying"
        r = client.post(
            f"/api/v1/procurement/quality-inspections/{inspection_id}/finalize",
            params=_params(seed),
            json=body,
            headers={"Idempotency-Key": f"qd-{uuid7()}"},
        )
        assert r.status_code == 201, r.text
    return {
        "gate_id": gate_id,
        "ticket_id": ticket_id,
        "inspection_id": inspection_id,
    }


def _create_receipt(client, seed, inspection_id, *, key=None, **extra):
    payload = {
        "quality_inspection_id": str(inspection_id),
        "warehouse_id": str(seed["warehouse_id"]),
        "location_id": str(seed["location_id"]),
    }
    payload.update(extra)
    return client.post(
        "/api/v1/procurement/purchase-receipts",
        params=_params(seed),
        json=payload,
        headers={"Idempotency-Key": key or f"pr-{uuid7()}"},
    )


def _post_receipt(client, seed, receipt_id, *, key=None):
    return client.post(
        f"/api/v1/procurement/purchase-receipts/{receipt_id}/post",
        params=_params(seed),
        json={},
        headers={"Idempotency-Key": key or f"post-{uuid7()}"},
    )


def _posted_receipt(client, seed, inspection_id):
    created = _create_receipt(client, seed, inspection_id)
    assert created.status_code == 201, created.text
    receipt_id = UUID(created.json()["id"])
    posted = _post_receipt(client, seed, receipt_id)
    assert posted.status_code == 200, posted.text
    return posted.json()


def _create_reconciliation(
    client,
    seed,
    *,
    scope_type="purchase_order",
    po_id=None,
    contract_id=None,
    key=None,
    **extra,
):
    payload = {
        "scope_type": scope_type,
        "purchase_order_id": None if po_id is None else str(po_id),
        "contract_id": None if contract_id is None else str(contract_id),
    }
    payload.update(extra)
    return client.post(
        "/api/v1/procurement/reconciliations",
        params=_params(seed),
        json=payload,
        headers={"Idempotency-Key": key or f"rec-{uuid7()}"},
    )


def _calculate(client, seed, reconciliation_id, *, key=None, expected_version=None):
    params = _params(seed)
    if expected_version is not None:
        params["expected_version"] = expected_version
    return client.post(
        f"/api/v1/procurement/reconciliations/{reconciliation_id}/calculate",
        params=params,
        headers={"Idempotency-Key": key or f"calc-{uuid7()}"},
    )


def _approve(client, seed, reconciliation_id, *, key=None):
    return client.post(
        f"/api/v1/procurement/reconciliations/{reconciliation_id}/approve",
        params=_params(seed),
        headers={"Idempotency-Key": key or f"appr-{uuid7()}"},
    )


def _prepare(client, seed, reconciliation_id, *, key=None, notes=None):
    payload = {} if notes is None else {"notes": notes}
    return client.post(
        f"/api/v1/procurement/reconciliations/{reconciliation_id}/settlement-preparations",
        params=_params(seed),
        json=payload,
        headers={"Idempotency-Key": key or f"prep-{uuid7()}"},
    )


def _breakdown(client, seed, reconciliation_id, calculation_id=None):
    params = _params(seed)
    if calculation_id is not None:
        params["calculation_id"] = str(calculation_id)
    return client.get(
        f"/api/v1/procurement/reconciliations/{reconciliation_id}/breakdown",
        params=params,
    )


def _audit_actions(seed, resource_id) -> list[str]:
    session = seed["factory"]()
    try:
        return list(
            session.execute(
                select(AuditEvent.action).where(
                    AuditEvent.org_id == seed["org_id"],
                    AuditEvent.resource_id == str(resource_id),
                )
            )
            .scalars()
            .all()
        )
    finally:
        session.close()


def _assert_inventory_quantity(seed, receipt_id, expected: str) -> None:
    session = seed["factory"]()
    try:
        row = session.get(PurchaseReceipt, UUID(receipt_id))
        assert row is not None
        balance = session.execute(
            select(StockBalance).where(StockBalance.lot_id == row.lot_id)
        ).scalar_one()
        assert Decimal(balance.on_hand_qty) == Decimal(expected)
    finally:
        session.close()


# --- Happy path, approval, settlement, summary -----------------------------


def test_reconciliation_happy_path_approval_settlement_and_supplier_summary(
    db_settings, db_engine
) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    ids = _create_commitment(seed)
    parameter_ids, spec_id = _create_spec(admin, seed, contract_id=ids["contract_id"])
    delivery = _finalized_inspection(
        admin,
        seed,
        vehicle="P35-01",
        parameter_ids=parameter_ids,
        spec_id=spec_id,
        values={str(parameter_ids[0]): "17"},
        contract_id=ids["contract_id"],
        po_id=ids["po_id"],
        po_line_id=ids["po_line_id"],
    )
    receipt = _posted_receipt(admin, seed, delivery["inspection_id"])
    assert Decimal(receipt["physical_quantity"]) == Decimal("10000")
    assert Decimal(receipt["quality_adjusted_quantity"]) == Decimal("9700")

    created = _create_reconciliation(admin, seed, po_id=ids["po_id"])
    assert created.status_code == 201, created.text
    rec = created.json()
    assert rec["status"] == "draft"
    assert rec["reconciliation_number"].startswith("REC-")
    assert rec["scope_type"] == "purchase_order"
    rec_id = UUID(rec["id"])

    calculated = _calculate(admin, seed, rec_id)
    assert calculated.status_code == 200, calculated.text
    assert calculated.json()["status"] == "calculated"
    breakdown = _breakdown(admin, seed, rec_id)
    assert breakdown.status_code == 200, breakdown.text
    body = breakdown.json()
    calculation = body["calculation"]
    assert calculation["version_no"] == 1
    assert Decimal(calculation["proposed_payable_amount"]) == Decimal("970000.00")
    assert Decimal(calculation["gross_commercial_amount"]) == Decimal("1000000.00")
    assert Decimal(calculation["approved_adjustment_amount"]) == Decimal("30000.00")
    assert calculation["currency"] == "PKR"
    assert len(calculation["source_fingerprint"]) == 64
    line = body["lines"][0]
    assert Decimal(line["contracted_quantity_kg"]) == Decimal("10000")
    assert Decimal(line["weighed_quantity_kg"]) == Decimal("10000")
    assert Decimal(line["inspected_quantity_kg"]) == Decimal("10000")
    assert Decimal(line["accepted_physical_quantity_kg"]) == Decimal("10000")
    assert Decimal(line["posted_inventory_quantity_kg"]) == Decimal("10000")
    assert Decimal(line["commercial_payable_quantity_kg"]) == Decimal("9700")
    assert Decimal(line["quality_deduction_quantity_kg"]) == Decimal("300")
    assert Decimal(line["remaining_contractual_quantity_kg"]) == Decimal("0")
    assert Decimal(line["outstanding_quantity_kg"]) == Decimal("0")
    assert Decimal(line["gross_commercial_amount"]) == Decimal("1000000.00")
    assert Decimal(line["approved_adjustment_amount"]) == Decimal("30000.00")
    assert Decimal(line["proposed_payable_amount"]) == Decimal("970000.00")
    assert len(body["receipts"]) == 1
    assert body["receipts"][0]["receipt_id"] == receipt["id"]
    assert body["receipts"][0]["source_evidence_valid"] is True
    assert Decimal(body["receipts"][0]["posted_inventory_quantity_kg"]) == Decimal("10000")
    assert len(body["adjustments"]) == 1
    assert body["adjustments"][0]["policy_version"] == 1
    assert Decimal(body["adjustments"][0]["deduction_quantity"]) == Decimal("300")
    assert body["discrepancies"] == []
    assert line["discrepancy_summary"]["total_count"] == 0
    assert line["discrepancy_summary"]["discrepancy_ids"] == []

    approved = _approve(admin, seed, rec_id)
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"
    assert approved.json()["approved_calculation_id"] == calculation["id"]
    assert "procurement.reconciliation.created" in _audit_actions(seed, rec_id)
    assert "procurement.reconciliation.calculated" in _audit_actions(seed, rec_id)
    assert "procurement.reconciliation.approved" in _audit_actions(seed, rec_id)
    session = seed["factory"]()
    try:
        calc_event = session.execute(
            select(AuditEvent).where(
                AuditEvent.org_id == seed["org_id"],
                AuditEvent.resource_id == str(rec_id),
                AuditEvent.action == "procurement.reconciliation.calculated",
            )
        ).scalar_one()
        assert calc_event.metadata_ is not None
        calc_metadata = calc_event.metadata_
        assert calc_metadata["previous_status"] == "draft"
        assert calc_metadata["resulting_status"] == "calculated"
        assert calc_metadata["previous_calculation"] is None
        calc_summary = calc_metadata["resulting_calculation"]
        assert calc_summary["references"]["receipt_ids"] == [receipt["id"]]
        assert calc_summary["references"]["quality_decision_ids"] == [
            receipt["quality_decision_id"]
        ]
        assert calc_summary["references"]["quality_evaluation_ids"] == [
            receipt["quality_evaluation_id"]
        ]
        assert Decimal(calc_summary["quantities"]["posted_inventory_quantity_kg"]) == Decimal(
            "10000"
        )
        assert Decimal(calc_summary["quantities"]["commercial_payable_quantity_kg"]) == Decimal(
            "9700"
        )
        assert Decimal(calc_summary["proposed_payable_amount"]) == Decimal("970000.00")
        approval_event = session.execute(
            select(AuditEvent).where(
                AuditEvent.org_id == seed["org_id"],
                AuditEvent.resource_id == str(rec_id),
                AuditEvent.action == "procurement.reconciliation.approved",
            )
        ).scalar_one()
        assert approval_event.metadata_ is not None
        approval_metadata = approval_event.metadata_
        assert approval_metadata["previous_status"] == "calculated"
        assert approval_metadata["resulting_status"] == "approved"
        approved_summary = approval_metadata["approved_calculation"]
        assert approved_summary["calculation_id"] == calculation["id"]
        assert approved_summary["references"]["receipt_ids"] == [receipt["id"]]
        assert Decimal(approved_summary["proposed_payable_amount"]) == Decimal("970000.00")
    finally:
        session.close()
    # Approval is idempotent and does not duplicate the approval audit event.
    approved_again = _approve(admin, seed, rec_id)
    assert approved_again.status_code == 200, approved_again.text
    assert _audit_actions(seed, rec_id).count("procurement.reconciliation.approved") == 1

    prep_key = f"prep-idem-{uuid7()}"
    prep = _prepare(admin, seed, rec_id, key=prep_key, notes="Ready for finance")
    assert prep.status_code == 201, prep.text
    prep_body = prep.json()
    assert prep_body["status"] == "prepared"
    assert prep_body["preparation_number"].startswith("SP-")
    assert Decimal(prep_body["proposed_payable_amount"]) == Decimal("970000.00")
    assert Decimal(prep_body["gross_commercial_amount"]) == Decimal("1000000.00")
    assert Decimal(prep_body["approved_adjustment_amount"]) == Decimal("30000.00")
    assert prep_body["currency"] == "PKR"
    assert prep_body["approved_by_id"] == str(seed["admin_id"])
    snapshot = prep_body["supporting_snapshot"]
    assert snapshot["reconciliation_id"] == str(rec_id)
    assert snapshot["calculation_id"] == calculation["id"]
    assert len(snapshot["lines"]) == 1
    assert len(snapshot["receipts"]) == 1
    assert len(snapshot["approved_adjustments"]) == 1
    assert snapshot["outstanding_discrepancies"] == []
    assert prep_body["status"] != "paid"
    # Same key + same payload returns same preparation without duplication.
    same = _prepare(admin, seed, rec_id, key=prep_key, notes="Ready for finance")
    assert same.status_code == 201, same.text
    assert same.json()["id"] == prep_body["id"]
    conflict = _prepare(admin, seed, rec_id, key=prep_key, notes="Different notes")
    assert conflict.status_code == 409, conflict.text
    assert "procurement.idempotency_conflict" in conflict.text
    duplicate = _prepare(admin, seed, rec_id)
    assert duplicate.status_code == 409, duplicate.text
    assert "procurement.duplicate_settlement_preparation" in duplicate.text
    prepared_audits = _audit_actions(seed, prep_body["id"])
    assert prepared_audits.count("procurement.settlement_preparation.prepared") == 1
    session = seed["factory"]()
    try:
        event = session.execute(
            select(AuditEvent).where(
                AuditEvent.org_id == seed["org_id"],
                AuditEvent.resource_id == prep_body["id"],
                AuditEvent.action == "procurement.settlement_preparation.prepared",
            )
        ).scalar_one()
        assert event.metadata_ is not None
        assert event.metadata_["payment_executed"] is False
        assert event.metadata_["previous_status"] is None
        assert event.metadata_["resulting_status"] == "prepared"
        assert event.metadata_["reconciliation_number"] == rec["reconciliation_number"]
        prepared_summary = event.metadata_["approved_calculation"]
        assert prepared_summary["references"]["receipt_ids"] == [receipt["id"]]
        assert prepared_summary["references"]["quality_decision_ids"] == [
            receipt["quality_decision_id"]
        ]
        assert Decimal(prepared_summary["proposed_payable_amount"]) == Decimal("970000.00")
    finally:
        session.close()

    fetched = admin.get(
        f"/api/v1/procurement/settlement-preparations/{prep_body['id']}",
        params=_params(seed),
    )
    assert fetched.status_code == 200, fetched.text
    assert fetched.json()["id"] == prep_body["id"]

    summary = admin.get(
        f"/api/v1/procurement/suppliers/{seed['supplier_id']}/reconciliation-summary",
        params=_params(seed),
    )
    assert summary.status_code == 200, summary.text
    summary_body = summary.json()
    assert summary_body["actual_payments_amount"] is None
    assert summary_body["actual_payments_status"] == "not_implemented"
    assert len(summary_body["currencies"]) == 1
    currency = summary_body["currencies"][0]
    assert currency["currency"] == "PKR"
    assert currency["approved_reconciliation_count"] == 1
    assert Decimal(currency["approved_reconciliation_amount"]) == Decimal("970000.00")
    assert currency["draft_reconciliation_count"] == 0
    assert currency["prepared_settlement_count"] == 1
    assert Decimal(currency["prepared_settlement_amount"]) == Decimal("970000.00")
    assert currency["actual_payments_amount"] is None
    assert currency["actual_payments_status"] == "not_implemented"
    assert summary_body["contracts"][0]["contract_id"] == str(ids["contract_id"])
    assert summary_body["purchase_orders"][0]["purchase_order_id"] == str(ids["po_id"])
    assert summary_body["purchase_orders"][0]["reconciliation_ids"] == [str(rec_id)]
    assert summary_body["settlement_preparations"][0]["preparation_id"] == prep_body["id"]
    summary_item = summary_body["reconciliations"][0]
    assert summary_item["receipt_ids"] == [receipt["id"]]
    assert summary_item["gate_entry_ids"] == [str(delivery["gate_id"])]
    assert summary_item["weighbridge_ticket_ids"] == [str(delivery["ticket_id"])]
    assert summary_item["quality_inspection_ids"] == [str(delivery["inspection_id"])]
    assert summary_item["quality_decision_ids"] == [receipt["quality_decision_id"]]
    assert summary_item["quality_evaluation_ids"] == [receipt["quality_evaluation_id"]]
    assert summary_item["specification_ids"] == [str(spec_id)]
    assert summary_item["contract_line_ids"] == [str(ids["contract_line_id"])]
    assert summary_item["purchase_order_line_ids"] == [str(ids["po_line_id"])]
    assert summary_item["discrepancy_ids"] == []

    # Commercial reconciliation never rewrites physical inventory.
    _assert_inventory_quantity(seed, receipt["id"], "10000.000000000000")


def test_reconciliation_audit_summary_is_not_capped_at_10000_discrepancies(
    db_settings, db_engine
) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    ids = _create_commitment(seed, contracted="20000", ordered="20000")
    parameter_ids, spec_id = _create_spec(admin, seed, contract_id=ids["contract_id"])
    delivery = _finalized_inspection(
        admin,
        seed,
        vehicle="P35-CAP",
        parameter_ids=parameter_ids,
        spec_id=spec_id,
        values={str(parameter_ids[0]): "14"},
        contract_id=ids["contract_id"],
        po_id=ids["po_id"],
        po_line_id=ids["po_line_id"],
    )
    _posted_receipt(admin, seed, delivery["inspection_id"])
    rec_id = _create_reconciliation(admin, seed, po_id=ids["po_id"]).json()["id"]
    assert _calculate(admin, seed, rec_id).status_code == 200
    body = _breakdown(admin, seed, rec_id).json()
    calc_id = body["calculation"]["id"]
    discrepancy_id = body["discrepancies"][0]["id"]
    session = seed["factory"]()
    try:
        session.execute(
            sa.text(
                "INSERT INTO procurement.reconciliation_discrepancy "
                "(id, organization_id, branch_id, reconciliation_id, calculation_id, "
                " calculation_line_id, source_receipt_id, discrepancy_key, discrepancy_type, "
                " severity, description, expected_value, actual_value, difference, value_unit, "
                " value_kind, status, version) "
                "SELECT gen_random_uuid(), organization_id, branch_id, reconciliation_id, "
                " calculation_id, calculation_line_id, source_receipt_id, "
                " 'bulk-' || g::text, discrepancy_type, severity, description, "
                " expected_value, actual_value, difference, value_unit, value_kind, 'open', 0 "
                "FROM procurement.reconciliation_discrepancy, generate_series(1, 10005) g "
                "WHERE id = :id"
            ),
            {"id": discrepancy_id},
        )
        session.commit()
    finally:
        session.close()
    session = seed["factory"]()
    try:
        calculation = session.get(ReconciliationCalculation, UUID(calc_id))
        assert calculation is not None
        summary = reconciliation_commands._calculation_audit_summary(
            session, seed["org_id"], calculation
        )
        assert summary["discrepancy_counts"]["total"] == 10006
        assert len(summary["references"]["discrepancy_ids"]) == 10006
    finally:
        session.close()


def test_contract_summary_includes_posted_receipts_before_reconciliation(
    db_settings, db_engine
) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    ids = _create_commitment(seed)
    parameter_ids, spec_id = _create_spec(admin, seed, contract_id=ids["contract_id"])
    delivery = _finalized_inspection(
        admin,
        seed,
        vehicle="P35-PREDELIV",
        parameter_ids=parameter_ids,
        spec_id=spec_id,
        values={str(parameter_ids[0]): "17"},
        contract_id=ids["contract_id"],
        po_id=ids["po_id"],
        po_line_id=ids["po_line_id"],
    )
    _posted_receipt(admin, seed, delivery["inspection_id"])
    summary = admin.get(
        f"/api/v1/procurement/contracts/{ids['contract_id']}/reconciliation-summary",
        params=_params(seed),
    )
    assert summary.status_code == 200, summary.text
    body = summary.json()
    assert body["draft_reconciliation_count"] == 0
    assert body["approved_reconciliation_count"] == 0
    assert len(body["lines"]) == 1
    line = body["lines"][0]
    assert Decimal(line["posted_inventory_quantity_kg"]) == Decimal("10000")
    assert Decimal(line["commercial_payable_quantity_kg"]) == Decimal("9700")
    assert Decimal(line["quality_deduction_quantity_kg"]) == Decimal("300")
    assert Decimal(line["remaining_contractual_quantity_kg"]) == Decimal("0")
    assert Decimal(line["outstanding_quantity_kg"]) == Decimal("0")
    assert line["reconciliation_ids"] == []


def test_settlement_preparation_date_filters_include_entire_end_day(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    ids = _create_commitment(seed)
    parameter_ids, spec_id = _create_spec(admin, seed, contract_id=ids["contract_id"])
    delivery = _finalized_inspection(
        admin,
        seed,
        vehicle="P35-DATE",
        parameter_ids=parameter_ids,
        spec_id=spec_id,
        values={str(parameter_ids[0]): "14"},
        contract_id=ids["contract_id"],
        po_id=ids["po_id"],
        po_line_id=ids["po_line_id"],
    )
    _posted_receipt(admin, seed, delivery["inspection_id"])
    rec_id = _create_reconciliation(admin, seed, po_id=ids["po_id"]).json()["id"]
    assert _calculate(admin, seed, rec_id).status_code == 200
    assert _approve(admin, seed, rec_id).status_code == 200
    prepared = _prepare(admin, seed, rec_id)
    assert prepared.status_code == 201, prepared.text
    prep_id = prepared.json()["id"]
    today = datetime.now(UTC).date().isoformat()
    response = admin.get(
        "/api/v1/procurement/settlement-preparations",
        params={**_params(seed), "date_from": today, "date_to": today},
    )
    assert response.status_code == 200, response.text
    assert [row["id"] for row in response.json()] == [prep_id]


def test_multiple_partial_deliveries_under_receipt_warning_and_summary(
    db_settings, db_engine
) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    ids = _create_commitment(seed, contracted="25000", ordered="25000")
    parameter_ids, spec_id = _create_spec(admin, seed, contract_id=ids["contract_id"])
    first = _finalized_inspection(
        admin,
        seed,
        vehicle="P35-02A",
        parameter_ids=parameter_ids,
        spec_id=spec_id,
        values={str(parameter_ids[0]): "18"},
        contract_id=ids["contract_id"],
        po_id=ids["po_id"],
        po_line_id=ids["po_line_id"],
    )
    second = _finalized_inspection(
        admin,
        seed,
        vehicle="P35-02B",
        parameter_ids=parameter_ids,
        spec_id=spec_id,
        values={str(parameter_ids[0]): "18"},
        contract_id=ids["contract_id"],
        po_id=ids["po_id"],
        po_line_id=ids["po_line_id"],
        loaded="13000",
        empty="8000",
    )
    first_posted = _posted_receipt(admin, seed, first["inspection_id"])
    second_posted = _posted_receipt(admin, seed, second["inspection_id"])
    created = _create_reconciliation(admin, seed, po_id=ids["po_id"]).json()
    rec_id = created["id"]
    calc = _calculate(admin, seed, rec_id)
    assert calc.status_code == 200, calc.text
    body = _breakdown(admin, seed, rec_id).json()
    line = body["lines"][0]
    assert Decimal(line["posted_inventory_quantity_kg"]) == Decimal("15000")
    assert Decimal(line["commercial_payable_quantity_kg"]) == Decimal("14400")
    assert Decimal(line["quality_deduction_quantity_kg"]) == Decimal("600")
    assert Decimal(line["remaining_contractual_quantity_kg"]) == Decimal("10000")
    assert Decimal(line["outstanding_quantity_kg"]) == Decimal("10000")
    assert Decimal(body["calculation"]["proposed_payable_amount"]) == Decimal("1440000.00")
    assert len(body["receipts"]) == 2
    assert {item["receipt_id"] for item in body["receipts"]} == {
        first_posted["id"],
        second_posted["id"],
    }
    assert len(body["adjustments"]) == 2
    under = body["discrepancies"]
    assert len(under) == 1
    assert under[0]["discrepancy_type"] == "under_receipt"
    assert under[0]["severity"] == "warning"
    assert line["discrepancy_summary"]["open_warning_count"] == 1
    assert line["discrepancy_summary"]["discrepancy_ids"] == [under[0]["id"]]
    assert Decimal(under[0]["expected_value"]) == Decimal("25000")
    assert Decimal(under[0]["actual_value"]) == Decimal("15000")
    assert Decimal(under[0]["difference"]) == Decimal("10000")

    summary = admin.get(
        f"/api/v1/procurement/suppliers/{seed['supplier_id']}/reconciliation-summary",
        params=_params(seed),
    )
    assert summary.status_code == 200, summary.text
    currency = summary.json()["currencies"][0]
    assert currency["draft_reconciliation_count"] == 1
    assert Decimal(currency["draft_reconciliation_amount"]) == Decimal("1440000.00")
    assert currency["approved_reconciliation_count"] == 0

    assert _approve(admin, seed, rec_id).status_code == 200
    assert _prepare(admin, seed, rec_id).status_code == 201


def test_contract_tolerance_over_receipt_warning_allows_approval(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    ids = _create_commitment(seed, tolerance="2", create_po=False)
    parameter_ids, spec_id = _create_spec(admin, seed, contract_id=ids["contract_id"])
    delivery = _finalized_inspection(
        admin,
        seed,
        vehicle="P35-03",
        parameter_ids=parameter_ids,
        spec_id=spec_id,
        values={str(parameter_ids[0]): "17"},
        contract_id=ids["contract_id"],
        loaded="18100",
        empty="8000",
    )
    _posted_receipt(admin, seed, delivery["inspection_id"])
    created = _create_reconciliation(
        admin,
        seed,
        scope_type="contract",
        contract_id=ids["contract_id"],
    )
    assert created.status_code == 201, created.text
    rec_id = created.json()["id"]
    assert _calculate(admin, seed, rec_id).status_code == 200
    body = _breakdown(admin, seed, rec_id).json()
    line = body["lines"][0]
    assert Decimal(line["allowed_quantity_kg"]) == Decimal("10200")
    assert Decimal(line["posted_inventory_quantity_kg"]) == Decimal("10100")
    assert Decimal(line["commercial_payable_quantity_kg"]) == Decimal("9797")
    assert Decimal(line["over_received_quantity_kg"]) == Decimal("100")
    assert Decimal(line["remaining_contractual_quantity_kg"]) == Decimal("100")
    assert len(body["discrepancies"]) == 1
    warning = body["discrepancies"][0]
    assert warning["discrepancy_type"] == "over_receipt_within_tolerance"
    assert warning["severity"] == "warning"
    assert Decimal(warning["difference"]) == Decimal("100")
    assert _approve(admin, seed, rec_id).status_code == 200


def test_contract_amendment_stale_blocking_over_receipt_resolution_and_history(
    db_settings, db_engine
) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    ids = _create_commitment(seed, contracted="15000", create_po=False)
    parameter_ids, spec_id = _create_spec(admin, seed, contract_id=ids["contract_id"])
    delivery = _finalized_inspection(
        admin,
        seed,
        vehicle="P35-04",
        parameter_ids=parameter_ids,
        spec_id=spec_id,
        values={str(parameter_ids[0]): "14"},
        contract_id=ids["contract_id"],
    )
    _posted_receipt(admin, seed, delivery["inspection_id"])
    created = _create_reconciliation(
        admin,
        seed,
        scope_type="contract",
        contract_id=ids["contract_id"],
    )
    rec_id = created.json()["id"]
    assert _calculate(admin, seed, rec_id).status_code == 200
    v1 = _breakdown(admin, seed, rec_id).json()
    assert v1["calculation"]["version_no"] == 1
    assert len(v1["discrepancies"]) == 1
    assert v1["discrepancies"][0]["discrepancy_type"] == "under_receipt"
    v1_calc_id = v1["calculation"]["id"]

    # Amend the contract downward after calculation; approval must be stale.
    session = seed["factory"]()
    try:
        contracts.handle_amend_contract(
            session,
            seed["context"],
            contract_id=ids["contract_id"],
            reason="Reduce contracted quantity",
            changes={},
            line_changes=[
                {
                    "line_id": ids["contract_line_id"],
                    "contracted_quantity": "5000",
                }
            ],
        )
    finally:
        session.close()
    stale = _approve(admin, seed, rec_id)
    assert stale.status_code == 409, stale.text
    assert "procurement.reconciliation_stale" in stale.text

    recalculated = _calculate(admin, seed, rec_id)
    assert recalculated.status_code == 200, recalculated.text
    v2 = _breakdown(admin, seed, rec_id).json()
    assert v2["calculation"]["version_no"] == 2
    assert v2["calculation"]["id"] != v1_calc_id
    assert Decimal(v2["lines"][0]["contracted_quantity_kg"]) == Decimal("5000")
    assert Decimal(v2["lines"][0]["posted_inventory_quantity_kg"]) == Decimal("10000")
    blocking = v2["discrepancies"]
    assert len(blocking) == 1
    assert blocking[0]["discrepancy_type"] == "over_receipt"
    assert blocking[0]["severity"] == "blocking"
    assert v2["lines"][0]["discrepancy_summary"]["open_blocking_count"] == 1
    assert v2["lines"][0]["discrepancy_summary"]["discrepancy_ids"] == [blocking[0]["id"]]
    assert Decimal(blocking[0]["difference"]) == Decimal("5000")
    # Previous calculation is preserved and its open discrepancy superseded.
    v1_after = _breakdown(admin, seed, rec_id, calculation_id=v1_calc_id)
    assert v1_after.status_code == 200, v1_after.text
    assert Decimal(v1_after.json()["lines"][0]["contracted_quantity_kg"]) == Decimal("15000")
    old_disc = v1_after.json()["discrepancies"][0]
    assert old_disc["status"] == "superseded"
    assert old_disc["superseded_by_calculation_id"] == v2["calculation"]["id"]
    assert v1_after.json()["lines"][0]["discrepancy_summary"]["superseded_count"] == 1
    assert v1_after.json()["lines"][0]["discrepancy_summary"]["open_count"] == 0
    assert v1_after.json()["lines"][0]["discrepancy_summary"]["discrepancy_ids"] == [old_disc["id"]]
    session = seed["factory"]()
    try:
        superseded_event = session.execute(
            select(AuditEvent).where(
                AuditEvent.org_id == seed["org_id"],
                AuditEvent.action == "procurement.reconciliation_discrepancy.superseded",
                AuditEvent.resource_id == old_disc["id"],
            )
        ).scalar_one()
        assert superseded_event.metadata_ is not None
        assert superseded_event.metadata_["previous_status"] == "open"
        assert superseded_event.metadata_["resulting_status"] == "superseded"
        assert superseded_event.metadata_["superseded_by_calculation_id"] == v2["calculation"]["id"]
        assert superseded_event.metadata_["calculation_version"] == 2
    finally:
        session.close()

    blocked = _approve(admin, seed, rec_id)
    assert blocked.status_code == 409, blocked.text
    assert "procurement.reconciliation_unresolved_discrepancy" in blocked.text
    blocked_prep = _prepare(admin, seed, rec_id)
    assert blocked_prep.status_code == 409, blocked_prep.text

    discrepancy_id = blocking[0]["id"]
    resolved = admin.post(
        f"/api/v1/procurement/reconciliations/{rec_id}/discrepancies/{discrepancy_id}/resolve",
        params=_params(seed),
        json={
            "reason": "Management accepted excess delivery",
            "evidence_reference": "APR-2026-001",
        },
        headers={"Idempotency-Key": f"res-{uuid7()}"},
    )
    assert resolved.status_code == 200, resolved.text
    resolved_body = resolved.json()
    assert resolved_body["status"] == "resolved"
    assert resolved_body["severity"] == "blocking"
    assert resolved_body["resolution_reason"] == "Management accepted excess delivery"
    assert resolved_body["resolution_evidence_reference"] == "APR-2026-001"
    assert resolved_body["resolved_by_id"] == str(seed["admin_id"])
    assert resolved_body["expected_value"] == blocking[0]["expected_value"]
    session = seed["factory"]()
    try:
        resolution_event = session.execute(
            select(AuditEvent).where(
                AuditEvent.org_id == seed["org_id"],
                AuditEvent.action == "procurement.reconciliation_discrepancy.resolved",
                AuditEvent.resource_id == discrepancy_id,
            )
        ).scalar_one()
        assert resolution_event.metadata_ is not None
        assert resolution_event.metadata_["previous_status"] == "open"
        assert resolution_event.metadata_["resulting_status"] == "resolved"
        assert resolution_event.metadata_["calculation_version"] == 2
        assert resolution_event.metadata_["resolution_reason"] == (
            "Management accepted excess delivery"
        )
    finally:
        session.close()
    duplicate = admin.post(
        f"/api/v1/procurement/reconciliations/{rec_id}/discrepancies/{discrepancy_id}/resolve",
        params=_params(seed),
        json={"reason": "Second resolution"},
    )
    assert duplicate.status_code == 409, duplicate.text
    assert "procurement.discrepancy_already_resolved" in duplicate.text
    approved = _approve(admin, seed, rec_id)
    assert approved.status_code == 200, approved.text
    assert approved.json()["approved_calculation_id"] == v2["calculation"]["id"]

    calculations = admin.get(
        f"/api/v1/procurement/reconciliations/{rec_id}/calculations",
        params=_params(seed),
    )
    assert calculations.status_code == 200, calculations.text
    assert {item["version_no"] for item in calculations.json()} == {1, 2}
    settlement_reader = _client(db_settings, seed["settlement_reader"])
    reader = _client(db_settings, seed["reader"])
    denied_old = _breakdown(settlement_reader, seed, rec_id, calculation_id=v1_calc_id)
    assert denied_old.status_code == 403, denied_old.text
    assert _breakdown(settlement_reader, seed, rec_id).status_code == 200
    approved_v2 = _breakdown(
        settlement_reader, seed, rec_id, calculation_id=v2["calculation"]["id"]
    )
    assert approved_v2.status_code == 200, approved_v2.text
    assert _breakdown(reader, seed, rec_id, calculation_id=v1_calc_id).status_code == 200


def test_price_mismatch_blocking_correction_recalculation_and_snapshot_preservation(
    db_settings, db_engine
) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    ids = _create_commitment(seed, contract_price="100", po_price="105")
    parameter_ids, spec_id = _create_spec(admin, seed, contract_id=ids["contract_id"])
    delivery = _finalized_inspection(
        admin,
        seed,
        vehicle="P35-05",
        parameter_ids=parameter_ids,
        spec_id=spec_id,
        values={str(parameter_ids[0]): "17"},
        contract_id=ids["contract_id"],
        po_id=ids["po_id"],
        po_line_id=ids["po_line_id"],
    )
    _posted_receipt(admin, seed, delivery["inspection_id"])
    created = _create_reconciliation(admin, seed, po_id=ids["po_id"])
    rec_id = created.json()["id"]
    assert _calculate(admin, seed, rec_id).status_code == 200
    v1 = _breakdown(admin, seed, rec_id).json()
    mismatch = [
        item
        for item in v1["discrepancies"]
        if item["discrepancy_type"] == "contract_price_mismatch"
    ]
    assert len(mismatch) == 1
    assert mismatch[0]["severity"] == "blocking"
    assert Decimal(mismatch[0]["difference"]) == Decimal("5")
    assert _approve(admin, seed, rec_id).status_code == 409
    assert _prepare(admin, seed, rec_id).status_code == 409
    blocked_price_resolve = admin.post(
        f"/api/v1/procurement/reconciliations/{rec_id}/discrepancies/{mismatch[0]['id']}/resolve",
        params=_params(seed),
        json={"reason": "Accept mismatched price"},
        headers={"Idempotency-Key": f"res-{uuid7()}"},
    )
    assert blocked_price_resolve.status_code == 409, blocked_price_resolve.text
    assert "procurement.discrepancy_requires_upstream_correction" in blocked_price_resolve.text

    session = seed["factory"]()
    try:
        contracts.handle_amend_contract(
            session,
            seed["context"],
            contract_id=ids["contract_id"],
            reason="Align contract price to purchase order",
            changes={},
            line_changes=[{"line_id": ids["contract_line_id"], "unit_price": "105"}],
        )
    finally:
        session.close()
    stale = _approve(admin, seed, rec_id)
    assert stale.status_code == 409, stale.text
    assert "procurement.reconciliation_stale" in stale.text
    assert _calculate(admin, seed, rec_id).status_code == 200
    v2 = _breakdown(admin, seed, rec_id).json()
    assert v2["calculation"]["version_no"] == 2
    assert v2["discrepancies"] == []
    assert Decimal(v2["lines"][0]["unit_price"]) == Decimal("105")
    assert Decimal(v2["calculation"]["proposed_payable_amount"]) == Decimal("1018500.00")
    old = _breakdown(admin, seed, rec_id, calculation_id=v1["calculation"]["id"]).json()
    old_mismatch = [
        item
        for item in old["discrepancies"]
        if item["discrepancy_type"] == "contract_price_mismatch"
    ]
    assert old_mismatch[0]["status"] == "superseded"
    assert _approve(admin, seed, rec_id).status_code == 200


def test_maund_unit_conversion_precision_and_zero_deduction_snapshot(
    db_settings, db_engine
) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    ids = _create_commitment(
        seed,
        contracted="300",
        ordered="300",
        unit_id=seed["maund_id"],
        basis_unit_id=seed["maund_id"],
        unit_price="4500",
    )
    parameter_ids, spec_id = _create_spec(admin, seed, contract_id=ids["contract_id"])
    delivery = _finalized_inspection(
        admin,
        seed,
        vehicle="P35-06",
        parameter_ids=parameter_ids,
        spec_id=spec_id,
        values={str(parameter_ids[0]): "14"},
        contract_id=ids["contract_id"],
        po_id=ids["po_id"],
        po_line_id=ids["po_line_id"],
    )
    _posted_receipt(admin, seed, delivery["inspection_id"])
    created = _create_reconciliation(admin, seed, po_id=ids["po_id"])
    rec_id = created.json()["id"]
    assert _calculate(admin, seed, rec_id).status_code == 200
    body = _breakdown(admin, seed, rec_id).json()
    line = body["lines"][0]
    assert Decimal(line["contracted_quantity_kg"]) == Decimal("11197.251648")
    assert Decimal(line["allowed_quantity_kg"]) == Decimal("11197.251648")
    assert Decimal(line["posted_inventory_quantity_kg"]) == Decimal("10000")
    assert Decimal(line["commercial_payable_quantity_kg"]) == Decimal("10000")
    assert Decimal(line["quality_deduction_quantity_kg"]) == Decimal("0")
    assert Decimal(line["proposed_payable_amount"]) == Decimal("1205653.00")
    assert Decimal(body["calculation"]["approved_adjustment_amount"]) == Decimal("0.00")
    assert Decimal(body["calculation"]["proposed_payable_amount"]) == Decimal("1205653.00")
    assert len(body["adjustments"]) == 1
    assert Decimal(body["adjustments"][0]["deduction_quantity"]) == Decimal("0")
    under = [item for item in body["discrepancies"] if item["discrepancy_type"] == "under_receipt"]
    assert len(under) == 1
    assert under[0]["severity"] == "warning"
    assert Decimal(under[0]["difference"]) == Decimal("1197.251648")


def test_multiple_quality_deduction_components_are_consumed_once(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    ids = _create_commitment(seed)
    parameter_ids, spec_id = _create_spec(
        admin,
        seed,
        contract_id=ids["contract_id"],
        components=[
            {
                "param_code": "MOISTA",
                "policy_code": "MDIRA",
                "policy_type": "moisture_direct_percentage_point",
                "reference": "14",
                "basis": "original_net_load",
            },
            {
                "param_code": "MOISTB",
                "policy_code": "MDIRB",
                "policy_type": "moisture_direct_percentage_point",
                "reference": "1",
                "basis": "original_net_load",
            },
        ],
    )
    assert len(parameter_ids) == 2
    delivery = _finalized_inspection(
        admin,
        seed,
        vehicle="P35-07",
        parameter_ids=parameter_ids,
        spec_id=spec_id,
        values={
            str(parameter_ids[0]): "18",
            str(parameter_ids[1]): "2",
        },
        contract_id=ids["contract_id"],
        po_id=ids["po_id"],
        po_line_id=ids["po_line_id"],
    )
    receipt = _posted_receipt(admin, seed, delivery["inspection_id"])
    assert Decimal(receipt["quality_adjusted_quantity"]) == Decimal("9500")
    created = _create_reconciliation(admin, seed, po_id=ids["po_id"])
    rec_id = created.json()["id"]
    assert _calculate(admin, seed, rec_id).status_code == 200
    body = _breakdown(admin, seed, rec_id).json()
    assert len(body["adjustments"]) == 2
    assert sum(Decimal(item["deduction_quantity"]) for item in body["adjustments"]) == Decimal(
        "500"
    )
    assert Decimal(body["lines"][0]["posted_inventory_quantity_kg"]) == Decimal("10000")
    assert Decimal(body["lines"][0]["commercial_payable_quantity_kg"]) == Decimal("9500")
    assert Decimal(body["calculation"]["proposed_payable_amount"]) == Decimal("950000.00")
    assert Decimal(body["calculation"]["approved_adjustment_amount"]) == Decimal("50000.00")


def test_source_evidence_invalid_after_quality_reinspection_blocks_approval(
    db_settings, db_engine
) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    ids = _create_commitment(seed)
    parameter_ids, spec_id = _create_spec(admin, seed, contract_id=ids["contract_id"])
    delivery = _finalized_inspection(
        admin,
        seed,
        vehicle="P35-08",
        parameter_ids=parameter_ids,
        spec_id=spec_id,
        values={str(parameter_ids[0]): "17"},
        contract_id=ids["contract_id"],
        po_id=ids["po_id"],
        po_line_id=ids["po_line_id"],
    )
    receipt = _posted_receipt(admin, seed, delivery["inspection_id"])
    created = _create_reconciliation(admin, seed, po_id=ids["po_id"])
    rec_id = created.json()["id"]
    assert _calculate(admin, seed, rec_id).status_code == 200
    reinspect = admin.post(
        f"/api/v1/procurement/quality-inspections/{delivery['inspection_id']}/reinspect",
        params=_params(seed),
        json={"reason": "Retest after dispute"},
        headers={"Idempotency-Key": f"re-{uuid7()}"},
    )
    assert reinspect.status_code == 201, reinspect.text
    stale = _approve(admin, seed, rec_id)
    assert stale.status_code == 409, stale.text
    assert "procurement.reconciliation_stale" in stale.text
    assert _calculate(admin, seed, rec_id).status_code == 200
    body = _breakdown(admin, seed, rec_id).json()
    assert body["calculation"]["version_no"] == 2
    assert body["receipts"][0]["source_evidence_valid"] is False
    invalid = [
        item
        for item in body["discrepancies"]
        if item["discrepancy_type"] == "source_evidence_invalid"
    ]
    assert len(invalid) == 1
    assert invalid[0]["severity"] == "blocking"
    assert Decimal(body["lines"][0]["posted_inventory_quantity_kg"]) == Decimal("10000")
    blocked = _approve(admin, seed, rec_id)
    assert blocked.status_code == 409, blocked.text
    assert "procurement.reconciliation_unresolved_discrepancy" in blocked.text
    blocked_resolve = admin.post(
        f"/api/v1/procurement/reconciliations/{rec_id}/discrepancies/{invalid[0]['id']}/resolve",
        params=_params(seed),
        json={"reason": "Accept superseded quality evidence"},
        headers={"Idempotency-Key": f"res-{uuid7()}"},
    )
    assert blocked_resolve.status_code == 409, blocked_resolve.text
    assert "procurement.discrepancy_requires_upstream_correction" in blocked_resolve.text
    still_open = _breakdown(admin, seed, rec_id).json()["discrepancies"]
    assert still_open[0]["status"] == "open"
    _assert_inventory_quantity(seed, receipt["id"], "10000.000000000000")


def test_reversed_draft_and_cancelled_receipts_are_excluded(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    ids = _create_commitment(seed, contracted="40000", ordered="40000")
    parameter_ids, spec_id = _create_spec(admin, seed, contract_id=ids["contract_id"])
    first_delivery = _finalized_inspection(
        admin,
        seed,
        vehicle="P35-09A",
        parameter_ids=parameter_ids,
        spec_id=spec_id,
        values={str(parameter_ids[0]): "14"},
        contract_id=ids["contract_id"],
        po_id=ids["po_id"],
        po_line_id=ids["po_line_id"],
    )
    first_receipt = _posted_receipt(admin, seed, first_delivery["inspection_id"])
    reversed_resp = admin.post(
        f"/api/v1/procurement/purchase-receipts/{first_receipt['id']}/reverse",
        params=_params(seed),
        json={"reason": "Reversed after posting"},
        headers={"Idempotency-Key": f"rev-{uuid7()}"},
    )
    assert reversed_resp.status_code == 200, reversed_resp.text
    second_delivery = _finalized_inspection(
        admin,
        seed,
        vehicle="P35-09B",
        parameter_ids=parameter_ids,
        spec_id=spec_id,
        values={str(parameter_ids[0]): "14"},
        contract_id=ids["contract_id"],
        po_id=ids["po_id"],
        po_line_id=ids["po_line_id"],
    )
    second_receipt = _posted_receipt(admin, seed, second_delivery["inspection_id"])
    third_delivery = _finalized_inspection(
        admin,
        seed,
        vehicle="P35-09C",
        parameter_ids=parameter_ids,
        spec_id=spec_id,
        values={str(parameter_ids[0]): "14"},
        contract_id=ids["contract_id"],
        po_id=ids["po_id"],
        po_line_id=ids["po_line_id"],
    )
    draft = _create_receipt(admin, seed, third_delivery["inspection_id"])
    assert draft.status_code == 201, draft.text
    draft_id = draft.json()["id"]
    cancel = admin.post(
        f"/api/v1/procurement/purchase-receipts/{draft_id}/cancel",
        params=_params(seed),
        json={"reason": "Cancelled draft"},
        headers={"Idempotency-Key": f"cancel-{uuid7()}"},
    )
    assert cancel.status_code == 200, cancel.text
    fourth_delivery = _finalized_inspection(
        admin,
        seed,
        vehicle="P35-09D",
        parameter_ids=parameter_ids,
        spec_id=spec_id,
        values={str(parameter_ids[0]): "14"},
        contract_id=ids["contract_id"],
        po_id=ids["po_id"],
        po_line_id=ids["po_line_id"],
    )
    draft_only = _create_receipt(admin, seed, fourth_delivery["inspection_id"])
    assert draft_only.status_code == 201, draft_only.text

    created = _create_reconciliation(admin, seed, po_id=ids["po_id"])
    rec_id = created.json()["id"]
    assert _calculate(admin, seed, rec_id).status_code == 200
    body = _breakdown(admin, seed, rec_id).json()
    line = body["lines"][0]
    assert Decimal(line["posted_inventory_quantity_kg"]) == Decimal("10000")
    assert Decimal(line["commercial_payable_quantity_kg"]) == Decimal("10000")
    assert Decimal(line["reversed_quantity_kg"]) == Decimal("10000")
    assert len(body["receipts"]) == 1
    assert body["receipts"][0]["receipt_id"] == second_receipt["id"]
    types = {item["discrepancy_type"]: item for item in body["discrepancies"]}
    assert types["reversed_receipt_excluded"]["severity"] == "info"
    assert types["under_receipt"]["severity"] == "warning"
    assert Decimal(types["under_receipt"]["actual_value"]) == Decimal("10000")


def test_non_mass_or_tampered_unit_conversion_fails_closed(
    db_settings, db_engine, privileged_engine
) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    ids = _create_commitment(seed)
    parameter_ids, spec_id = _create_spec(admin, seed, contract_id=ids["contract_id"])
    delivery = _finalized_inspection(
        admin,
        seed,
        vehicle="P35-10",
        parameter_ids=parameter_ids,
        spec_id=spec_id,
        values={str(parameter_ids[0]): "14"},
        contract_id=ids["contract_id"],
        po_id=ids["po_id"],
        po_line_id=ids["po_line_id"],
    )
    _posted_receipt(admin, seed, delivery["inspection_id"])
    created = _create_reconciliation(admin, seed, po_id=ids["po_id"])
    rec_id = created.json()["id"]
    with privileged_engine.begin() as conn:
        conn.execute(
            sa.text("UPDATE procurement.contract_line SET unit_factor_snapshot = 2 WHERE id = :id"),
            {"id": ids["contract_line_id"]},
        )
    r = _calculate(admin, seed, rec_id)
    assert r.status_code == 422, r.text
    assert "procurement.reconciliation_invalid_pricing" in r.text


def test_calculate_without_posted_receipts_and_prepare_unapproved_errors(
    db_settings, db_engine
) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    ids = _create_commitment(seed, create_po=False)
    created = _create_reconciliation(
        admin,
        seed,
        scope_type="contract",
        contract_id=ids["contract_id"],
    )
    rec_id = created.json()["id"]
    no_receipts = _calculate(admin, seed, rec_id)
    assert no_receipts.status_code == 409, no_receipts.text
    assert "procurement.reconciliation_no_posted_receipts" in no_receipts.text
    not_approved = _prepare(admin, seed, rec_id)
    assert not_approved.status_code == 409, not_approved.text
    assert "procurement.settlement_reconciliation_not_approved" in not_approved.text
    approved = _approve(admin, seed, rec_id)
    assert approved.status_code == 409, approved.text
    assert "procurement.reconciliation_not_calculated" in approved.text


# --- Supersession, settlement cancellation, multi-currency summary ----------


def test_supersession_preserves_settlement_and_blocks_duplicate_scope_obligation(
    db_settings, db_engine
) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    ids = _create_commitment(seed)
    parameter_ids, spec_id = _create_spec(admin, seed, contract_id=ids["contract_id"])
    delivery = _finalized_inspection(
        admin,
        seed,
        vehicle="P35-11",
        parameter_ids=parameter_ids,
        spec_id=spec_id,
        values={str(parameter_ids[0]): "14"},
        contract_id=ids["contract_id"],
        po_id=ids["po_id"],
        po_line_id=ids["po_line_id"],
    )
    _posted_receipt(admin, seed, delivery["inspection_id"])
    created = _create_reconciliation(admin, seed, po_id=ids["po_id"])
    rec_id = created.json()["id"]
    assert _calculate(admin, seed, rec_id).status_code == 200
    assert _prepare(admin, seed, rec_id).status_code == 409
    assert _approve(admin, seed, rec_id).status_code == 200
    prep1 = _prepare(admin, seed, rec_id)
    assert prep1.status_code == 201, prep1.text
    prep1_id = prep1.json()["id"]

    superseded = admin.post(
        f"/api/v1/procurement/reconciliations/{rec_id}/supersede",
        params=_params(seed),
        json={"reason": "Correct supplier terms"},
        headers={"Idempotency-Key": f"sup-{uuid7()}"},
    )
    assert superseded.status_code == 201, superseded.text
    new_rec = superseded.json()
    new_rec_id = new_rec["id"]
    assert new_rec["status"] == "draft"
    assert new_rec["id"] != rec_id
    old_detail = admin.get(f"/api/v1/procurement/reconciliations/{rec_id}", params=_params(seed))
    assert old_detail.status_code == 200, old_detail.text
    assert old_detail.json()["status"] == "superseded"
    assert old_detail.json()["superseded_by_reconciliation_id"] == new_rec_id
    # Previously prepared settlement record is untouched.
    prep1_fetch = admin.get(
        f"/api/v1/procurement/settlement-preparations/{prep1_id}",
        params=_params(seed),
    )
    assert prep1_fetch.status_code == 200, prep1_fetch.text
    assert prep1_fetch.json()["status"] == "prepared"
    assert Decimal(prep1_fetch.json()["proposed_payable_amount"]) == Decimal("1000000.00")
    assert _calculate(admin, seed, new_rec_id).status_code == 200
    assert _approve(admin, seed, new_rec_id).status_code == 200
    duplicate_scope = _prepare(admin, seed, new_rec_id)
    assert duplicate_scope.status_code == 409, duplicate_scope.text
    assert "procurement.duplicate_settlement_preparation" in duplicate_scope.text
    cancelled = admin.post(
        f"/api/v1/procurement/settlement-preparations/{prep1_id}/cancel",
        params=_params(seed),
        json={"reason": "Superseded by corrected reconciliation"},
        headers={"Idempotency-Key": f"pcancel-{uuid7()}"},
    )
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "cancelled"
    assert cancelled.json()["cancel_reason"] == "Superseded by corrected reconciliation"
    # Idempotent repeat cancellation.
    cancelled_again = admin.post(
        f"/api/v1/procurement/settlement-preparations/{prep1_id}/cancel",
        params=_params(seed),
        json={"reason": "Repeat"},
    )
    assert cancelled_again.status_code == 200, cancelled_again.text
    assert cancelled_again.json()["status"] == "cancelled"
    prep2 = _prepare(admin, seed, new_rec_id)
    assert prep2.status_code == 201, prep2.text
    assert prep2.json()["id"] != prep1_id

    summary = admin.get(
        f"/api/v1/procurement/suppliers/{seed['supplier_id']}/reconciliation-summary",
        params=_params(seed),
    )
    assert summary.status_code == 200, summary.text
    summary_body = summary.json()
    currency = summary_body["currencies"][0]
    assert currency["approved_reconciliation_count"] == 1
    assert Decimal(currency["approved_reconciliation_amount"]) == Decimal("1000000.00")
    assert currency["prepared_settlement_count"] == 1
    assert Decimal(currency["prepared_settlement_amount"]) == Decimal("1000000.00")
    assert summary_body["reconciliations"][0]["reconciliation_id"] == new_rec_id
    assert summary_body["settlement_preparations"][0]["preparation_id"] == prep2.json()["id"]
    assert len(summary_body["settlement_preparations"]) == 1

    # Superseded reconciliation cannot prepare settlement.
    prepared_old = _prepare(admin, seed, rec_id)
    assert prepared_old.status_code == 409, prepared_old.text


def test_contract_edit_after_approval_preserves_snapshot_and_settlement(
    db_settings, db_engine
) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    ids = _create_commitment(seed, unit_price="100", create_po=False)
    parameter_ids, spec_id = _create_spec(admin, seed, contract_id=ids["contract_id"])
    delivery = _finalized_inspection(
        admin,
        seed,
        vehicle="P35-HIST",
        parameter_ids=parameter_ids,
        spec_id=spec_id,
        values={str(parameter_ids[0]): "14"},
        contract_id=ids["contract_id"],
    )
    _posted_receipt(admin, seed, delivery["inspection_id"])
    rec = _create_reconciliation(
        admin,
        seed,
        scope_type="contract",
        contract_id=ids["contract_id"],
    ).json()
    rec_id = rec["id"]
    assert _calculate(admin, seed, rec_id).status_code == 200
    assert _approve(admin, seed, rec_id).status_code == 200
    prep = _prepare(admin, seed, rec_id)
    assert prep.status_code == 201, prep.text
    prep_id = prep.json()["id"]

    session = seed["factory"]()
    try:
        contracts.handle_amend_contract(
            session,
            seed["context"],
            contract_id=ids["contract_id"],
            reason="Later price amendment",
            changes={},
            line_changes=[{"line_id": ids["contract_line_id"], "unit_price": "120"}],
        )
    finally:
        session.close()
    old_breakdown = _breakdown(admin, seed, rec_id)
    assert old_breakdown.status_code == 200, old_breakdown.text
    old_body = old_breakdown.json()
    assert Decimal(old_body["lines"][0]["unit_price"]) == Decimal("100")
    assert Decimal(old_body["calculation"]["proposed_payable_amount"]) == Decimal("1000000.00")
    old_prep = admin.get(
        f"/api/v1/procurement/settlement-preparations/{prep_id}",
        params=_params(seed),
    )
    assert old_prep.status_code == 200, old_prep.text
    assert Decimal(old_prep.json()["proposed_payable_amount"]) == Decimal("1000000.00")
    assert Decimal(old_prep.json()["supporting_snapshot"]["lines"][0]["unit_price"]) == Decimal(
        "100"
    )
    old_summary = admin.get(
        f"/api/v1/procurement/contracts/{ids['contract_id']}/reconciliation-summary",
        params=_params(seed),
    )
    assert old_summary.status_code == 200, old_summary.text
    assert Decimal(old_summary.json()["approved_reconciliation_amount"]) == Decimal("1000000.00")

    superseded = admin.post(
        f"/api/v1/procurement/reconciliations/{rec_id}/supersede",
        params=_params(seed),
        json={"reason": "Recalculate with amended price"},
        headers={"Idempotency-Key": f"sup-{uuid7()}"},
    )
    assert superseded.status_code == 201, superseded.text
    new_rec_id = superseded.json()["id"]
    assert _calculate(admin, seed, new_rec_id).status_code == 200
    new_body = _breakdown(admin, seed, new_rec_id).json()
    assert Decimal(new_body["lines"][0]["unit_price"]) == Decimal("120")
    assert Decimal(new_body["calculation"]["proposed_payable_amount"]) == Decimal("1200000.00")
    # Prior approved evidence and preparation remain immutable.
    assert (
        _breakdown(admin, seed, rec_id).json()["calculation"]["proposed_payable_amount"]
        == "1000000.00"
    )
    assert Decimal(
        admin.get(
            f"/api/v1/procurement/settlement-preparations/{prep_id}",
            params=_params(seed),
        ).json()["proposed_payable_amount"]
    ) == Decimal("1000000.00")


def test_supplier_summary_separates_currencies_and_retains_drilldown(
    db_settings, db_engine
) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    pkr = _create_commitment(seed, unit_price="100", currency="PKR")
    usd = _create_commitment(
        seed, contracted="5000", ordered="5000", unit_price="200", currency="USD"
    )
    for ids in (pkr, usd):
        parameter_ids, spec_id = _create_spec(admin, seed, contract_id=ids["contract_id"])
        delivery = _finalized_inspection(
            admin,
            seed,
            vehicle=f"P35-{uuid7().hex[-6:]}",
            parameter_ids=parameter_ids,
            spec_id=spec_id,
            values={str(parameter_ids[0]): "14"},
            contract_id=ids["contract_id"],
            po_id=ids["po_id"],
            po_line_id=ids["po_line_id"],
            loaded="18000" if ids is pkr else "13000",
            empty="8000",
        )
        _posted_receipt(admin, seed, delivery["inspection_id"])
        rec = _create_reconciliation(admin, seed, po_id=ids["po_id"]).json()
        assert _calculate(admin, seed, rec["id"]).status_code == 200
        assert _approve(admin, seed, rec["id"]).status_code == 200
        if ids is pkr:
            assert _prepare(admin, seed, rec["id"]).status_code == 201
    summary = admin.get(
        f"/api/v1/procurement/suppliers/{seed['supplier_id']}/reconciliation-summary",
        params=_params(seed),
    )
    assert summary.status_code == 200, summary.text
    body = summary.json()
    assert [row["currency"] for row in body["currencies"]] == ["PKR", "USD"]
    by_currency = {row["currency"]: row for row in body["currencies"]}
    assert Decimal(by_currency["PKR"]["approved_reconciliation_amount"]) == Decimal("1000000.00")
    assert Decimal(by_currency["USD"]["approved_reconciliation_amount"]) == Decimal("1000000.00")
    assert Decimal(by_currency["PKR"]["prepared_settlement_amount"]) == Decimal("1000000.00")
    assert Decimal(by_currency["USD"]["prepared_settlement_amount"]) == Decimal("0.00")
    assert {row["currency"] for row in body["contracts"]} == {"PKR", "USD"}
    assert len(body["purchase_orders"]) == 2
    assert len(body["reconciliations"]) == 2
    assert all(row["actual_payments_status"] == "not_implemented" for row in body["currencies"])


def test_multiple_lines_products_and_suppliers_are_reconciled_separately(
    db_settings, db_engine
) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    today = _today()
    session = seed["factory"]()
    try:
        context = seed["context"]
        contract = contracts.handle_create_contract(
            session,
            context,
            branch_id=seed["branch_id"],
            supplier_party_id=seed["supplier_id"],
            contract_date=today,
            effective_date=today - timedelta(days=30),
            expiry_date=today + timedelta(days=365),
            currency="PKR",
        )
        line1 = contracts.handle_add_contract_line(
            session,
            context,
            contract_id=contract.id,
            product_id=seed["product_id"],
            contracted_quantity="10000",
            unit_id=seed["kg_id"],
            price_basis_quantity="1",
            price_basis_unit_id=seed["kg_id"],
            unit_price="100",
        )
        line2 = contracts.handle_add_contract_line(
            session,
            context,
            contract_id=contract.id,
            product_id=seed["other_product_id"],
            contracted_quantity="5000",
            unit_id=seed["kg_id"],
            price_basis_quantity="1",
            price_basis_unit_id=seed["kg_id"],
            unit_price="200",
        )
        contracts.handle_submit_contract(session, context, contract_id=contract.id)
        contracts.handle_approve_contract(session, context, contract_id=contract.id)
        po = purchase_orders.handle_create_purchase_order(
            session,
            context,
            branch_id=seed["branch_id"],
            supplier_party_id=seed["supplier_id"],
            contract_id=contract.id,
            order_date=today,
            currency="PKR",
        )
        po_line1 = purchase_orders.handle_add_purchase_order_line(
            session,
            context,
            po_id=po.id,
            product_id=seed["product_id"],
            contract_line_id=line1.id,
            ordered_quantity="10000",
            unit_id=seed["kg_id"],
            price_basis_quantity="1",
            price_basis_unit_id=seed["kg_id"],
            unit_price="100",
        )
        po_line2 = purchase_orders.handle_add_purchase_order_line(
            session,
            context,
            po_id=po.id,
            product_id=seed["other_product_id"],
            contract_line_id=line2.id,
            ordered_quantity="5000",
            unit_id=seed["kg_id"],
            price_basis_quantity="1",
            price_basis_unit_id=seed["kg_id"],
            unit_price="200",
        )
        purchase_orders.handle_submit_purchase_order(session, context, po_id=po.id)
        purchase_orders.handle_approve_purchase_order(session, context, po_id=po.id)
        purchase_orders.handle_issue_purchase_order(session, context, po_id=po.id)
        multi = {
            "contract_id": contract.id,
            "contract_line1": line1.id,
            "contract_line2": line2.id,
            "po_id": po.id,
            "po_line1": po_line1.id,
            "po_line2": po_line2.id,
        }
    finally:
        session.close()
    parameter_ids, spec_id = _create_spec(admin, seed, contract_id=multi["contract_id"])
    first = _finalized_inspection(
        admin,
        seed,
        vehicle="P35-MULTI1",
        parameter_ids=parameter_ids,
        spec_id=spec_id,
        values={str(parameter_ids[0]): "14"},
        contract_id=multi["contract_id"],
        po_id=multi["po_id"],
        po_line_id=multi["po_line1"],
        product_id=seed["product_id"],
        loaded="18000",
        empty="8000",
    )
    second = _finalized_inspection(
        admin,
        seed,
        vehicle="P35-MULTI2",
        parameter_ids=parameter_ids,
        spec_id=spec_id,
        values={str(parameter_ids[0]): "14"},
        contract_id=multi["contract_id"],
        po_id=multi["po_id"],
        po_line_id=multi["po_line2"],
        product_id=seed["other_product_id"],
        loaded="13000",
        empty="8000",
    )
    _posted_receipt(admin, seed, first["inspection_id"])
    _posted_receipt(admin, seed, second["inspection_id"])
    created = _create_reconciliation(admin, seed, po_id=multi["po_id"])
    rec_id = created.json()["id"]
    assert _calculate(admin, seed, rec_id).status_code == 200
    body = _breakdown(admin, seed, rec_id).json()
    assert len(body["lines"]) == 2
    assert {line["product_id"] for line in body["lines"]} == {
        str(seed["product_id"]),
        str(seed["other_product_id"]),
    }
    amounts = {
        line["product_id"]: Decimal(line["proposed_payable_amount"]) for line in body["lines"]
    }
    assert amounts[str(seed["product_id"])] == Decimal("1000000.00")
    assert amounts[str(seed["other_product_id"])] == Decimal("1000000.00")
    assert Decimal(body["calculation"]["proposed_payable_amount"]) == Decimal("2000000.00")
    draft_contract = admin.get(
        f"/api/v1/procurement/contracts/{multi['contract_id']}/reconciliation-summary",
        params=_params(seed),
    )
    assert draft_contract.status_code == 200, draft_contract.text
    contract_body = draft_contract.json()
    assert contract_body["draft_reconciliation_count"] == 1
    assert Decimal(contract_body["draft_reconciliation_amount"]) == Decimal("2000000.00")
    assert contract_body["approved_reconciliation_count"] == 0
    assert Decimal(contract_body["approved_reconciliation_amount"]) == Decimal("0.00")
    assert contract_body["actual_payments_amount"] is None
    assert contract_body["actual_payments_status"] == "not_implemented"
    assert len(contract_body["lines"]) == 2
    contract_lines_by_id = {line["contract_line_id"]: line for line in contract_body["lines"]}
    line_a = contract_lines_by_id[str(multi["contract_line1"])]
    line_b = contract_lines_by_id[str(multi["contract_line2"])]
    assert Decimal(line_a["contracted_quantity_kg"]) == Decimal("10000")
    assert Decimal(line_a["posted_inventory_quantity_kg"]) == Decimal("10000")
    assert Decimal(line_a["commercial_payable_quantity_kg"]) == Decimal("10000")
    assert Decimal(line_a["remaining_contractual_quantity_kg"]) == Decimal("0")
    assert Decimal(line_a["outstanding_quantity_kg"]) == Decimal("0")
    assert Decimal(line_a["over_received_quantity_kg"]) == Decimal("0")
    assert Decimal(line_a["proposed_payable_amount"]) == Decimal("1000000.00")
    assert Decimal(line_b["contracted_quantity_kg"]) == Decimal("5000")
    assert Decimal(line_b["posted_inventory_quantity_kg"]) == Decimal("5000")
    assert Decimal(line_b["proposed_payable_amount"]) == Decimal("1000000.00")
    assert line_a["reconciliation_ids"] == [rec_id]
    assert contract_body["discrepancies"]["total_count"] == 0
    assert contract_body["settlement_preparation_ids"] == []
    assert _approve(admin, seed, rec_id).status_code == 200
    assert _prepare(admin, seed, rec_id).status_code == 201
    approved_contract = admin.get(
        f"/api/v1/procurement/contracts/{multi['contract_id']}/reconciliation-summary",
        params=_params(seed),
    ).json()
    assert approved_contract["approved_reconciliation_count"] == 1
    assert Decimal(approved_contract["approved_reconciliation_amount"]) == Decimal("2000000.00")
    assert approved_contract["draft_reconciliation_count"] == 0
    assert approved_contract["prepared_settlement_count"] == 1
    assert Decimal(approved_contract["prepared_settlement_amount"]) == Decimal("2000000.00")
    assert len(approved_contract["settlement_preparation_ids"]) == 1
    assert approved_contract["reconciliations"][0]["reconciliation_id"] == rec_id
    assert (
        approved_contract["reconciliations"][0]["settlement_preparation_ids"]
        == approved_contract["settlement_preparation_ids"]
    )
    first_summary = admin.get(
        f"/api/v1/procurement/suppliers/{seed['supplier_id']}/reconciliation-summary",
        params=_params(seed),
    ).json()
    assert Decimal(first_summary["currencies"][0]["approved_reconciliation_amount"]) == Decimal(
        "2000000.00"
    )

    other_ids = _create_commitment(
        seed,
        supplier_id=seed["other_supplier_id"],
        contracted="10000",
        ordered="10000",
        unit_price="50",
    )
    other_parameters, other_spec = _create_spec(admin, seed, contract_id=other_ids["contract_id"])
    other_delivery = _finalized_inspection(
        admin,
        seed,
        vehicle="P35-SUP2",
        parameter_ids=other_parameters,
        spec_id=other_spec,
        values={str(other_parameters[0]): "14"},
        contract_id=other_ids["contract_id"],
        po_id=other_ids["po_id"],
        po_line_id=other_ids["po_line_id"],
        supplier_id=seed["other_supplier_id"],
        loaded="18000",
        empty="8000",
    )
    _posted_receipt(admin, seed, other_delivery["inspection_id"])
    other_rec = _create_reconciliation(admin, seed, po_id=other_ids["po_id"]).json()
    assert _calculate(admin, seed, other_rec["id"]).status_code == 200
    assert _approve(admin, seed, other_rec["id"]).status_code == 200
    other_contract = admin.get(
        f"/api/v1/procurement/contracts/{other_ids['contract_id']}/reconciliation-summary",
        params=_params(seed),
    )
    assert other_contract.status_code == 200, other_contract.text
    other_contract_body = other_contract.json()
    assert Decimal(other_contract_body["approved_reconciliation_amount"]) == Decimal("500000.00")
    assert Decimal(other_contract_body["lines"][0]["posted_inventory_quantity_kg"]) == Decimal(
        "10000"
    )
    assert Decimal(other_contract_body["lines"][0]["proposed_payable_amount"]) == Decimal(
        "500000.00"
    )
    first_after = admin.get(
        f"/api/v1/procurement/suppliers/{seed['supplier_id']}/reconciliation-summary",
        params=_params(seed),
    ).json()
    assert Decimal(first_after["currencies"][0]["approved_reconciliation_amount"]) == Decimal(
        "2000000.00"
    )
    second_summary = admin.get(
        f"/api/v1/procurement/suppliers/{seed['other_supplier_id']}/reconciliation-summary",
        params=_params(seed),
    ).json()
    assert Decimal(second_summary["currencies"][0]["approved_reconciliation_amount"]) == Decimal(
        "500000.00"
    )
    assert second_summary["contracts"][0]["contract_id"] == str(other_ids["contract_id"])


# --- Authorization, tenant isolation, spoofing -------------------------------


def test_authorization_tenant_isolation_and_spoofing(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    reader = _client(db_settings, seed["reader"])
    settlement_reader = _client(db_settings, seed["settlement_reader"])
    nobody = _client(db_settings, seed["nobody"])
    other = _client(db_settings, seed["other_admin"])
    ids = _create_commitment(seed, contracted="15000", ordered="15000")
    parameter_ids, spec_id = _create_spec(admin, seed, contract_id=ids["contract_id"])
    delivery = _finalized_inspection(
        admin,
        seed,
        vehicle="P35-AUTH",
        parameter_ids=parameter_ids,
        spec_id=spec_id,
        values={str(parameter_ids[0]): "17"},
        contract_id=ids["contract_id"],
        po_id=ids["po_id"],
        po_line_id=ids["po_line_id"],
    )
    _posted_receipt(admin, seed, delivery["inspection_id"])
    spoof = _create_reconciliation(
        admin,
        seed,
        po_id=ids["po_id"],
        status="approved",
        organization_id=str(seed["other_org_id"]),
    )
    assert spoof.status_code == 422, spoof.text
    created = _create_reconciliation(admin, seed, po_id=ids["po_id"])
    assert created.status_code == 201, created.text
    rec_id = created.json()["id"]
    assert _calculate(admin, seed, rec_id).status_code == 200
    body = _breakdown(admin, seed, rec_id).json()
    assert len(body["discrepancies"]) == 1
    discrepancy_id = body["discrepancies"][0]["id"]
    assert body["discrepancies"][0]["discrepancy_type"] == "under_receipt"

    assert (
        nobody.get("/api/v1/procurement/reconciliations", params=_params(seed)).status_code == 403
    )
    assert (
        reader.get("/api/v1/procurement/reconciliations", params=_params(seed)).status_code == 200
    )
    assert (
        reader.get(
            f"/api/v1/procurement/reconciliations/{rec_id}", params=_params(seed)
        ).status_code
        == 200
    )
    assert (
        reader.get(
            f"/api/v1/procurement/reconciliations/{rec_id}/breakdown",
            params=_params(seed),
        ).status_code
        == 200
    )
    assert (
        reader.post(
            "/api/v1/procurement/reconciliations",
            params=_params(seed),
            json={"scope_type": "purchase_order", "purchase_order_id": str(ids["po_id"])},
        ).status_code
        == 403
    )
    assert (
        reader.post(
            f"/api/v1/procurement/reconciliations/{rec_id}/calculate",
            params=_params(seed),
        ).status_code
        == 403
    )
    assert (
        reader.post(
            f"/api/v1/procurement/reconciliations/{rec_id}/approve",
            params=_params(seed),
        ).status_code
        == 403
    )
    assert (
        reader.post(
            f"/api/v1/procurement/reconciliations/{rec_id}/settlement-preparations",
            params=_params(seed),
            json={},
        ).status_code
        == 403
    )

    # Cross-tenant reads/writes are indistinguishable from missing resources.
    assert (
        other.get(
            f"/api/v1/procurement/reconciliations/{rec_id}",
            params={"org_id": str(seed["other_org_id"])},
        ).status_code
        == 404
    )
    assert (
        other.get(
            f"/api/v1/procurement/reconciliations/{rec_id}/breakdown",
            params={"org_id": str(seed["other_org_id"])},
        ).status_code
        == 404
    )
    assert (
        other.post(
            f"/api/v1/procurement/reconciliations/{rec_id}/approve",
            params={"org_id": str(seed["other_org_id"])},
        ).status_code
        == 404
    )
    assert (
        other.post(
            f"/api/v1/procurement/reconciliations/{rec_id}/settlement-preparations",
            params={"org_id": str(seed["other_org_id"])},
            json={},
        ).status_code
        == 404
    )
    assert (
        other.get(
            "/api/v1/procurement/reconciliations",
            params={"org_id": str(seed["other_org_id"])},
        ).json()
        == []
    )
    assert (
        other.get(
            "/api/v1/procurement/settlement-preparations",
            params={"org_id": str(seed["other_org_id"])},
        ).json()
        == []
    )
    summary_url = f"/api/v1/procurement/suppliers/{seed['supplier_id']}/reconciliation-summary"
    assert (
        other.get(
            summary_url,
            params={"org_id": str(seed["other_org_id"])},
        ).status_code
        == 404
    )
    assert (
        other.get(
            f"/api/v1/procurement/contracts/{ids['contract_id']}/reconciliation-summary",
            params={"org_id": str(seed["other_org_id"])},
        ).status_code
        == 404
    )
    cross_create = _create_reconciliation(
        other,
        {"org_id": seed["other_org_id"]},
        po_id=ids["po_id"],
    )
    assert cross_create.status_code == 404, cross_create.text
    cross_contract = _create_reconciliation(
        other,
        {"org_id": seed["other_org_id"]},
        scope_type="contract",
        contract_id=ids["contract_id"],
    )
    assert cross_contract.status_code == 404, cross_contract.text

    # Settlement-only readers see summaries but only approved breakdowns.
    assert (
        settlement_reader.get(
            f"/api/v1/procurement/suppliers/{seed['supplier_id']}/reconciliation-summary",
            params=_params(seed),
        ).status_code
        == 200
    )
    assert (
        settlement_reader.get(
            f"/api/v1/procurement/reconciliations/{rec_id}/breakdown",
            params=_params(seed),
        ).status_code
        == 403
    )
    # Authorization for discrepancy resolution and settlement cancellation.
    assert (
        reader.post(
            f"/api/v1/procurement/reconciliations/{rec_id}/discrepancies/{discrepancy_id}/resolve",
            params=_params(seed),
            json={"reason": "Not allowed"},
        ).status_code
        == 403
    )
    assert (
        other.post(
            f"/api/v1/procurement/reconciliations/{rec_id}/discrepancies/{discrepancy_id}/resolve",
            params={"org_id": str(seed["other_org_id"])},
            json={"reason": "Cross tenant"},
        ).status_code
        == 404
    )
    assert _approve(admin, seed, rec_id).status_code == 200
    prep = _prepare(admin, seed, rec_id)
    assert prep.status_code == 201, prep.text
    prep_id = prep.json()["id"]
    approved_breakdown = settlement_reader.get(
        f"/api/v1/procurement/reconciliations/{rec_id}/breakdown",
        params=_params(seed),
    )
    assert approved_breakdown.status_code == 200, approved_breakdown.text
    assert len(approved_breakdown.json()["receipts"]) == 1
    assert _prepare(reader, seed, rec_id).status_code == 403
    assert (
        reader.post(
            f"/api/v1/procurement/settlement-preparations/{prep_id}/cancel",
            params=_params(seed),
            json={"reason": "Denied"},
        ).status_code
        == 403
    )
    assert (
        other.get(
            f"/api/v1/procurement/settlement-preparations/{prep_id}",
            params={"org_id": str(seed["other_org_id"])},
        ).status_code
        == 404
    )
    assert (
        other.post(
            f"/api/v1/procurement/settlement-preparations/{prep_id}/cancel",
            params={"org_id": str(seed["other_org_id"])},
            json={"reason": "Cross tenant"},
        ).status_code
        == 404
    )
    # Strict request schemas reject actor/tenant/status smuggling.
    spoof_prepare = admin.post(
        f"/api/v1/procurement/reconciliations/{rec_id}/settlement-preparations",
        params=_params(seed),
        json={"proposed_payable_amount": "1", "status": "paid"},
    )
    assert spoof_prepare.status_code == 422, spoof_prepare.text
    spoof_resolve = admin.post(
        f"/api/v1/procurement/reconciliations/{rec_id}/discrepancies/{uuid7()}/resolve",
        params=_params(seed),
        json={"reason": "x", "resolved_by_id": str(seed["admin_id"])},
    )
    assert spoof_resolve.status_code == 422, spoof_resolve.text


# --- DB guards and rollback boundaries --------------------------------------


def test_database_immutability_and_constraint_guards(
    db_settings, db_engine, privileged_engine
) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    ids = _create_commitment(seed, contracted="15000", ordered="15000")
    parameter_ids, spec_id = _create_spec(admin, seed, contract_id=ids["contract_id"])
    delivery = _finalized_inspection(
        admin,
        seed,
        vehicle="P35-DB",
        parameter_ids=parameter_ids,
        spec_id=spec_id,
        values={str(parameter_ids[0]): "14"},
        contract_id=ids["contract_id"],
        po_id=ids["po_id"],
        po_line_id=ids["po_line_id"],
    )
    _posted_receipt(admin, seed, delivery["inspection_id"])
    rec = _create_reconciliation(admin, seed, po_id=ids["po_id"]).json()
    rec_id = rec["id"]
    assert _calculate(admin, seed, rec_id).status_code == 200
    breakdown = _breakdown(admin, seed, rec_id).json()
    calc_id = breakdown["calculation"]["id"]
    line_id = breakdown["lines"][0]["id"]
    receipt_row_id = breakdown["receipts"][0]["id"]
    adjustment_id = breakdown["adjustments"][0]["id"]
    discrepancy_id = breakdown["discrepancies"][0]["id"]
    assert _approve(admin, seed, rec_id).status_code == 200
    prep = _prepare(admin, seed, rec_id).json()
    prep_id = prep["id"]

    checks = [
        (
            "UPDATE procurement.reconciliation_calculation "
            "SET proposed_payable_amount = 1 WHERE id = :id",
            {"id": calc_id},
            "23514",
            "42501",
        ),
        (
            "DELETE FROM procurement.reconciliation_line WHERE id = :id",
            {"id": line_id},
            "23514",
            "42501",
        ),
        (
            "UPDATE procurement.reconciliation_receipt SET source_snapshot = '{}' WHERE id = :id",
            {"id": receipt_row_id},
            "23514",
            "42501",
        ),
        (
            "UPDATE procurement.reconciliation_adjustment "
            "SET deduction_quantity = 0 WHERE id = :id",
            {"id": adjustment_id},
            "23514",
            "42501",
        ),
        (
            "UPDATE procurement.reconciliation_discrepancy "
            "SET description = 'tampered' WHERE id = :id",
            {"id": discrepancy_id},
            "23514",
            "23514",
        ),
        (
            "UPDATE procurement.reconciliation SET reconciliation_number = 'BAD' WHERE id = :id",
            {"id": rec_id},
            "23514",
            "23514",
        ),
        (
            "UPDATE procurement.reconciliation SET status = 'draft' WHERE id = :id",
            {"id": rec_id},
            "23514",
            "23514",
        ),
        (
            "DELETE FROM procurement.reconciliation WHERE id = :id",
            {"id": rec_id},
            "23514",
            "42501",
        ),
        (
            "UPDATE procurement.settlement_preparation "
            "SET proposed_payable_amount = 0 WHERE id = :id",
            {"id": prep_id},
            "23514",
            "23514",
        ),
        (
            "DELETE FROM procurement.settlement_preparation WHERE id = :id",
            {"id": prep_id},
            "23514",
            "42501",
        ),
    ]
    for sql, params, expected, runtime_expected in checks:
        for target, wanted in (
            (privileged_engine, expected),
            (db_engine, runtime_expected),
        ):
            with pytest.raises(sa.exc.DBAPIError) as caught, target.begin() as conn:
                conn.execute(sa.text(sql), params)
            assert getattr(caught.value.orig, "sqlstate", None) == wanted, sql
    # Duplicate discrepancy key is rejected by the unique constraint for the runtime role.
    with pytest.raises(sa.exc.DBAPIError) as caught, db_engine.begin() as conn:
        conn.execute(
            sa.text(
                "INSERT INTO procurement.reconciliation_discrepancy "
                "(id, organization_id, branch_id, reconciliation_id, calculation_id, "
                " calculation_line_id, source_receipt_id, discrepancy_key, "
                " discrepancy_type, severity, description, expected_value, "
                " actual_value, difference, value_unit, status, version) "
                "SELECT :new_id, organization_id, branch_id, reconciliation_id, "
                " calculation_id, calculation_line_id, source_receipt_id, "
                " discrepancy_key, discrepancy_type, severity, description, "
                " expected_value, actual_value, difference, value_unit, 'open', 0 "
                "FROM procurement.reconciliation_discrepancy WHERE id = :id"
            ),
            {"new_id": uuid7(), "id": discrepancy_id},
        )
    assert getattr(caught.value.orig, "sqlstate", None) == "23505"
    # Cross-table snapshot guards reject mismatched currency/amount/value text.
    with pytest.raises(sa.exc.DBAPIError) as caught, db_engine.begin() as conn:
        conn.execute(
            sa.text(
                "INSERT INTO procurement.reconciliation_calculation "
                "(id, organization_id, branch_id, reconciliation_id, version_no, "
                " supplier_party_id, contract_id, purchase_order_id, currency, "
                " source_fingerprint, gross_commercial_amount, "
                " approved_adjustment_amount, proposed_payable_amount, "
                " source_snapshot, calculated_at, calculated_by_id) "
                "SELECT :new_id, organization_id, branch_id, reconciliation_id, 99, "
                " supplier_party_id, contract_id, purchase_order_id, 'USD', "
                " source_fingerprint, gross_commercial_amount, "
                " approved_adjustment_amount, proposed_payable_amount, "
                " source_snapshot, calculated_at, calculated_by_id "
                "FROM procurement.reconciliation_calculation WHERE id = :id"
            ),
            {"new_id": uuid7(), "id": calc_id},
        )
    assert getattr(caught.value.orig, "sqlstate", None) == "23514"
    with pytest.raises(sa.exc.DBAPIError) as caught, db_engine.begin() as conn:
        conn.execute(
            sa.text(
                "INSERT INTO procurement.reconciliation_discrepancy "
                "(id, organization_id, branch_id, reconciliation_id, calculation_id, "
                " calculation_line_id, source_receipt_id, discrepancy_key, "
                " discrepancy_type, severity, description, expected_value, "
                " actual_value, difference, value_unit, value_kind, status, version) "
                "SELECT :new_id, organization_id, branch_id, reconciliation_id, "
                " calculation_id, calculation_line_id, source_receipt_id, "
                " :new_key, discrepancy_type, severity, description, '0', "
                " 'not-a-number', '0', 'KG', 'numeric', 'open', 0 "
                "FROM procurement.reconciliation_discrepancy WHERE id = :id"
            ),
            {"new_id": uuid7(), "new_key": f"bad-numeric-{uuid7()}", "id": discrepancy_id},
        )
    assert getattr(caught.value.orig, "sqlstate", None) == "23514"
    with pytest.raises(sa.exc.DBAPIError) as caught, db_engine.begin() as conn:
        conn.execute(
            sa.text(
                "INSERT INTO procurement.settlement_preparation "
                "(id, organization_id, branch_id, preparation_number, "
                " reconciliation_id, calculation_id, supplier_party_id, contract_id, "
                " purchase_order_id, currency, status, gross_commercial_amount, "
                " approved_adjustment_amount, proposed_payable_amount, approved_at, "
                " approved_by_id, supporting_snapshot, notes, prepared_at, "
                " prepared_by_id, version) "
                "SELECT :new_id, organization_id, branch_id, :new_number, "
                " reconciliation_id, calculation_id, supplier_party_id, contract_id, "
                " purchase_order_id, currency, 'prepared', gross_commercial_amount, "
                " gross_commercial_amount - 1.00, 1.00, approved_at, "
                " approved_by_id, supporting_snapshot, notes, prepared_at, "
                " prepared_by_id, 0 "
                "FROM procurement.settlement_preparation WHERE id = :id"
            ),
            {
                "new_id": uuid7(),
                "new_number": f"SP-BAD-{uuid7().hex[:12]}",
                "id": prep_id,
            },
        )
    assert getattr(caught.value.orig, "sqlstate", None) == "23514"


def test_rollback_boundaries_for_p3_5_operations(db_settings, db_engine, monkeypatch) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    ids = _create_commitment(seed, contracted="15000", ordered="15000")
    parameter_ids, spec_id = _create_spec(admin, seed, contract_id=ids["contract_id"])
    delivery = _finalized_inspection(
        admin,
        seed,
        vehicle="P35-ROLL",
        parameter_ids=parameter_ids,
        spec_id=spec_id,
        values={str(parameter_ids[0]): "14"},
        contract_id=ids["contract_id"],
        po_id=ids["po_id"],
        po_line_id=ids["po_line_id"],
    )
    _posted_receipt(admin, seed, delivery["inspection_id"])
    created = _create_reconciliation(admin, seed, po_id=ids["po_id"])
    rec_id = UUID(created.json()["id"])

    original_recon_audit = reconciliation_commands._audit_reconciliation
    original_disc_audit = reconciliation_commands._audit_discrepancy
    original_settlement_audit = reconciliation_commands._audit_settlement

    def fail_recon_on(action):
        def inner(*args, **kwargs):
            if kwargs.get("action") == action:
                raise RuntimeError(f"simulated audit failure: {action}")
            return original_recon_audit(*args, **kwargs)

        return inner

    # Calculation persistence failure rolls back calculation/lines/discrepancies.
    monkeypatch.setattr(
        reconciliation_commands,
        "_audit_reconciliation",
        fail_recon_on("procurement.reconciliation.calculated"),
    )
    session = seed["factory"]()
    try:
        with pytest.raises(RuntimeError, match="simulated audit failure"):
            reconciliation_commands.handle_calculate_reconciliation(
                session, seed["context"], reconciliation_id=rec_id
            )
        session.rollback()
    finally:
        session.close()
    session = seed["factory"]()
    try:
        row = session.get(Reconciliation, rec_id)
        assert row is not None
        assert row.status == "draft"
        assert row.version == 0
        assert (
            session.execute(
                select(ReconciliationCalculation).where(
                    ReconciliationCalculation.reconciliation_id == rec_id
                )
            )
            .scalars()
            .all()
            == []
        )
        assert (
            session.execute(
                select(ReconciliationLine).where(
                    ReconciliationLine.organization_id == seed["org_id"]
                )
            )
            .scalars()
            .all()
            == []
        )
        assert (
            session.execute(
                select(AuditEvent).where(
                    AuditEvent.org_id == seed["org_id"],
                    AuditEvent.action == "procurement.reconciliation.calculated",
                )
            )
            .scalars()
            .all()
            == []
        )
    finally:
        session.close()

    # Approval failure leaves calculated state and no approved audit.
    monkeypatch.setattr(reconciliation_commands, "_audit_reconciliation", original_recon_audit)
    assert _calculate(admin, seed, rec_id).status_code == 200
    calc = _breakdown(admin, seed, rec_id).json()
    discrepancy_id = UUID(calc["discrepancies"][0]["id"])
    monkeypatch.setattr(
        reconciliation_commands,
        "_audit_reconciliation",
        fail_recon_on("procurement.reconciliation.approved"),
    )
    session = seed["factory"]()
    try:
        with pytest.raises(RuntimeError, match="simulated audit failure"):
            reconciliation_commands.handle_approve_reconciliation(
                session, seed["context"], reconciliation_id=rec_id
            )
        session.rollback()
    finally:
        session.close()
    session = seed["factory"]()
    try:
        row = session.get(Reconciliation, rec_id)
        assert row is not None
        assert row.status == "calculated"
        assert row.approved_at is None
        assert row.approved_calculation_id is None
        assert (
            session.execute(
                select(AuditEvent).where(
                    AuditEvent.org_id == seed["org_id"],
                    AuditEvent.action == "procurement.reconciliation.approved",
                )
            )
            .scalars()
            .all()
            == []
        )
    finally:
        session.close()

    # Discrepancy resolution failure leaves discrepancy open.
    monkeypatch.setattr(reconciliation_commands, "_audit_reconciliation", original_recon_audit)

    def fail_disc(*args, **kwargs):
        raise RuntimeError("simulated discrepancy audit failure")

    monkeypatch.setattr(reconciliation_commands, "_audit_discrepancy", fail_disc)
    session = seed["factory"]()
    try:
        with pytest.raises(RuntimeError, match="simulated discrepancy audit failure"):
            reconciliation_commands.handle_resolve_discrepancy(
                session,
                seed["context"],
                reconciliation_id=rec_id,
                discrepancy_id=discrepancy_id,
                reason="Should roll back",
            )
        session.rollback()
    finally:
        session.close()
    session = seed["factory"]()
    try:
        disc = session.get(ReconciliationDiscrepancy, discrepancy_id)
        assert disc is not None
        assert disc.status == "open"
        assert disc.resolution_reason is None
        assert disc.resolved_by_id is None
        assert disc.version == 0
    finally:
        session.close()

    # Settlement preparation failure leaves no preparation or audit row.
    monkeypatch.setattr(reconciliation_commands, "_audit_discrepancy", original_disc_audit)
    resolved = admin.post(
        f"/api/v1/procurement/reconciliations/{rec_id}/discrepancies/{discrepancy_id}/resolve",
        params=_params(seed),
        json={"reason": "Accepted warning", "evidence_reference": "EV-1"},
        headers={"Idempotency-Key": f"res-{uuid7()}"},
    )
    assert resolved.status_code == 200, resolved.text
    assert _approve(admin, seed, rec_id).status_code == 200

    def fail_settlement(*args, **kwargs):
        raise RuntimeError("simulated settlement audit failure")

    monkeypatch.setattr(reconciliation_commands, "_audit_settlement", fail_settlement)
    session = seed["factory"]()
    try:
        with pytest.raises(RuntimeError, match="simulated settlement audit failure"):
            reconciliation_commands.handle_prepare_settlement(
                session, seed["context"], reconciliation_id=rec_id
            )
        session.rollback()
    finally:
        session.close()
    session = seed["factory"]()
    try:
        assert (
            session.execute(
                select(SettlementPreparation).where(
                    SettlementPreparation.organization_id == seed["org_id"]
                )
            )
            .scalars()
            .all()
            == []
        )
        assert (
            session.execute(
                select(AuditEvent).where(
                    AuditEvent.org_id == seed["org_id"],
                    AuditEvent.action == "procurement.settlement_preparation.prepared",
                )
            )
            .scalars()
            .all()
            == []
        )
        assert (
            session.execute(
                select(ReconciliationAdjustment).where(
                    ReconciliationAdjustment.organization_id == seed["org_id"]
                )
            )
            .scalars()
            .all()
            != []
        )
    finally:
        session.close()
    monkeypatch.setattr(reconciliation_commands, "_audit_settlement", original_settlement_audit)
    # After rollback, a fresh preparation succeeds with a clean sequence.
    prepared = _prepare(admin, seed, rec_id)
    assert prepared.status_code == 201, prepared.text
    assert prepared.json()["status"] == "prepared"


def test_db_guards_block_cross_reconciliation_approval_and_resolved_insert(
    db_settings, db_engine
) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    first = _create_commitment(seed, contracted="15000", ordered="15000")
    first_spec = _create_spec(admin, seed, contract_id=first["contract_id"])
    first_delivery = _finalized_inspection(
        admin,
        seed,
        vehicle="P35-GUARD1",
        parameter_ids=first_spec[0],
        spec_id=first_spec[1],
        values={str(first_spec[0][0]): "14"},
        contract_id=first["contract_id"],
        po_id=first["po_id"],
        po_line_id=first["po_line_id"],
    )
    _posted_receipt(admin, seed, first_delivery["inspection_id"])
    rec1_id = _create_reconciliation(admin, seed, po_id=first["po_id"]).json()["id"]
    assert _calculate(admin, seed, rec1_id).status_code == 200
    body1 = _breakdown(admin, seed, rec1_id).json()
    calc1_id = body1["calculation"]["id"]
    discrepancy1 = body1["discrepancies"][0]

    second = _create_commitment(seed, contracted="15000", ordered="15000")
    second_spec = _create_spec(admin, seed, contract_id=second["contract_id"])
    second_delivery = _finalized_inspection(
        admin,
        seed,
        vehicle="P35-GUARD2",
        parameter_ids=second_spec[0],
        spec_id=second_spec[1],
        values={str(second_spec[0][0]): "14"},
        contract_id=second["contract_id"],
        po_id=second["po_id"],
        po_line_id=second["po_line_id"],
    )
    _posted_receipt(admin, seed, second_delivery["inspection_id"])
    rec2_id = _create_reconciliation(admin, seed, po_id=second["po_id"]).json()["id"]
    assert _calculate(admin, seed, rec2_id).status_code == 200
    calc2_id = _breakdown(admin, seed, rec2_id).json()["calculation"]["id"]

    session = seed["factory"]()
    try:
        with pytest.raises(sa.exc.DBAPIError) as caught, session.begin_nested():
            session.execute(
                sa.text(
                    "UPDATE procurement.reconciliation "
                    "SET status = 'approved', approved_at = now(), "
                    "approved_by_id = :user, approved_calculation_id = :calc "
                    "WHERE id = :rec"
                ),
                {
                    "user": seed["admin_id"],
                    "calc": calc2_id,
                    "rec": rec1_id,
                },
            )
        assert getattr(caught.value.orig, "sqlstate", None) == "23514"
        session.rollback()
    finally:
        session.close()

    session = seed["factory"]()
    try:
        with pytest.raises(sa.exc.DBAPIError) as caught, session.begin_nested():
            session.execute(
                sa.text(
                    "INSERT INTO procurement.reconciliation_discrepancy "
                    "(id, organization_id, branch_id, reconciliation_id, calculation_id, "
                    " calculation_line_id, source_receipt_id, discrepancy_key, discrepancy_type, "
                    " severity, description, expected_value, actual_value, difference, "
                    " value_unit, value_kind, status, resolution_reason, resolved_at, "
                    " resolved_by_id, version) "
                    "SELECT gen_random_uuid(), organization_id, branch_id, reconciliation_id, "
                    " calculation_id, calculation_line_id, source_receipt_id, "
                    " 'guard-bad-resolved', 'source_evidence_invalid', severity, description, "
                    " expected_value, actual_value, difference, value_unit, value_kind, "
                    " 'resolved', 'bypass', now(), :user, 0 "
                    "FROM procurement.reconciliation_discrepancy WHERE id = :id"
                ),
                {"user": seed["admin_id"], "id": discrepancy1["id"]},
            )
        assert getattr(caught.value.orig, "sqlstate", None) == "23514"
        session.rollback()
    finally:
        session.close()

    session = seed["factory"]()
    try:
        with pytest.raises(sa.exc.DBAPIError) as caught, session.begin_nested():
            session.execute(
                sa.text(
                    "INSERT INTO procurement.gate_entry "
                    "(id, organization_id, branch_id, gate_entry_number, "
                    " vehicle_registration_display, vehicle_registration_normalized, "
                    " supplier_party_id, contract_id, status, version, created_by_id, "
                    " updated_by_id) "
                    "VALUES (gen_random_uuid(), :org, :branch, 'GE-CROSS', 'X-1', 'X1', "
                    " :supplier, :contract, 'registered', 0, :user, :user)"
                ),
                {
                    "org": seed["org_id"],
                    "branch": seed["other_branch_id"],
                    "supplier": seed["supplier_id"],
                    "contract": first["contract_id"],
                    "user": seed["admin_id"],
                },
            )
        assert getattr(caught.value.orig, "sqlstate", None) == "23503"
        session.rollback()
    finally:
        session.close()
    assert calc1_id is not None
