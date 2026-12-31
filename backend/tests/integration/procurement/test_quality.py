"""P3.3 HTTP + DB integration tests for quality inspection and deductions.

Real PostgreSQL. Marker db/security. These verify the central invariant:
P3.2 physical net load is immutable evidence, P3.3 computes a deterministic
quality-adjusted commercial quantity, and a finalized quality decision is
acceptance evidence only — never a purchase receipt, inventory movement, or
supplier payable.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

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
from pyrb.modules.procurement.infrastructure.quality_models import (
    QualityDecision,
    QualityInspection,
)
from pyrb.modules.procurement.infrastructure.weighbridge_models import (
    WeighbridgeStation,
    WeighbridgeTicket,
)
from pyrb.platform.audit.models import AuditEvent
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = [pytest.mark.db, pytest.mark.security]
PASSWORD = "p33-api-password"


def _uniq(prefix: str) -> str:
    return f"{prefix}{uuid7().hex[-12:].upper()}"


def _today():
    return datetime.now(UTC).date()


def _add_user(session, org_id, codes):
    user = User(
        id=uuid7(),
        login_identity=f"p33-{uuid7()}@example.com",
        password_hash=hash_password(PASSWORD),
        display_name="P33 API",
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
            login_identity=f"seed33-{uuid7()}@example.com",
            password_hash=hash_password(PASSWORD),
            display_name="Seed",
            is_active=True,
        )
        session.add(actor)
        session.flush()
        org = Organization(id=uuid7(), code=_uniq("P33"), name="P33 Org", status="active")
        other_org = Organization(id=uuid7(), code=_uniq("P3X"), name="Other Org", status="active")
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
        for party_id, role_code in (
            (supplier.id, "supplier"),
            (supplier_b.id, "supplier"),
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
        session.add_all([product, other_product, kg, station])
        session.flush()
        all_codes = frozenset(code for code, _ in pperms.PERMISSIONS)
        admin = _add_user(session, org.id, all_codes)
        finalizer_codes = frozenset(
            {
                pperms.QUALITY_SPECIFICATIONS_READ,
                pperms.QUALITY_INSPECTIONS_READ,
                pperms.QUALITY_INSPECTIONS_CREATE,
                pperms.QUALITY_INSPECTIONS_RECORD,
                pperms.QUALITY_INSPECTIONS_EVALUATE,
                pperms.QUALITY_INSPECTIONS_FINALIZE,
                pperms.QUALITY_INSPECTIONS_REINSPECT,
                pperms.QUALITY_INSPECTIONS_VOID,
                pperms.QUALITY_OPERATIONS_READ,
            }
        )
        finalizer = _add_user(session, org.id, finalizer_codes)
        reader = _add_user(
            session,
            org.id,
            frozenset(
                {
                    pperms.QUALITY_SPECIFICATIONS_READ,
                    pperms.QUALITY_INSPECTIONS_READ,
                    pperms.QUALITY_OPERATIONS_READ,
                }
            ),
        )
        other_admin = _add_user(session, other_org.id, all_codes)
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
            "other_product_id": other_product.id,
            "kg_id": kg.id,
            "station_id": station.id,
            "admin": admin.login_identity,
            "admin_id": admin.id,
            "finalizer": finalizer.login_identity,
            "finalizer_id": finalizer.id,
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


def _register_gate(client, seed, *, vehicle, supplier_id=None, **overrides) -> UUID:
    payload = {
        "branch_id": str(seed["branch_id"]),
        "vehicle_registration": vehicle,
        "transporter_party_id": str(seed["transporter_id"]),
        "expected_product_id": str(seed["product_id"]),
    }
    if supplier_id is not None:
        payload["supplier_party_id"] = str(supplier_id)
    for key, value in overrides.items():
        if value is None:
            payload.pop(key, None)
        else:
            payload[key] = str(value) if isinstance(value, UUID) else value
    r = client.post(
        "/api/v1/procurement/gate-entries",
        params=_params(seed),
        json=payload,
        headers={"Idempotency-Key": f"ge-{uuid7()}"},
    )
    assert r.status_code == 201, r.text
    return UUID(r.json()["id"])


def _create_ticket(client, seed, gate_entry_id) -> UUID:
    r = client.post(
        "/api/v1/procurement/tickets",
        params=_params(seed),
        json={"gate_entry_id": str(gate_entry_id), "station_id": str(seed["station_id"])},
        headers={"Idempotency-Key": f"wt-{uuid7()}"},
    )
    assert r.status_code == 201, r.text
    return UUID(r.json()["id"])


def _record_measurement(client, seed, ticket_id, role, weight) -> None:
    r = client.post(
        f"/api/v1/procurement/tickets/{ticket_id}/measurements",
        params=_params(seed),
        json={
            "measurement_role": role,
            "weight_value": str(weight),
            "unit_id": str(seed["kg_id"]),
            "measured_at": datetime.now(UTC).isoformat(),
        },
        headers={"Idempotency-Key": f"meas-{uuid7()}"},
    )
    assert r.status_code == 201, r.text


def _finalize_ticket(client, seed, ticket_id) -> dict:
    r = client.post(
        f"/api/v1/procurement/tickets/{ticket_id}/finalize",
        params=_params(seed),
        json={},
        headers={"Idempotency-Key": f"fin-{uuid7()}"},
    )
    assert r.status_code == 200, r.text
    return r.json()


def _finalized_delivery(
    client,
    seed,
    *,
    vehicle,
    supplier_id=None,
    loaded="18000",
    empty="8000",
    **gate_overrides,
) -> tuple[UUID, UUID]:
    gate_id = _register_gate(
        client,
        seed,
        vehicle=vehicle,
        supplier_id=supplier_id or seed["supplier_id"],
        **gate_overrides,
    )
    ticket_id = _create_ticket(client, seed, gate_id)
    _record_measurement(client, seed, ticket_id, "loaded", loaded)
    _record_measurement(client, seed, ticket_id, "empty", empty)
    _finalize_ticket(client, seed, ticket_id)
    return gate_id, ticket_id


def _create_parameter(client, seed, *, code="MOISTURE", name="Moisture") -> UUID:
    r = client.post(
        "/api/v1/procurement/quality-parameters",
        params=_params(seed),
        json={"code": code, "name": name},
    )
    assert r.status_code == 201, r.text
    return UUID(r.json()["id"])


def _create_policy(
    client,
    seed,
    *,
    code="MOISTURE-DIRECT",
    policy_type="moisture_direct_percentage_point",
    parameter_id,
    reference_value=None,
    calculation_basis="original_net_load",
    fixed_mass_kg=None,
    tare_per_package_kg=None,
    affects="commercial_quantity",
    branch_id=None,
    approve=True,
    activate=True,
) -> UUID:
    payload = {
        "code": code,
        "policy_type": policy_type,
        "calculation_basis": calculation_basis,
        "effective_from": (_today() - timedelta(days=1)).isoformat(),
        "effective_to": (_today() + timedelta(days=365)).isoformat(),
        "parameter_id": None if parameter_id is None else str(parameter_id),
        "reference_value": reference_value,
        "fixed_mass_kg": fixed_mass_kg,
        "tare_per_package_kg": tare_per_package_kg,
        "affects": affects,
        "branch_id": None if branch_id is None else str(branch_id),
    }
    r = client.post(
        "/api/v1/procurement/quality-deduction-policies",
        params=_params(seed),
        json=payload,
    )
    assert r.status_code == 201, r.text
    policy_id = UUID(r.json()["id"])
    if approve:
        r = client.post(
            f"/api/v1/procurement/quality-deduction-policies/{policy_id}/approve",
            params=_params(seed),
        )
        assert r.status_code == 200, r.text
        if activate:
            r = client.post(
                f"/api/v1/procurement/quality-deduction-policies/{policy_id}/activate",
                params=_params(seed),
            )
            assert r.status_code == 200, r.text
    return policy_id


def _create_spec(
    client,
    seed,
    *,
    code="PADDY-STD",
    requirements=None,
    packaging_policy_id=None,
    contract_id=None,
    product_id=None,
    branch_id=None,
    approve=True,
    activate=True,
) -> UUID:
    payload = {
        "code": code,
        "effective_from": (_today() - timedelta(days=1)).isoformat(),
        "effective_to": (_today() + timedelta(days=365)).isoformat(),
        "contract_id": None if contract_id is None else str(contract_id),
        "product_id": None if product_id is None else str(product_id),
        "branch_id": None if branch_id is None else str(branch_id),
        "packaging_policy_id": None if packaging_policy_id is None else str(packaging_policy_id),
        "requirements": requirements or [],
    }
    r = client.post(
        "/api/v1/procurement/quality-specifications",
        params=_params(seed),
        json=payload,
    )
    assert r.status_code == 201, r.text
    spec_id = UUID(r.json()["specification"]["id"])
    if approve:
        r = client.post(
            f"/api/v1/procurement/quality-specifications/{spec_id}/approve",
            params=_params(seed),
        )
        assert r.status_code == 200, r.text
        if activate:
            r = client.post(
                f"/api/v1/procurement/quality-specifications/{spec_id}/activate",
                params=_params(seed),
            )
            assert r.status_code == 200, r.text
    return spec_id


def _default_setup(client, seed, *, reference="14", rejection=None, max_acceptable=None, suffix=""):
    parameter_id = _create_parameter(
        client, seed, code=f"MOISTURE{suffix}", name=f"Moisture {suffix}"
    )
    policy_id = _create_policy(
        client,
        seed,
        code=f"M-DIRECT{suffix}",
        parameter_id=parameter_id,
        reference_value=reference,
    )
    requirement = {
        "parameter_id": str(parameter_id),
        "required": True,
        "deduction_policy_id": str(policy_id),
    }
    if rejection is not None:
        requirement["rejection_threshold"] = rejection
    if max_acceptable is not None:
        requirement["max_acceptable"] = max_acceptable
    spec_id = _create_spec(
        client,
        seed,
        code=f"PADDY{suffix}",
        product_id=seed["product_id"],
        requirements=[requirement],
    )
    return {"parameter_id": parameter_id, "policy_id": policy_id, "specification_id": spec_id}


def _create_inspection(client, seed, ticket_id, spec_id=None, **extra) -> UUID:
    payload = {"weighbridge_ticket_id": str(ticket_id)}
    if spec_id is not None:
        payload["specification_id"] = str(spec_id)
    for key, value in extra.items():
        payload[key] = str(value) if isinstance(value, UUID) else value
    r = client.post(
        "/api/v1/procurement/quality-inspections",
        params=_params(seed),
        json=payload,
        headers={"Idempotency-Key": f"qi-{uuid7()}"},
    )
    assert r.status_code == 201, r.text
    return UUID(r.json()["id"])


def _add_sample(client, seed, inspection_id) -> UUID:
    r = client.post(
        f"/api/v1/procurement/quality-inspections/{inspection_id}/samples",
        params=_params(seed),
        json={},
        headers={"Idempotency-Key": f"qs-{uuid7()}"},
    )
    assert r.status_code == 201, r.text
    return UUID(r.json()["id"])


def _record_obs(client, seed, inspection_id, sample_id, parameter_id, value="18") -> dict:
    r = client.post(
        f"/api/v1/procurement/quality-inspections/{inspection_id}/observations",
        params=_params(seed),
        json={
            "sample_id": str(sample_id),
            "parameter_id": str(parameter_id),
            "value": str(value),
        },
        headers={"Idempotency-Key": f"qo-{uuid7()}"},
    )
    assert r.status_code == 201, r.text
    return r.json()


def _evaluate(client, seed, inspection_id, packaging_quantity=None, key=None) -> dict:
    payload = {}
    if packaging_quantity is not None:
        payload["packaging_quantity"] = packaging_quantity
    r = client.post(
        f"/api/v1/procurement/quality-inspections/{inspection_id}/evaluate",
        params=_params(seed),
        json=payload,
        headers={"Idempotency-Key": key or f"qe-{uuid7()}"},
    )
    assert r.status_code == 201, r.text
    return r.json()


def _finalize_decision(
    client,
    seed,
    inspection_id,
    *,
    outcome="accepted",
    reason=None,
    override_reason=None,
    key=None,
):
    payload = {"outcome": outcome}
    if reason is not None:
        payload["reason"] = reason
    if override_reason is not None:
        payload["override_reason"] = override_reason
    return client.post(
        f"/api/v1/procurement/quality-inspections/{inspection_id}/finalize",
        params=_params(seed),
        json=payload,
        headers={"Idempotency-Key": key or f"qd-{uuid7()}"},
    )


def _ready_inspection(client, seed, ticket_id, setup, *, value="18", spec_id=None):
    inspection_id = _create_inspection(
        client, seed, ticket_id, spec_id or setup["specification_id"]
    )
    sample_id = _add_sample(client, seed, inspection_id)
    _record_obs(client, seed, inspection_id, sample_id, setup["parameter_id"], value)
    return inspection_id, sample_id


def _approved_contract_po(seed, *, supplier_id, product_ids=None):
    from pyrb.modules.iam.application.authorization import AuthorizationContext
    from pyrb.modules.procurement.application.commands import contracts, purchase_orders

    factory = seed["factory"]
    org_id = seed["org_id"]
    branch_id = seed["branch_id"]
    products = product_ids or [seed["product_id"]]
    today = _today()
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
        contract_lines = []
        for product_id in products:
            contract_lines.append(
                contracts.handle_add_contract_line(
                    session,
                    context,
                    contract_id=contract.id,
                    product_id=product_id,
                    contracted_quantity="10000",
                    unit_id=seed["kg_id"],
                    price_basis_quantity="1",
                    price_basis_unit_id=seed["kg_id"],
                    unit_price="100",
                )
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
        po_lines = []
        for product_id, contract_line in zip(products, contract_lines, strict=True):
            po_lines.append(
                purchase_orders.handle_add_purchase_order_line(
                    session,
                    context,
                    po_id=po.id,
                    product_id=product_id,
                    contract_line_id=contract_line.id,
                    ordered_quantity="8000",
                    unit_id=seed["kg_id"],
                    price_basis_quantity="1",
                    price_basis_unit_id=seed["kg_id"],
                    unit_price="100",
                )
            )
        purchase_orders.handle_submit_purchase_order(session, context, po_id=po.id)
        purchase_orders.handle_approve_purchase_order(session, context, po_id=po.id)
        purchase_orders.handle_issue_purchase_order(session, context, po_id=po.id)
        session.commit()
        return contract.id, po.id, po_lines[0].id
    finally:
        session.close()


# --- Specification lifecycle and boundaries ---------------------------------


def test_specification_and_policy_lifecycle_and_audit(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    parameter_id = _create_parameter(admin, seed)
    policy_id = _create_policy(admin, seed, parameter_id=parameter_id, reference_value="14")
    spec_id = _create_spec(
        admin,
        seed,
        product_id=seed["product_id"],
        requirements=[
            {
                "parameter_id": str(parameter_id),
                "max_acceptable": "15",
                "rejection_threshold": "20",
                "required": True,
                "deduction_policy_id": str(policy_id),
            }
        ],
    )
    detail = admin.get(
        f"/api/v1/procurement/quality-specifications/{spec_id}", params=_params(seed)
    )
    assert detail.status_code == 200, detail.text
    body = detail.json()
    assert body["specification"]["status"] == "active"
    assert body["specification"]["requirement_count"] == 1
    assert len(body["requirements"]) == 1
    patch = admin.patch(
        f"/api/v1/procurement/quality-specifications/{spec_id}",
        params=_params(seed),
        json={"description": "silent rewrite"},
    )
    assert patch.status_code == 409, patch.text
    new_version = admin.post(
        f"/api/v1/procurement/quality-specifications/{spec_id}/new-version",
        params=_params(seed),
    )
    assert new_version.status_code == 201, new_version.text
    assert new_version.json()["specification"]["spec_version"] == 2
    assert new_version.json()["specification"]["status"] == "draft"
    retire_policy = admin.post(
        f"/api/v1/procurement/quality-deduction-policies/{policy_id}/retire",
        params=_params(seed),
        json={"reason": "obsolete"},
    )
    assert retire_policy.status_code == 409, retire_policy.text
    assert "procurement.deduction_policy_in_use" in retire_policy.text
    session = seed["factory"]()
    try:
        actions = {
            row[0]
            for row in session.execute(
                select(AuditEvent.action).where(
                    AuditEvent.org_id == seed["org_id"],
                    AuditEvent.action.like("procurement.quality%"),
                )
            ).all()
        }
        assert {
            "procurement.quality_parameter.created",
            "procurement.quality_deduction_policy.created",
            "procurement.quality_deduction_policy.approved",
            "procurement.quality_deduction_policy.activated",
            "procurement.quality_specification.created",
            "procurement.quality_specification.approved",
            "procurement.quality_specification.activated",
        } <= actions
    finally:
        session.close()


def test_policy_dry_matter_rejects_zero_denominator(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    parameter_id = _create_parameter(admin, seed)
    r = admin.post(
        "/api/v1/procurement/quality-deduction-policies",
        params=_params(seed),
        json={
            "code": "DRY-BAD",
            "policy_type": "dry_matter_equivalent",
            "calculation_basis": "original_net_load",
            "effective_from": (_today() - timedelta(days=1)).isoformat(),
            "parameter_id": str(parameter_id),
            "reference_value": "100",
        },
    )
    assert r.status_code == 422, r.text
    assert "procurement.invalid_percentage" in r.text


# --- Scenarios A/B/C/R: evaluation and acceptance ---------------------------


def test_scenario_a_b_c_and_r_evaluation_results(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    for idx, (obs, expected_deduction, expected_adjusted) in enumerate(
        [
            ("14", "0.000000000000", "10000.000000000000"),
            ("18", "400.000000000000", "9600.000000000000"),
        ]
    ):
        setup = _default_setup(admin, seed, suffix=str(idx))
        _gate, ticket_id = _finalized_delivery(admin, seed, vehicle=f"QA-{idx}-{uuid7().hex[-4:]}")
        inspection_id, _ = _ready_inspection(admin, seed, ticket_id, setup, value=obs)
        evaluation = _evaluate(admin, seed, inspection_id)
        assert evaluation["evaluation"]["physical_net_load"] == "10000.000000000000"
        assert evaluation["evaluation"]["total_deduction"] == expected_deduction
        assert evaluation["evaluation"]["quality_adjusted_quantity"] == expected_adjusted
        assert evaluation["evaluation"]["recommendation"] == "accepted"
        assert len(evaluation["deduction_lines"]) == 1
        assert evaluation["deduction_lines"][0]["deduction_amount"] == expected_deduction
        decision = _finalize_decision(admin, seed, inspection_id, outcome="accepted")
        assert decision.status_code == 201, decision.text
        assert decision.json()["outcome"] == "accepted"
        assert decision.json()["evaluation_id"] == evaluation["evaluation"]["id"]
        session = seed["factory"]()
        try:
            ticket = session.get(WeighbridgeTicket, ticket_id)
            assert Decimal(ticket.net_load_weight) == Decimal("10000.000000000000")
        finally:
            session.close()

    parameter_id = _create_parameter(admin, seed, code="MOISTURE-C", name="Moisture C")
    policy_id = _create_policy(
        admin,
        seed,
        code="M-DRY",
        policy_type="dry_matter_equivalent",
        parameter_id=parameter_id,
        reference_value="14",
    )
    spec_id = _create_spec(
        admin,
        seed,
        code="PADDY-DRY",
        product_id=seed["product_id"],
        requirements=[{"parameter_id": str(parameter_id), "deduction_policy_id": str(policy_id)}],
    )
    _gate, ticket_id = _finalized_delivery(admin, seed, vehicle="QC-TRUCK")
    inspection_id = _create_inspection(admin, seed, ticket_id, spec_id)
    sample_id = _add_sample(admin, seed, inspection_id)
    _record_obs(admin, seed, inspection_id, sample_id, parameter_id, "18")
    evaluation = _evaluate(admin, seed, inspection_id)
    assert evaluation["evaluation"]["total_deduction"] == "465.116279069767"
    assert evaluation["evaluation"]["quality_adjusted_quantity"] == "9534.883720930233"
    assert evaluation["evaluation"]["total_deduction"] != "400.000000000000"


def test_scenario_d_independent_and_sequential_specifications(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    param_a = _create_parameter(admin, seed, code="IMP-A", name="Impurity A")
    param_b = _create_parameter(admin, seed, code="IMP-B", name="Impurity B")
    policy_a = _create_policy(
        admin,
        seed,
        code="IMP-POL-A",
        policy_type="impurity_percentage",
        parameter_id=param_a,
        calculation_basis="original_net_load",
    )
    for label, basis, expected_deduction, expected_adjusted in [
        ("IND", "original_net_load", "600.000000000000", "9400.000000000000"),
        ("SEQ", "remaining_after_previous", "592.000000000000", "9408.000000000000"),
    ]:
        policy_b = _create_policy(
            admin,
            seed,
            code=f"IMP-POL-B-{label}",
            policy_type="impurity_percentage",
            parameter_id=param_b,
            calculation_basis=basis,
        )
        spec_id = _create_spec(
            admin,
            seed,
            code=f"PADDY-{label}",
            product_id=seed["product_id"],
            requirements=[
                {"parameter_id": str(param_a), "deduction_policy_id": str(policy_a)},
                {"parameter_id": str(param_b), "deduction_policy_id": str(policy_b)},
            ],
        )
        _gate, ticket_id = _finalized_delivery(admin, seed, vehicle=f"QD-{label}")
        inspection_id = _create_inspection(admin, seed, ticket_id, spec_id)
        sample_id = _add_sample(admin, seed, inspection_id)
        _record_obs(admin, seed, inspection_id, sample_id, param_a, "4")
        _record_obs(admin, seed, inspection_id, sample_id, param_b, "2")
        evaluation = _evaluate(admin, seed, inspection_id)
        assert evaluation["evaluation"]["total_deduction"] == expected_deduction
        assert evaluation["evaluation"]["quality_adjusted_quantity"] == expected_adjusted


# --- Scenario E: excessive moisture rejection and override control ----------


def test_scenario_e_rejection_prevents_ordinary_acceptance(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    finalizer = _client(db_settings, seed["finalizer"])
    setup = _default_setup(admin, seed, rejection="20", suffix="E")
    _gate, ticket_id = _finalized_delivery(admin, seed, vehicle="QE-TRUCK")
    inspection_id = _create_inspection(finalizer, seed, ticket_id, setup["specification_id"])
    sample_id = _add_sample(finalizer, seed, inspection_id)
    _record_obs(finalizer, seed, inspection_id, sample_id, setup["parameter_id"], "25")
    evaluation = _evaluate(finalizer, seed, inspection_id)
    assert evaluation["evaluation"]["recommendation"] == "rejected"
    assert evaluation["evaluation"]["mandatory_rejection"] is True
    observations = finalizer.get(
        f"/api/v1/procurement/quality-inspections/{inspection_id}/observations",
        params=_params(seed),
    )
    assert observations.status_code == 200
    assert observations.json()[0]["observed_value"] == "25.000000"
    denied = _finalize_decision(
        finalizer, seed, inspection_id, outcome="accepted", reason="manager said so"
    )
    assert denied.status_code == 403, denied.text
    rejected = _finalize_decision(
        finalizer, seed, inspection_id, outcome="rejected", reason="Moisture too high"
    )
    assert rejected.status_code == 201, rejected.text
    assert rejected.json()["outcome"] == "rejected"
    session = seed["factory"]()
    try:
        ticket = session.get(WeighbridgeTicket, ticket_id)
        assert ticket.status == "finalized"
        decision = session.execute(
            select(QualityDecision).where(QualityDecision.inspection_id == inspection_id)
        ).scalar_one()
        assert decision.reason == "Moisture too high"
    finally:
        session.close()


def test_override_requires_permission_reason_and_preserves_recommendation(
    db_settings, db_engine
) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    finalizer = _client(db_settings, seed["finalizer"])
    setup = _default_setup(admin, seed, rejection="20", suffix="O")
    _gate, ticket_id = _finalized_delivery(admin, seed, vehicle="QO-TRUCK")
    inspection_id = _create_inspection(finalizer, seed, ticket_id, setup["specification_id"])
    sample_id = _add_sample(finalizer, seed, inspection_id)
    _record_obs(finalizer, seed, inspection_id, sample_id, setup["parameter_id"], "25")
    _evaluate(finalizer, seed, inspection_id)
    no_reason = _finalize_decision(admin, seed, inspection_id, outcome="accepted")
    assert no_reason.status_code == 422, no_reason.text
    assert "procurement.override_not_authorized" in no_reason.text
    accepted = _finalize_decision(
        admin,
        seed,
        inspection_id,
        outcome="accepted",
        override_reason="Supervisor approved exceptional intake",
    )
    assert accepted.status_code == 201, accepted.text
    body = accepted.json()
    assert body["outcome"] == "accepted"
    assert body["calculated_recommendation"] == "rejected"
    assert body["is_override"] is True
    assert body["override_reason"] == "Supervisor approved exceptional intake"
    assert body["override_authorized_by_id"] == str(seed["admin_id"])
    evaluation = admin.get(
        f"/api/v1/procurement/quality-inspections/{inspection_id}/evaluation",
        params=_params(seed),
    )
    assert evaluation.status_code == 200
    assert evaluation.json()["evaluation"]["recommendation"] == "rejected"


# --- Scenario F: missing moisture reading -----------------------------------


def test_scenario_f_missing_moisture_prevents_evaluation_and_finalization(
    db_settings, db_engine
) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    setup = _default_setup(admin, seed, suffix="F")
    _gate, ticket_id = _finalized_delivery(admin, seed, vehicle="QF-TRUCK")
    inspection_id = _create_inspection(admin, seed, ticket_id, setup["specification_id"])
    _add_sample(admin, seed, inspection_id)
    r = admin.post(
        f"/api/v1/procurement/quality-inspections/{inspection_id}/evaluate",
        params=_params(seed),
        json={},
        headers={"Idempotency-Key": f"qe-{uuid7()}"},
    )
    assert r.status_code == 422, r.text
    assert "procurement.missing_required_observation" in r.text
    assert "MOISTURE" in r.text
    finalize = _finalize_decision(admin, seed, inspection_id, outcome="accepted")
    assert finalize.status_code == 409, finalize.text
    session = seed["factory"]()
    try:
        inspection = session.get(QualityInspection, inspection_id)
        assert inspection.status != "finalized"
        assert (
            session.execute(
                select(func.count())
                .select_from(QualityDecision)
                .where(QualityDecision.inspection_id == inspection_id)
            ).scalar_one()
            == 0
        )
    finally:
        session.close()


# --- Scenario G: reinspection and single authoritative decision ------------


def test_scenario_g_reinspection_preserves_original_and_one_authoritative_decision(
    db_settings, db_engine
) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    setup = _default_setup(admin, seed, rejection="20", suffix="G")
    _gate, ticket_id = _finalized_delivery(admin, seed, vehicle="QG-TRUCK")
    original_id = _create_inspection(admin, seed, ticket_id, setup["specification_id"])
    sample_id = _add_sample(admin, seed, original_id)
    _record_obs(admin, seed, original_id, sample_id, setup["parameter_id"], "25")
    _evaluate(admin, seed, original_id)
    first = _finalize_decision(
        admin, seed, original_id, outcome="rejected", reason="Excess moisture"
    )
    assert first.status_code == 201, first.text
    first_decision_id = first.json()["id"]
    reinspect = admin.post(
        f"/api/v1/procurement/quality-inspections/{original_id}/reinspect",
        params=_params(seed),
        json={"reason": "Resample requested by supervisor"},
        headers={"Idempotency-Key": f"qr-{uuid7()}"},
    )
    assert reinspect.status_code == 201, reinspect.text
    replacement_id = UUID(reinspect.json()["id"])
    assert reinspect.json()["reinspects_inspection_id"] == str(original_id)
    assert reinspect.json()["reinspection_reason"] == "Resample requested by supervisor"
    original = admin.get(
        f"/api/v1/procurement/quality-inspections/{original_id}", params=_params(seed)
    )
    assert original.status_code == 200
    assert original.json()["status"] == "superseded"
    assert original.json()["superseded_by_inspection_id"] == str(replacement_id)
    old_decision = admin.get(
        f"/api/v1/procurement/quality-inspections/{original_id}/decision",
        params=_params(seed),
    )
    assert old_decision.status_code == 200
    assert old_decision.json()["outcome"] == "rejected"
    assert old_decision.json()["is_authoritative"] is False
    new_sample = _add_sample(admin, seed, replacement_id)
    _record_obs(admin, seed, replacement_id, new_sample, setup["parameter_id"], "14")
    evaluation = _evaluate(admin, seed, replacement_id)
    assert evaluation["evaluation"]["recommendation"] == "accepted"
    second = _finalize_decision(admin, seed, replacement_id, outcome="accepted")
    assert second.status_code == 201, second.text
    assert second.json()["is_authoritative"] is True
    assert second.json()["id"] != first_decision_id
    session = seed["factory"]()
    try:
        decisions = (
            session.execute(
                select(QualityDecision).where(QualityDecision.weighbridge_ticket_id == ticket_id)
            )
            .scalars()
            .all()
        )
        assert len(decisions) == 2
        assert sum(1 for row in decisions if row.is_authoritative) == 1
        assert next(row for row in decisions if row.is_authoritative).inspection_id == (
            replacement_id
        )
    finally:
        session.close()


# --- Scenario H: historical policy change -----------------------------------


def test_scenario_h_historical_policy_version_remains_reproducible(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    setup = _default_setup(admin, seed, suffix="H")
    _gate, ticket_id = _finalized_delivery(admin, seed, vehicle="QH-TRUCK")
    inspection_id, _ = _ready_inspection(admin, seed, ticket_id, setup, value="18")
    evaluation = _evaluate(admin, seed, inspection_id)
    assert evaluation["evaluation"]["total_deduction"] == "400.000000000000"
    decision = _finalize_decision(admin, seed, inspection_id, outcome="accepted")
    assert decision.status_code == 201, decision.text
    evaluation_before = evaluation["evaluation"]
    lines_before = evaluation["deduction_lines"]
    new_policy = admin.post(
        f"/api/v1/procurement/quality-deduction-policies/{setup['policy_id']}/new-version",
        params=_params(seed),
    )
    assert new_policy.status_code == 201, new_policy.text
    policy_v2_id = UUID(new_policy.json()["id"])
    assert new_policy.json()["policy_version"] == 2
    patch = admin.patch(
        f"/api/v1/procurement/quality-deduction-policies/{policy_v2_id}",
        params=_params(seed),
        json={"reference_value": "13"},
    )
    assert patch.status_code == 200, patch.text
    for action in ("approve", "activate"):
        r = admin.post(
            f"/api/v1/procurement/quality-deduction-policies/{policy_v2_id}/{action}",
            params=_params(seed),
        )
        assert r.status_code == 200, r.text
    after = admin.get(
        f"/api/v1/procurement/quality-inspections/{inspection_id}/evaluation",
        params=_params(seed),
    )
    assert after.status_code == 200
    assert after.json()["evaluation"] == evaluation_before
    assert after.json()["deduction_lines"] == lines_before
    historical = admin.get(
        f"/api/v1/procurement/quality-inspections/{inspection_id}/decision",
        params=_params(seed),
    )
    assert historical.status_code == 200
    assert historical.json()["evaluation_id"] == evaluation_before["id"]
    # Recompute a new evaluation under the still-active specification v1/policy v1
    # after policy v2 exists and is active: identical deterministic result.
    _gate2, ticket2 = _finalized_delivery(admin, seed, vehicle="QH-REPRO")
    repro_id, _ = _ready_inspection(admin, seed, ticket2, setup, value="18")
    reproduced = _evaluate(admin, seed, repro_id)
    assert reproduced["evaluation"]["total_deduction"] == "400.000000000000"
    assert reproduced["evaluation"]["calculation_version"] == "p3.3-v1"


# --- Scenario I: ticket voiding ---------------------------------------------


def test_scenario_i_ticket_voiding_removes_downstream_eligibility(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    setup = _default_setup(admin, seed, suffix="I")
    _gate, ticket_id = _finalized_delivery(admin, seed, vehicle="QI-TRUCK")
    inspection_id, _ = _ready_inspection(admin, seed, ticket_id, setup, value="18")
    _evaluate(admin, seed, inspection_id)
    decision = _finalize_decision(admin, seed, inspection_id, outcome="accepted")
    assert decision.status_code == 201, decision.text
    eligible_before = admin.get(
        "/api/v1/procurement/quality-operations/inspections",
        params={**_params(seed), "view": "eligible_for_receiving"},
    )
    assert eligible_before.status_code == 200
    assert str(inspection_id) in {item["id"] for item in eligible_before.json()}
    void = admin.post(
        f"/api/v1/procurement/tickets/{ticket_id}/void",
        params=_params(seed),
        json={"reason": "Weight ticket invalidated"},
        headers={"Idempotency-Key": f"void-{uuid7()}"},
    )
    assert void.status_code == 200, void.text
    eligible_after = admin.get(
        "/api/v1/procurement/quality-operations/inspections",
        params={**_params(seed), "view": "eligible_for_receiving"},
    )
    assert eligible_after.status_code == 200
    assert str(inspection_id) not in {item["id"] for item in eligible_after.json()}
    history = admin.get(
        f"/api/v1/procurement/quality-inspections/{inspection_id}/decision",
        params=_params(seed),
    )
    assert history.status_code == 200
    assert history.json()["outcome"] == "accepted"
    assert history.json()["is_authoritative"] is False
    assert history.json()["superseded_at"] is not None
    new_inspection = admin.post(
        "/api/v1/procurement/quality-inspections",
        params=_params(seed),
        json={"weighbridge_ticket_id": str(ticket_id)},
        headers={"Idempotency-Key": f"qi-{uuid7()}"},
    )
    assert new_inspection.status_code == 409, new_inspection.text
    assert "procurement.ticket_not_eligible" in new_inspection.text


# --- Scenario J/K/Q: references and isolation -------------------------------


def test_scenario_j_supplier_mismatch_rejected(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    setup = _default_setup(admin, seed, suffix="J")
    _gate, ticket_id = _finalized_delivery(
        admin, seed, vehicle="QJ-TRUCK", supplier_id=seed["supplier_id"]
    )
    r = admin.post(
        "/api/v1/procurement/quality-inspections",
        params=_params(seed),
        json={
            "weighbridge_ticket_id": str(ticket_id),
            "specification_id": str(setup["specification_id"]),
            "supplier_party_id": str(seed["supplier_b_id"]),
        },
        headers={"Idempotency-Key": f"qi-{uuid7()}"},
    )
    assert r.status_code == 422, r.text
    assert "procurement.reference_invalid" in r.text


def test_scenario_k_cross_organization_specification_rejected(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    other = _client(db_settings, seed["other_admin"])
    setup = _default_setup(admin, seed, suffix="K")
    _gate, ticket_id = _finalized_delivery(admin, seed, vehicle="QK-TRUCK")
    inspection_id = _create_inspection(admin, seed, ticket_id, setup["specification_id"])
    other_params = {"org_id": str(seed["other_org_id"])}
    for path in (
        f"/api/v1/procurement/quality-specifications/{setup['specification_id']}",
        f"/api/v1/procurement/quality-deduction-policies/{setup['policy_id']}",
        f"/api/v1/procurement/quality-inspections/{inspection_id}",
        f"/api/v1/procurement/quality-inspections/{inspection_id}/detail",
    ):
        foreign = other.get(path, params=other_params)
        assert foreign.status_code == 404, (path, foreign.text)
    foreign_spec = other.post(
        "/api/v1/procurement/quality-specifications",
        params=other_params,
        json={
            "code": "FOREIGN-SPEC",
            "effective_from": (_today() - timedelta(days=1)).isoformat(),
            "effective_to": (_today() + timedelta(days=365)).isoformat(),
        },
    )
    assert foreign_spec.status_code == 201, foreign_spec.text
    foreign_spec_id = foreign_spec.json()["specification"]["id"]
    use_foreign = admin.post(
        "/api/v1/procurement/quality-inspections",
        params=_params(seed),
        json={
            "weighbridge_ticket_id": str(ticket_id),
            "specification_id": foreign_spec_id,
        },
        headers={"Idempotency-Key": f"qi-{uuid7()}"},
    )
    assert use_foreign.status_code == 404, use_foreign.text
    foreign_ticket = other.post(
        "/api/v1/procurement/quality-inspections",
        params=other_params,
        json={"weighbridge_ticket_id": str(ticket_id)},
        headers={"Idempotency-Key": f"qi-{uuid7()}"},
    )
    assert foreign_ticket.status_code == 404, foreign_ticket.text
    foreign_param = other.post(
        "/api/v1/procurement/quality-parameters",
        params=other_params,
        json={"code": "FOREIGN-PARAM", "name": "Foreign Param"},
    )
    assert foreign_param.status_code == 201, foreign_param.text
    foreign_policy = other.post(
        "/api/v1/procurement/quality-deduction-policies",
        params=other_params,
        json={
            "code": "FOREIGN-POLICY",
            "policy_type": "moisture_direct_percentage_point",
            "calculation_basis": "original_net_load",
            "effective_from": (_today() - timedelta(days=1)).isoformat(),
            "effective_to": (_today() + timedelta(days=365)).isoformat(),
            "parameter_id": foreign_param.json()["id"],
            "reference_value": "14",
        },
    )
    assert foreign_policy.status_code == 201, foreign_policy.text
    use_foreign_policy = admin.post(
        "/api/v1/procurement/quality-specifications",
        params=_params(seed),
        json={
            "code": "CROSS-ORG-POLICY",
            "effective_from": (_today() - timedelta(days=1)).isoformat(),
            "effective_to": (_today() + timedelta(days=365)).isoformat(),
            "requirements": [
                {
                    "parameter_id": str(setup["parameter_id"]),
                    "deduction_policy_id": foreign_policy.json()["id"],
                }
            ],
        },
    )
    assert use_foreign_policy.status_code == 404, use_foreign_policy.text


def test_branch_list_filters_include_organization_wide_documents(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    parameter_id = _create_parameter(admin, seed, code="MOIST-BR-SCOPE", name="Moisture scope")
    org_policy = _create_policy(
        admin, seed, code="POL-ORG", parameter_id=parameter_id, reference_value="14"
    )
    branch_policy = _create_policy(
        admin,
        seed,
        code="POL-BRANCH",
        parameter_id=parameter_id,
        reference_value="14",
        branch_id=seed["branch_id"],
    )
    other_policy = _create_policy(
        admin,
        seed,
        code="POL-OTHER",
        parameter_id=parameter_id,
        reference_value="14",
        branch_id=seed["other_branch_id"],
    )
    requirement = {
        "parameter_id": str(parameter_id),
        "deduction_policy_id": str(org_policy),
    }
    org_spec = _create_spec(admin, seed, code="SPEC-ORG", requirements=[requirement])
    branch_spec = _create_spec(
        admin,
        seed,
        code="SPEC-BRANCH",
        branch_id=seed["branch_id"],
        requirements=[requirement],
    )
    other_spec = _create_spec(
        admin,
        seed,
        code="SPEC-OTHER",
        branch_id=seed["other_branch_id"],
        requirements=[requirement],
    )
    policies = admin.get(
        "/api/v1/procurement/quality-deduction-policies",
        params={**_params(seed), "branch_id": str(seed["branch_id"]), "limit": 200},
    )
    assert policies.status_code == 200, policies.text
    policy_ids = {item["id"] for item in policies.json()}
    assert str(org_policy) in policy_ids
    assert str(branch_policy) in policy_ids
    assert str(other_policy) not in policy_ids
    specs = admin.get(
        "/api/v1/procurement/quality-specifications",
        params={**_params(seed), "branch_id": str(seed["branch_id"]), "limit": 200},
    )
    assert specs.status_code == 200, specs.text
    spec_ids = {item["id"] for item in specs.json()}
    assert str(org_spec) in spec_ids
    assert str(branch_spec) in spec_ids
    assert str(other_spec) not in spec_ids


def test_cross_branch_specification_scope(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    parameter_id = _create_parameter(admin, seed, code="MOIST-B2", name="Moisture B2")
    policy_id = _create_policy(
        admin, seed, code="M-B2", parameter_id=parameter_id, reference_value="14"
    )
    spec_id = _create_spec(
        admin,
        seed,
        code="PADDY-B2",
        branch_id=seed["other_branch_id"],
        requirements=[{"parameter_id": str(parameter_id), "deduction_policy_id": str(policy_id)}],
    )
    _gate, ticket_id = _finalized_delivery(admin, seed, vehicle="QB-TRUCK")
    r = admin.post(
        "/api/v1/procurement/quality-inspections",
        params=_params(seed),
        json={
            "weighbridge_ticket_id": str(ticket_id),
            "specification_id": str(spec_id),
        },
        headers={"Idempotency-Key": f"qi-{uuid7()}"},
    )
    assert r.status_code == 404, r.text


def test_scenario_q_multi_product_visit_rejected(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    contract_id, po_id, _line_id = _approved_contract_po(
        seed,
        supplier_id=seed["supplier_id"],
        product_ids=[seed["product_id"], seed["other_product_id"]],
    )
    gate_id = _register_gate(
        admin,
        seed,
        vehicle="QQ-TRUCK",
        supplier_id=seed["supplier_id"],
        contract_id=contract_id,
        purchase_order_id=po_id,
        expected_product_id=None,
    )
    ticket_id = _create_ticket(admin, seed, gate_id)
    _record_measurement(admin, seed, ticket_id, "loaded", "18000")
    _record_measurement(admin, seed, ticket_id, "empty", "8000")
    _finalize_ticket(admin, seed, ticket_id)
    setup = _default_setup(admin, seed, suffix="Q")
    r = admin.post(
        "/api/v1/procurement/quality-inspections",
        params=_params(seed),
        json={
            "weighbridge_ticket_id": str(ticket_id),
            "specification_id": str(setup["specification_id"]),
        },
        headers={"Idempotency-Key": f"qi-{uuid7()}"},
    )
    assert r.status_code == 409, r.text
    assert "procurement.multi_product_allocation_unsupported" in r.text


def test_unresolved_contract_delivery_requires_contract_specific_policy(
    db_settings, db_engine
) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    setup = _default_setup(admin, seed, suffix="CONTRACT")
    contract_id, po_id, line_id = _approved_contract_po(seed, supplier_id=seed["supplier_id"])
    gate_id = _register_gate(
        admin,
        seed,
        vehicle="QC-TRUCK",
        supplier_id=seed["supplier_id"],
        contract_id=contract_id,
        purchase_order_id=po_id,
        purchase_order_line_id=line_id,
    )
    ticket_id = _create_ticket(admin, seed, gate_id)
    _record_measurement(admin, seed, ticket_id, "loaded", "18000")
    _record_measurement(admin, seed, ticket_id, "empty", "8000")
    _finalize_ticket(admin, seed, ticket_id)
    missing = admin.post(
        "/api/v1/procurement/quality-inspections",
        params=_params(seed),
        json={"weighbridge_ticket_id": str(ticket_id)},
        headers={"Idempotency-Key": f"qi-{uuid7()}"},
    )
    assert missing.status_code == 409, missing.text
    assert "procurement.missing_quality_specification" in missing.text
    contract_spec = _create_spec(
        admin,
        seed,
        code="PADDY-CONTRACT",
        contract_id=contract_id,
        product_id=seed["product_id"],
        requirements=[
            {
                "parameter_id": str(setup["parameter_id"]),
                "deduction_policy_id": str(setup["policy_id"]),
            }
        ],
    )
    inspection_id = _create_inspection(admin, seed, ticket_id, contract_spec)
    assert isinstance(inspection_id, UUID)


# --- Scenario L: invalid calculation inputs ---------------------------------


def test_scenario_l_invalid_inputs_never_become_authoritative(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    setup = _default_setup(admin, seed, suffix="L")
    _gate, ticket_id = _finalized_delivery(admin, seed, vehicle="QL-TRUCK")
    inspection_id = _create_inspection(admin, seed, ticket_id, setup["specification_id"])
    sample_id = _add_sample(admin, seed, inspection_id)
    for bad in ("-1", "101", "18%", "NaN", "Infinity"):
        r = admin.post(
            f"/api/v1/procurement/quality-inspections/{inspection_id}/observations",
            params=_params(seed),
            json={
                "sample_id": str(sample_id),
                "parameter_id": str(setup["parameter_id"]),
                "value": bad,
            },
            headers={"Idempotency-Key": f"qo-{uuid7()}"},
        )
        assert r.status_code == 422, (bad, r.text)
        assert "procurement.invalid_percentage" in r.text
    fixed_param = _create_parameter(admin, seed, code="BAG", name="Bag")
    fixed_policy = _create_policy(
        admin,
        seed,
        code="FIXED-BAD",
        policy_type="fixed_mass_deduction",
        parameter_id=fixed_param,
        fixed_mass_kg="10001.000000000000",
    )
    fixed_spec = _create_spec(
        admin,
        seed,
        code="PADDY-FIXED",
        product_id=seed["product_id"],
        requirements=[{"parameter_id": str(fixed_param), "deduction_policy_id": str(fixed_policy)}],
    )
    _gate2, ticket2 = _finalized_delivery(admin, seed, vehicle="QL-2")
    inspection2 = _create_inspection(admin, seed, ticket2, fixed_spec)
    sample2 = _add_sample(admin, seed, inspection2)
    _record_obs(admin, seed, inspection2, sample2, fixed_param, "0")
    r = admin.post(
        f"/api/v1/procurement/quality-inspections/{inspection2}/evaluate",
        params=_params(seed),
        json={},
        headers={"Idempotency-Key": f"qe-{uuid7()}"},
    )
    assert r.status_code == 422, r.text
    assert "procurement.deduction_exceeds_basis" in r.text
    session = seed["factory"]()
    try:
        inspection = session.get(QualityInspection, inspection2)
        assert inspection.status != "finalized"
        assert inspection.current_evaluation_id is None
        assert (
            session.execute(
                select(func.count())
                .select_from(QualityDecision)
                .where(QualityDecision.inspection_id == inspection2)
            ).scalar_one()
            == 0
        )
    finally:
        session.close()


# --- Scenario O: idempotent duplicate finalization --------------------------


def test_scenario_o_duplicate_finalize_request_does_not_duplicate_decision(
    db_settings, db_engine
) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    setup = _default_setup(admin, seed, suffix="O2")
    _gate, ticket_id = _finalized_delivery(admin, seed, vehicle="QO2-TRUCK")
    inspection_id, _ = _ready_inspection(admin, seed, ticket_id, setup, value="18")
    _evaluate(admin, seed, inspection_id)
    key = f"final-{uuid7()}"
    first = _finalize_decision(admin, seed, inspection_id, outcome="accepted", key=key)
    assert first.status_code == 201, first.text
    second = _finalize_decision(admin, seed, inspection_id, outcome="accepted", key=key)
    assert second.status_code == 201, second.text
    assert second.json()["id"] == first.json()["id"]
    conflict = _finalize_decision(admin, seed, inspection_id, outcome="rejected", key=key)
    assert conflict.status_code == 409, conflict.text
    assert "procurement.idempotency_conflict" in conflict.text
    session = seed["factory"]()
    try:
        count = session.execute(
            select(func.count())
            .select_from(QualityDecision)
            .where(QualityDecision.inspection_id == inspection_id)
        ).scalar_one()
        assert count == 1
    finally:
        session.close()


# --- Scenario P: packaging adjustment and duplicate prevention --------------


def test_scenario_p_packaging_adjustment_preserves_physical_net_and_duplicate_rejected(
    db_settings, db_engine
) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    param = _create_parameter(admin, seed, code="MOIST-P", name="Moisture P")
    policy = _create_policy(admin, seed, code="M-P", parameter_id=param, reference_value="14")
    packaging = _create_policy(
        admin,
        seed,
        code="PACK",
        policy_type="packaging_tare",
        parameter_id=None,
        tare_per_package_kg="0.050000000000",
    )
    spec_id = _create_spec(
        admin,
        seed,
        code="PADDY-P",
        product_id=seed["product_id"],
        packaging_policy_id=packaging,
        requirements=[{"parameter_id": str(param), "deduction_policy_id": str(policy)}],
    )
    _gate, ticket_id = _finalized_delivery(admin, seed, vehicle="QP-TRUCK")
    inspection_id = _create_inspection(admin, seed, ticket_id, spec_id)
    sample_id = _add_sample(admin, seed, inspection_id)
    _record_obs(admin, seed, inspection_id, sample_id, param, "18")
    missing = admin.post(
        f"/api/v1/procurement/quality-inspections/{inspection_id}/evaluate",
        params=_params(seed),
        json={},
        headers={"Idempotency-Key": f"qe-{uuid7()}"},
    )
    assert missing.status_code == 422, missing.text
    assert "procurement.missing_required_observation" in missing.text
    evaluation = _evaluate(admin, seed, inspection_id, packaging_quantity=200)
    inputs = evaluation["evaluation"]["inputs"]
    assert inputs["loaded_measurement"]["weight_value"] == "18000.000"
    assert inputs["loaded_measurement"]["unit_code_snapshot"] == "KG"
    assert inputs["loaded_measurement"]["unit_factor_snapshot"] == "1.000000000000"
    assert inputs["empty_measurement"]["weight_value"] == "8000.000"
    assert inputs["loaded_measurement"]["canonical_weight"] == "18000.000000000000"
    assert evaluation["evaluation"]["physical_net_load"] == "10000.000000000000"
    assert evaluation["evaluation"]["total_deduction"] == "410.000000000000"
    assert evaluation["evaluation"]["quality_adjusted_quantity"] == "9590.000000000000"
    rules = [line["rule_key"] for line in evaluation["deduction_lines"]]
    assert len(rules) == len(set(rules))
    active_patch = admin.patch(
        f"/api/v1/procurement/quality-specifications/{spec_id}",
        params=_params(seed),
        json={"description": "active spec immutable"},
    )
    assert active_patch.status_code == 409, active_patch.text
    draft = admin.post(
        f"/api/v1/procurement/quality-specifications/{spec_id}/new-version",
        params=_params(seed),
    )
    assert draft.status_code == 201, draft.text
    draft_spec_id = draft.json()["specification"]["id"]
    requirement_id = draft.json()["requirements"][0]["id"]
    duplicate = admin.patch(
        f"/api/v1/procurement/quality-specifications/{draft_spec_id}/requirements/{requirement_id}",
        params=_params(seed),
        json={"deduction_policy_id": str(packaging)},
    )
    assert duplicate.status_code == 422, duplicate.text
    assert "procurement.deduction_policy_invalid" in duplicate.text
    session = seed["factory"]()
    try:
        ticket = session.get(WeighbridgeTicket, ticket_id)
        assert Decimal(ticket.net_load_weight) == Decimal("10000.000000000000")
    finally:
        session.close()


# --- Observation correction and lifecycle -----------------------------------


def test_observation_correction_preserves_history_and_invalidates_evaluation(
    db_settings, db_engine
) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    setup = _default_setup(admin, seed, suffix="CORR")
    _gate, ticket_id = _finalized_delivery(admin, seed, vehicle="QCORR")
    inspection_id = _create_inspection(admin, seed, ticket_id, setup["specification_id"])
    sample_id = _add_sample(admin, seed, inspection_id)
    obs = _record_obs(admin, seed, inspection_id, sample_id, setup["parameter_id"], "18")
    evaluation = _evaluate(admin, seed, inspection_id)
    assert evaluation["evaluation"]["total_deduction"] == "400.000000000000"
    correction = admin.post(
        f"/api/v1/procurement/quality-inspections/{inspection_id}/observations/{obs['id']}/correct",
        params=_params(seed),
        json={"value": "16", "reason": "Meter reading corrected"},
        headers={"Idempotency-Key": f"qc-{uuid7()}"},
    )
    assert correction.status_code == 201, correction.text
    new_obs = correction.json()
    assert new_obs["supersedes_observation_id"] == obs["id"]
    assert new_obs["correction_reason"] == "Meter reading corrected"
    history = admin.get(
        f"/api/v1/procurement/quality-inspections/{inspection_id}/observations",
        params={**_params(seed), "limit": 10},
    )
    assert history.status_code == 200
    rows = history.json()
    assert len(rows) == 2
    assert sum(1 for row in rows if row["is_active"]) == 1
    assert any(row["id"] == obs["id"] and row["is_active"] is False for row in rows)
    paged = admin.get(
        f"/api/v1/procurement/quality-inspections/{inspection_id}/observations",
        params={**_params(seed), "limit": 1, "offset": 1},
    )
    assert paged.status_code == 200, paged.text
    assert len(paged.json()) == 1
    assert paged.json()[0]["id"] == rows[1]["id"]
    inspection = admin.get(
        f"/api/v1/procurement/quality-inspections/{inspection_id}", params=_params(seed)
    )
    assert inspection.status_code == 200
    assert inspection.json()["current_evaluation_id"] is None
    assert inspection.json()["status"] == "ready_for_evaluation"
    old_eval = admin.get(
        f"/api/v1/procurement/quality-inspections/{inspection_id}/evaluations/"
        f"{evaluation['evaluation']['id']}",
        params=_params(seed),
    )
    assert old_eval.status_code == 200
    assert old_eval.json()["evaluation"]["total_deduction"] == "400.000000000000"
    new_eval = _evaluate(admin, seed, inspection_id)
    assert new_eval["evaluation"]["total_deduction"] == "200.000000000000"
    assert new_eval["evaluation"]["sequence_no"] == 2


def test_designated_sample_resolves_conflicting_observations(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    setup = _default_setup(admin, seed, suffix="SAMP")
    _gate, ticket_id = _finalized_delivery(admin, seed, vehicle="QSAMP")
    inspection_id = _create_inspection(admin, seed, ticket_id, setup["specification_id"])
    sample_a = _add_sample(admin, seed, inspection_id)
    sample_b = _add_sample(admin, seed, inspection_id)
    _record_obs(admin, seed, inspection_id, sample_a, setup["parameter_id"], "18")
    _record_obs(admin, seed, inspection_id, sample_b, setup["parameter_id"], "15")
    conflict = admin.post(
        f"/api/v1/procurement/quality-inspections/{inspection_id}/evaluate",
        params=_params(seed),
        json={},
        headers={"Idempotency-Key": f"qe-{uuid7()}"},
    )
    assert conflict.status_code == 409, conflict.text
    assert "procurement.conflicting_observation" in conflict.text
    designate = admin.post(
        f"/api/v1/procurement/quality-inspections/{inspection_id}/designated-sample",
        params=_params(seed),
        json={"sample_id": str(sample_b), "reason": "Second sample is authoritative"},
    )
    assert designate.status_code == 200, designate.text
    assert designate.json()["designated_sample_reason"] == "Second sample is authoritative"
    evaluation = _evaluate(admin, seed, inspection_id)
    assert (
        evaluation["evaluation"]["inputs"]["designated_sample_reason"]
        == "Second sample is authoritative"
    )
    assert evaluation["evaluation"]["total_deduction"] == "100.000000000000"
    assert evaluation["evaluation"]["quality_adjusted_quantity"] == "9900.000000000000"


# --- Authorization, isolation, protected fields, lifecycle bypass -----------


def test_authentication_and_permission_enforcement(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    reader = _client(db_settings, seed["reader"])
    setup = _default_setup(admin, seed, suffix="AUTH")
    _gate, ticket_id = _finalized_delivery(admin, seed, vehicle="QAUTH")
    inspection_id = _create_inspection(admin, seed, ticket_id, setup["specification_id"])
    sample_id = _add_sample(admin, seed, inspection_id)
    with TestClient(create_app(db_settings)) as anon:
        r = anon.get("/api/v1/procurement/quality-inspections", params=_params(seed))
    assert r.status_code == 401, r.text
    denied_actions = [
        reader.post(
            "/api/v1/procurement/quality-parameters",
            params=_params(seed),
            json={"code": "NOPE", "name": "Nope"},
        ),
        reader.post(
            "/api/v1/procurement/quality-inspections",
            params=_params(seed),
            json={"weighbridge_ticket_id": str(ticket_id)},
        ),
        reader.post(
            f"/api/v1/procurement/quality-inspections/{inspection_id}/samples",
            params=_params(seed),
            json={},
        ),
        reader.post(
            f"/api/v1/procurement/quality-inspections/{inspection_id}/observations",
            params=_params(seed),
            json={
                "sample_id": str(sample_id),
                "parameter_id": str(setup["parameter_id"]),
                "value": "18",
            },
        ),
        reader.post(
            f"/api/v1/procurement/quality-inspections/{inspection_id}/evaluate",
            params=_params(seed),
            json={},
        ),
        reader.post(
            f"/api/v1/procurement/quality-inspections/{inspection_id}/finalize",
            params=_params(seed),
            json={"outcome": "accepted"},
        ),
        reader.post(
            f"/api/v1/procurement/quality-inspections/{inspection_id}/reinspect",
            params=_params(seed),
            json={"reason": "Attempt"},
        ),
        reader.post(
            f"/api/v1/procurement/quality-inspections/{inspection_id}/void",
            params=_params(seed),
            json={"reason": "Attempt"},
        ),
        reader.post(
            f"/api/v1/procurement/quality-specifications/{setup['specification_id']}/retire",
            params=_params(seed),
            json={"reason": "Attempt"},
        ),
        reader.post(
            f"/api/v1/procurement/quality-specifications/{setup['specification_id']}/approve",
            params=_params(seed),
        ),
        reader.post(
            f"/api/v1/procurement/quality-specifications/{setup['specification_id']}/activate",
            params=_params(seed),
        ),
    ]
    for response in denied_actions:
        assert response.status_code == 403, response.text


def test_protected_fields_and_lifecycle_bypass_rejected(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    setup = _default_setup(admin, seed, suffix="PROT")
    _gate, ticket_id = _finalized_delivery(admin, seed, vehicle="QPROT")
    create = admin.post(
        "/api/v1/procurement/quality-inspections",
        params=_params(seed),
        json={
            "weighbridge_ticket_id": str(ticket_id),
            "specification_id": str(setup["specification_id"]),
            "status": "finalized",
            "inspection_number": "HACK",
        },
        headers={"Idempotency-Key": f"qi-{uuid7()}"},
    )
    assert create.status_code == 422, create.text
    inspection_id = _create_inspection(admin, seed, ticket_id, setup["specification_id"])
    early = _finalize_decision(admin, seed, inspection_id, outcome="accepted")
    assert early.status_code == 409, early.text
    sample_id = _add_sample(admin, seed, inspection_id)
    extra_obs = admin.post(
        f"/api/v1/procurement/quality-inspections/{inspection_id}/observations",
        params=_params(seed),
        json={
            "sample_id": str(sample_id),
            "parameter_id": str(setup["parameter_id"]),
            "value": "18",
            "is_active": False,
        },
        headers={"Idempotency-Key": f"qo-{uuid7()}"},
    )
    assert extra_obs.status_code == 422, extra_obs.text
    _record_obs(admin, seed, inspection_id, sample_id, setup["parameter_id"], "18")
    evaluation = _evaluate(admin, seed, inspection_id)
    assert evaluation["evaluation"]["recommendation"] == "accepted"
    protected_finalize = admin.post(
        f"/api/v1/procurement/quality-inspections/{inspection_id}/finalize",
        params=_params(seed),
        json={
            "outcome": "accepted",
            "calculated_recommendation": "accepted",
            "is_authoritative": True,
        },
        headers={"Idempotency-Key": f"qd-{uuid7()}"},
    )
    assert protected_finalize.status_code == 422, protected_finalize.text
    protected_policy = admin.post(
        "/api/v1/procurement/quality-deduction-policies",
        params=_params(seed),
        json={
            "code": "PROTECTED-P",
            "policy_type": "no_deduction",
            "calculation_basis": "original_net_load",
            "effective_from": (_today() - timedelta(days=1)).isoformat(),
            "parameter_id": str(setup["parameter_id"]),
            "status": "active",
        },
    )
    assert protected_policy.status_code == 422, protected_policy.text
    update_active_policy = admin.patch(
        f"/api/v1/procurement/quality-deduction-policies/{setup['policy_id']}",
        params=_params(seed),
        json={"description": "mutated"},
    )
    assert update_active_policy.status_code == 409, update_active_policy.text
    detail = admin.get(
        f"/api/v1/procurement/quality-specifications/{setup['specification_id']}",
        params=_params(seed),
    )
    requirement_id = detail.json()["requirements"][0]["id"]
    delete_active_requirement = admin.delete(
        f"/api/v1/procurement/quality-specifications/{setup['specification_id']}/"
        f"requirements/{requirement_id}",
        params=_params(seed),
    )
    assert delete_active_requirement.status_code == 409, delete_active_requirement.text
    finalized = _finalize_decision(admin, seed, inspection_id, outcome="accepted")
    assert finalized.status_code == 201, finalized.text
    again = _finalize_decision(admin, seed, inspection_id, outcome="accepted")
    assert again.status_code == 409, again.text
    assert "procurement.inspection_already_finalized" in again.text
    observe_after = admin.post(
        f"/api/v1/procurement/quality-inspections/{inspection_id}/observations",
        params=_params(seed),
        json={
            "sample_id": str(sample_id),
            "parameter_id": str(setup["parameter_id"]),
            "value": "19",
        },
        headers={"Idempotency-Key": f"qo-{uuid7()}"},
    )
    assert observe_after.status_code == 409, observe_after.text
    no_patch = admin.patch(
        f"/api/v1/procurement/quality-inspections/{inspection_id}",
        params=_params(seed),
        json={"status": "draft"},
    )
    assert no_patch.status_code in (404, 405), no_patch.text


def test_cross_organization_inspection_and_measurement_isolation(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    other = _client(db_settings, seed["other_admin"])
    setup = _default_setup(admin, seed, suffix="ISO")
    _gate, ticket_id = _finalized_delivery(admin, seed, vehicle="QISO")
    inspection_id = _create_inspection(admin, seed, ticket_id, setup["specification_id"])
    sample_id = _add_sample(admin, seed, inspection_id)
    _record_obs(admin, seed, inspection_id, sample_id, setup["parameter_id"], "18")
    _evaluate(admin, seed, inspection_id)
    other_params = {"org_id": str(seed["other_org_id"])}
    for path in (
        f"/api/v1/procurement/quality-inspections/{inspection_id}",
        f"/api/v1/procurement/quality-inspections/{inspection_id}/observations",
        f"/api/v1/procurement/quality-inspections/{inspection_id}/evaluation",
        f"/api/v1/procurement/quality-inspections/{inspection_id}/decision",
    ):
        r = other.get(path, params=other_params)
        assert r.status_code == 404, (path, r.text)


def test_ticket_list_excludes_active_inspection_tickets_on_request(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    setup = _default_setup(admin, seed, suffix="ELIG")
    _gate, ticket_id = _finalized_delivery(admin, seed, vehicle="QELIG")
    inspection_id = _create_inspection(admin, seed, ticket_id, setup["specification_id"])
    filtered = admin.get(
        "/api/v1/procurement/tickets",
        params={
            **_params(seed),
            "status": "finalized",
            "exclude_active_inspection": "true",
            "limit": 200,
        },
    )
    assert filtered.status_code == 200, filtered.text
    assert str(ticket_id) not in {item["id"] for item in filtered.json()}
    unfiltered = admin.get(
        "/api/v1/procurement/tickets",
        params={**_params(seed), "status": "finalized", "limit": 200},
    )
    assert unfiltered.status_code == 200, unfiltered.text
    assert str(ticket_id) in {item["id"] for item in unfiltered.json()}
    voided = admin.post(
        f"/api/v1/procurement/quality-inspections/{inspection_id}/void",
        params=_params(seed),
        json={"reason": "Recheck eligibility filter"},
        headers={"Idempotency-Key": f"qi-void-{uuid7()}"},
    )
    assert voided.status_code == 200, voided.text
    after_void = admin.get(
        "/api/v1/procurement/tickets",
        params={
            **_params(seed),
            "status": "finalized",
            "exclude_active_inspection": "true",
            "limit": 200,
        },
    )
    assert after_void.status_code == 200, after_void.text
    assert str(ticket_id) in {item["id"] for item in after_void.json()}


def test_operational_views_filters_pagination_and_audit(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    setup = _default_setup(admin, seed, suffix="OPS")
    _gate, ticket_id = _finalized_delivery(admin, seed, vehicle="QOPS")
    inspection_id = _create_inspection(admin, seed, ticket_id, setup["specification_id"])
    awaiting_sample = admin.get(
        "/api/v1/procurement/quality-operations/inspections",
        params={**_params(seed), "view": "awaiting_sampling"},
    )
    assert awaiting_sample.status_code == 200
    assert str(inspection_id) in {item["id"] for item in awaiting_sample.json()}
    sample_id = _add_sample(admin, seed, inspection_id)
    _record_obs(admin, seed, inspection_id, sample_id, setup["parameter_id"], "18")
    awaiting_eval = admin.get(
        "/api/v1/procurement/quality-operations/inspections",
        params={**_params(seed), "view": "awaiting_evaluation"},
    )
    assert awaiting_eval.status_code == 200
    assert str(inspection_id) in {item["id"] for item in awaiting_eval.json()}
    _evaluate(admin, seed, inspection_id)
    _finalize_decision(admin, seed, inspection_id, outcome="accepted")
    accepted = admin.get(
        "/api/v1/procurement/quality-operations/inspections",
        params={**_params(seed), "view": "finalized_accepted"},
    )
    assert accepted.status_code == 200
    assert str(inspection_id) in {item["id"] for item in accepted.json()}
    eligible = admin.get(
        "/api/v1/procurement/quality-operations/inspections",
        params={**_params(seed), "view": "eligible_for_receiving"},
    )
    assert eligible.status_code == 200
    assert str(inspection_id) in {item["id"] for item in eligible.json()}
    decisions = admin.get(
        "/api/v1/procurement/quality-operations/decisions",
        params={
            **_params(seed),
            "supplier_party_id": str(seed["supplier_id"]),
            "outcome": "accepted",
            "limit": 1,
        },
    )
    assert decisions.status_code == 200
    assert len(decisions.json()) == 1
    detailed = admin.get(
        f"/api/v1/procurement/quality-inspections/{inspection_id}/detail",
        params={**_params(seed), "limit": 1, "offset": 0},
    )
    assert detailed.status_code == 200
    assert len(detailed.json()["observations"]) == 1
    listed = admin.get(
        "/api/v1/procurement/quality-inspections",
        params={
            **_params(seed),
            "branch_id": str(seed["branch_id"]),
            "supplier_party_id": str(seed["supplier_id"]),
            "status": "finalized",
            "decision_outcome": "accepted",
            "limit": 10,
        },
    )
    assert listed.status_code == 200
    assert str(inspection_id) in {item["id"] for item in listed.json()}
    bad_view = admin.get(
        "/api/v1/procurement/quality-operations/inspections",
        params={**_params(seed), "view": "bogus"},
    )
    assert bad_view.status_code == 422, bad_view.text
    session = seed["factory"]()
    try:
        rows = session.execute(
            select(AuditEvent.action, AuditEvent.branch_id).where(
                AuditEvent.org_id == seed["org_id"],
                AuditEvent.action.like("procurement.quality_inspection%")
                | AuditEvent.action.like("procurement.quality_sample%")
                | AuditEvent.action.like("procurement.quality_observation%")
                | AuditEvent.action.like("procurement.quality_evaluation%")
                | AuditEvent.action.like("procurement.quality_decision%"),
            )
        ).all()
        actions = {row[0] for row in rows}
        assert {
            "procurement.quality_inspection.created",
            "procurement.quality_sample.recorded",
            "procurement.quality_observation.recorded",
            "procurement.quality_evaluation.generated",
            "procurement.quality_decision.finalized",
        } <= actions
        assert all(row[1] == seed["branch_id"] for row in rows)
    finally:
        session.close()


def test_version_counters_track_inspection_and_document_changes(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    setup = _default_setup(admin, seed, suffix="VER")
    _gate, ticket_id = _finalized_delivery(admin, seed, vehicle="QVER")
    inspection_id = _create_inspection(admin, seed, ticket_id, setup["specification_id"])
    v0 = admin.get(
        f"/api/v1/procurement/quality-inspections/{inspection_id}", params=_params(seed)
    ).json()["version"]
    sample_id = _add_sample(admin, seed, inspection_id)
    v1 = admin.get(
        f"/api/v1/procurement/quality-inspections/{inspection_id}", params=_params(seed)
    ).json()["version"]
    assert v1 == v0 + 1
    _record_obs(admin, seed, inspection_id, sample_id, setup["parameter_id"], "18")
    v2 = admin.get(
        f"/api/v1/procurement/quality-inspections/{inspection_id}", params=_params(seed)
    ).json()["version"]
    assert v2 == v1 + 1
    _evaluate(admin, seed, inspection_id)
    v3 = admin.get(
        f"/api/v1/procurement/quality-inspections/{inspection_id}", params=_params(seed)
    ).json()["version"]
    assert v3 == v2 + 1
    _finalize_decision(admin, seed, inspection_id, outcome="accepted")
    v4 = admin.get(
        f"/api/v1/procurement/quality-inspections/{inspection_id}", params=_params(seed)
    ).json()["version"]
    assert v4 == v3 + 1
    spec = admin.get(
        f"/api/v1/procurement/quality-specifications/{setup['specification_id']}",
        params=_params(seed),
    )
    assert spec.status_code == 200
    assert spec.json()["specification"]["spec_version"] == 1


def test_conditional_acceptance_requires_override_capability_and_reason(
    db_settings, db_engine
) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    finalizer = _client(db_settings, seed["finalizer"])
    setup = _default_setup(admin, seed, max_acceptable="15", rejection="20", suffix="COND")
    _gate, ticket_id = _finalized_delivery(admin, seed, vehicle="QCOND")
    inspection_id = _create_inspection(finalizer, seed, ticket_id, setup["specification_id"])
    sample_id = _add_sample(finalizer, seed, inspection_id)
    _record_obs(finalizer, seed, inspection_id, sample_id, setup["parameter_id"], "18")
    evaluation = _evaluate(finalizer, seed, inspection_id)
    assert evaluation["evaluation"]["recommendation"] == "conditionally_accepted"
    assert evaluation["evaluation"]["mandatory_rejection"] is False
    denied = _finalize_decision(
        finalizer,
        seed,
        inspection_id,
        outcome="conditionally_accepted",
        reason="Conditional intake",
    )
    assert denied.status_code == 403, denied.text
    no_reason = _finalize_decision(admin, seed, inspection_id, outcome="conditionally_accepted")
    assert no_reason.status_code == 422, no_reason.text
    accepted = _finalize_decision(
        admin,
        seed,
        inspection_id,
        outcome="conditionally_accepted",
        reason="Accepted subject to drying",
    )
    assert accepted.status_code == 201, accepted.text
    body = accepted.json()
    assert body["outcome"] == "conditionally_accepted"
    assert body["calculated_recommendation"] == "conditionally_accepted"
    assert body["is_override"] is False
    assert body["reason"] == "Accepted subject to drying"
    assert body["override_authorized_by_id"] == str(seed["admin_id"])
    eligible = admin.get(
        "/api/v1/procurement/quality-operations/inspections",
        params={**_params(seed), "view": "eligible_for_receiving"},
    )
    assert eligible.status_code == 200
    assert str(inspection_id) in {item["id"] for item in eligible.json()}


def test_conditional_acceptance_preserves_override_reason_for_receiving(
    db_settings, db_engine
) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    setup = _default_setup(admin, seed, max_acceptable="15", rejection="20", suffix="COND2")
    _gate, ticket_id = _finalized_delivery(admin, seed, vehicle="QCOND2")
    inspection_id = _create_inspection(admin, seed, ticket_id, setup["specification_id"])
    sample_id = _add_sample(admin, seed, inspection_id)
    _record_obs(admin, seed, inspection_id, sample_id, setup["parameter_id"], "18")
    evaluation = _evaluate(admin, seed, inspection_id)
    assert evaluation["evaluation"]["recommendation"] == "conditionally_accepted"
    accepted = _finalize_decision(
        admin,
        seed,
        inspection_id,
        outcome="conditionally_accepted",
        override_reason="Accepted subject to drying",
    )
    assert accepted.status_code == 201, accepted.text
    body = accepted.json()
    assert body["reason"] is None
    assert body["override_reason"] == "Accepted subject to drying"
    assert body["override_authorized_by_id"] == str(seed["admin_id"])
    eligible = admin.get(
        "/api/v1/procurement/quality-operations/inspections",
        params={**_params(seed), "view": "eligible_for_receiving"},
    )
    assert eligible.status_code == 200, eligible.text
    assert str(inspection_id) in {item["id"] for item in eligible.json()}


def test_specification_precedence_and_ambiguity(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    param_default = _create_parameter(admin, seed, code="MOIST-DEF", name="Default Moisture")
    policy_default = _create_policy(
        admin,
        seed,
        code="M-DEF",
        parameter_id=param_default,
        reference_value="15",
    )
    _default_spec = _create_spec(
        admin,
        seed,
        code="ORG-DEFAULT",
        product_id=None,
        requirements=[
            {"parameter_id": str(param_default), "deduction_policy_id": str(policy_default)}
        ],
    )
    param_product = _create_parameter(admin, seed, code="MOIST-PROD", name="Product Moisture")
    policy_product = _create_policy(
        admin,
        seed,
        code="M-PROD",
        parameter_id=param_product,
        reference_value="14",
    )
    _product_spec = _create_spec(
        admin,
        seed,
        code="PADDY-PRODUCT",
        product_id=seed["product_id"],
        requirements=[
            {"parameter_id": str(param_product), "deduction_policy_id": str(policy_product)}
        ],
    )
    _gate, ticket_id = _finalized_delivery(admin, seed, vehicle="QPREC")
    inspection_id = _create_inspection(admin, seed, ticket_id)
    sample_id = _add_sample(admin, seed, inspection_id)
    # The product-specific specification takes precedence over the org default.
    _record_obs(admin, seed, inspection_id, sample_id, param_product, "18")
    evaluation = _evaluate(admin, seed, inspection_id)
    assert evaluation["evaluation"]["total_deduction"] == "400.000000000000"

    # Two active product-specific specifications of equal precedence are ambiguous.
    second_param = _create_parameter(admin, seed, code="MOIST-PROD2", name="Product Moisture 2")
    second_policy = _create_policy(
        admin,
        seed,
        code="M-PROD2",
        parameter_id=second_param,
        reference_value="14",
    )
    _create_spec(
        admin,
        seed,
        code="PADDY-PRODUCT-2",
        product_id=seed["product_id"],
        requirements=[
            {"parameter_id": str(second_param), "deduction_policy_id": str(second_policy)}
        ],
    )
    _gate2, ticket2 = _finalized_delivery(admin, seed, vehicle="QPREC2")
    ambiguous = admin.post(
        "/api/v1/procurement/quality-inspections",
        params=_params(seed),
        json={"weighbridge_ticket_id": str(ticket2)},
        headers={"Idempotency-Key": f"qi-{uuid7()}"},
    )
    assert ambiguous.status_code == 409, ambiguous.text
    assert "procurement.ambiguous_quality_policy" in ambiguous.text


def test_idempotent_inspection_create_and_observation_retries(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    setup = _default_setup(admin, seed, suffix="RETRY")
    _gate, ticket_id = _finalized_delivery(admin, seed, vehicle="QRETRY")
    key = f"qi-retry-{uuid7()}"
    payload = {
        "weighbridge_ticket_id": str(ticket_id),
        "specification_id": str(setup["specification_id"]),
    }
    first = admin.post(
        "/api/v1/procurement/quality-inspections",
        params=_params(seed),
        json=payload,
        headers={"Idempotency-Key": key},
    )
    assert first.status_code == 201, first.text
    second = admin.post(
        "/api/v1/procurement/quality-inspections",
        params=_params(seed),
        json=payload,
        headers={"Idempotency-Key": key},
    )
    assert second.status_code == 201, second.text
    assert second.json()["id"] == first.json()["id"]
    inspection_id = UUID(first.json()["id"])
    sample_key = f"qs-retry-{uuid7()}"
    sample_first = admin.post(
        f"/api/v1/procurement/quality-inspections/{inspection_id}/samples",
        params=_params(seed),
        json={},
        headers={"Idempotency-Key": sample_key},
    )
    assert sample_first.status_code == 201, sample_first.text
    sample_second = admin.post(
        f"/api/v1/procurement/quality-inspections/{inspection_id}/samples",
        params=_params(seed),
        json={},
        headers={"Idempotency-Key": sample_key},
    )
    assert sample_second.status_code == 201, sample_second.text
    assert sample_second.json()["id"] == sample_first.json()["id"]
    sample_id = sample_first.json()["id"]
    obs_key = f"qo-retry-{uuid7()}"
    obs_payload = {
        "sample_id": sample_id,
        "parameter_id": str(setup["parameter_id"]),
        "value": "18",
    }
    obs_first = admin.post(
        f"/api/v1/procurement/quality-inspections/{inspection_id}/observations",
        params=_params(seed),
        json=obs_payload,
        headers={"Idempotency-Key": obs_key},
    )
    assert obs_first.status_code == 201, obs_first.text
    obs_second = admin.post(
        f"/api/v1/procurement/quality-inspections/{inspection_id}/observations",
        params=_params(seed),
        json=obs_payload,
        headers={"Idempotency-Key": obs_key},
    )
    assert obs_second.status_code == 201, obs_second.text
    assert obs_second.json()["id"] == obs_first.json()["id"]


def test_retired_documents_block_new_evaluation_but_preserve_evaluated_finalization(
    db_settings, db_engine
) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    setup = _default_setup(admin, seed, suffix="RETIRED")
    _gate, ticket_id = _finalized_delivery(admin, seed, vehicle="QRETIRED")
    inspection_id = _create_inspection(admin, seed, ticket_id, setup["specification_id"])
    sample_id = _add_sample(admin, seed, inspection_id)
    _record_obs(admin, seed, inspection_id, sample_id, setup["parameter_id"], "18")
    retired_spec = admin.post(
        f"/api/v1/procurement/quality-specifications/{setup['specification_id']}/retire",
        params=_params(seed),
        json={"reason": "Replaced by newer standard"},
    )
    assert retired_spec.status_code == 200, retired_spec.text
    retired_policy = admin.post(
        f"/api/v1/procurement/quality-deduction-policies/{setup['policy_id']}/retire",
        params=_params(seed),
        json={"reason": "Replaced by newer policy"},
    )
    assert retired_policy.status_code == 200, retired_policy.text
    blocked_eval = admin.post(
        f"/api/v1/procurement/quality-inspections/{inspection_id}/evaluate",
        params=_params(seed),
        json={},
        headers={"Idempotency-Key": f"qe-{uuid7()}"},
    )
    assert blocked_eval.status_code == 409, blocked_eval.text
    assert "procurement.quality_specification_not_eligible" in blocked_eval.text

    # An inspection evaluated while active can still be finalized from its pinned
    # immutable evidence even if the spec/policy are retired afterward.
    setup2 = _default_setup(admin, seed, suffix="PINNED")
    _gate2, ticket2 = _finalized_delivery(admin, seed, vehicle="QPINNED")
    inspection2, _sample2 = _ready_inspection(admin, seed, ticket2, setup2, value="18")
    evaluation2 = _evaluate(admin, seed, inspection2)
    assert evaluation2["evaluation"]["total_deduction"] == "400.000000000000"
    for path, reason in (
        (
            f"/api/v1/procurement/quality-specifications/{setup2['specification_id']}/retire",
            "Retired",
        ),
        (f"/api/v1/procurement/quality-deduction-policies/{setup2['policy_id']}/retire", "Retired"),
    ):
        r = admin.post(path, params=_params(seed), json={"reason": reason})
        assert r.status_code == 200, r.text
    finalized = _finalize_decision(admin, seed, inspection2, outcome="accepted")
    assert finalized.status_code == 201, finalized.text
    assert finalized.json()["outcome"] == "accepted"


def test_draft_specification_retire_allows_policy_retirement(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    parameter_id = _create_parameter(admin, seed, code="MOISTURE-DRAFT", name="Moisture")
    policy_id = _create_policy(
        admin, seed, code="M-DRAFT", parameter_id=parameter_id, reference_value="14"
    )
    spec_id = _create_spec(
        admin,
        seed,
        code="PADDY-DRAFT",
        product_id=seed["product_id"],
        requirements=[{"parameter_id": str(parameter_id), "deduction_policy_id": str(policy_id)}],
    )
    draft = admin.post(
        f"/api/v1/procurement/quality-specifications/{spec_id}/new-version",
        params=_params(seed),
    )
    assert draft.status_code == 201, draft.text
    draft_id = draft.json()["specification"]["id"]
    blocked = admin.post(
        f"/api/v1/procurement/quality-deduction-policies/{policy_id}/retire",
        params=_params(seed),
        json={"reason": "Attempt while draft exists"},
    )
    assert blocked.status_code == 409, blocked.text
    discard_draft = admin.post(
        f"/api/v1/procurement/quality-specifications/{draft_id}/retire",
        params=_params(seed),
        json={"reason": "Abandoned draft"},
    )
    assert discard_draft.status_code == 200, discard_draft.text
    assert discard_draft.json()["status"] == "retired"
    still_blocked = admin.post(
        f"/api/v1/procurement/quality-deduction-policies/{policy_id}/retire",
        params=_params(seed),
        json={"reason": "Active v1 still references policy"},
    )
    assert still_blocked.status_code == 409, still_blocked.text
    retire_active = admin.post(
        f"/api/v1/procurement/quality-specifications/{spec_id}/retire",
        params=_params(seed),
        json={"reason": "Superseded standard"},
    )
    assert retire_active.status_code == 200, retire_active.text
    retired_policy = admin.post(
        f"/api/v1/procurement/quality-deduction-policies/{policy_id}/retire",
        params=_params(seed),
        json={"reason": "Superseded policy"},
    )
    assert retired_policy.status_code == 200, retired_policy.text
    assert retired_policy.json()["status"] == "retired"
    session = seed["factory"]()
    try:
        reasons = {
            row[0]: row[1].get("reason")
            for row in session.execute(
                select(AuditEvent.action, AuditEvent.metadata_).where(
                    AuditEvent.org_id == seed["org_id"],
                    AuditEvent.action.in_(
                        (
                            "procurement.quality_specification.retired",
                            "procurement.quality_deduction_policy.retired",
                        )
                    ),
                )
            ).all()
        }
        assert reasons["procurement.quality_specification.retired"] in (
            "Abandoned draft",
            "Superseded standard",
        )
        assert reasons["procurement.quality_deduction_policy.retired"] == "Superseded policy"
    finally:
        session.close()


def test_inspection_product_must_match_linked_po_and_contract_lines(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    contract_id, po_id, _line_id = _approved_contract_po(
        seed, supplier_id=seed["supplier_id"], product_ids=[seed["other_product_id"]]
    )
    setup = _default_setup(admin, seed, suffix="PRODCONFLICT")
    # Gate expected product is PADDY while linked PO/contract lines are RICE.
    for vehicle, extra in (
        ("QPC-1", {"purchase_order_id": po_id}),
        ("QPC-2", {}),
    ):
        gate_id = _register_gate(
            admin,
            seed,
            vehicle=vehicle,
            supplier_id=seed["supplier_id"],
            contract_id=contract_id,
            **extra,
        )
        ticket_id = _create_ticket(admin, seed, gate_id)
        _record_measurement(admin, seed, ticket_id, "loaded", "18000")
        _record_measurement(admin, seed, ticket_id, "empty", "8000")
        _finalize_ticket(admin, seed, ticket_id)
        rejected = admin.post(
            "/api/v1/procurement/quality-inspections",
            params=_params(seed),
            json={
                "weighbridge_ticket_id": str(ticket_id),
                "specification_id": str(setup["specification_id"]),
            },
            headers={"Idempotency-Key": f"qi-{uuid7()}"},
        )
        assert rejected.status_code == 422, rejected.text
        assert "procurement.reference_invalid" in rejected.text


def test_specification_get_approve_activate_report_requirement_count(
    db_settings, db_engine
) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    parameter_id = _create_parameter(admin, seed, code="MOIST-COUNT", name="Moisture")
    policy_id = _create_policy(
        admin, seed, code="M-COUNT", parameter_id=parameter_id, reference_value="14"
    )
    create = admin.post(
        "/api/v1/procurement/quality-specifications",
        params=_params(seed),
        json={
            "code": "PADDY-COUNT",
            "effective_from": (_today() - timedelta(days=1)).isoformat(),
            "effective_to": (_today() + timedelta(days=365)).isoformat(),
            "product_id": str(seed["product_id"]),
            "requirements": [
                {
                    "parameter_id": str(parameter_id),
                    "deduction_policy_id": str(policy_id),
                    "required": True,
                }
            ],
        },
    )
    assert create.status_code == 201, create.text
    spec_id = create.json()["specification"]["id"]
    assert create.json()["specification"]["requirement_count"] == 1
    approved = admin.post(
        f"/api/v1/procurement/quality-specifications/{spec_id}/approve",
        params=_params(seed),
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["requirement_count"] == 1
    activated = admin.post(
        f"/api/v1/procurement/quality-specifications/{spec_id}/activate",
        params=_params(seed),
    )
    assert activated.status_code == 200, activated.text
    assert activated.json()["requirement_count"] == 1
    fetched = admin.get(
        f"/api/v1/procurement/quality-specifications/{spec_id}", params=_params(seed)
    )
    assert fetched.status_code == 200, fetched.text
    assert fetched.json()["specification"]["requirement_count"] == 1


def test_parameter_deactivation_blocked_while_referenced(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    setup = _default_setup(admin, seed, suffix="PARAMGUARD")
    blocked = admin.patch(
        f"/api/v1/procurement/quality-parameters/{setup['parameter_id']}",
        params=_params(seed),
        json={"is_active": False},
    )
    assert blocked.status_code == 409, blocked.text
    assert "procurement.quality_parameter_in_use" in blocked.text
    retire_spec = admin.post(
        f"/api/v1/procurement/quality-specifications/{setup['specification_id']}/retire",
        params=_params(seed),
        json={"reason": "Retire before parameter deactivation"},
    )
    assert retire_spec.status_code == 200, retire_spec.text
    allowed = admin.patch(
        f"/api/v1/procurement/quality-parameters/{setup['parameter_id']}",
        params=_params(seed),
        json={"is_active": False},
    )
    assert allowed.status_code == 200, allowed.text
    assert allowed.json()["is_active"] is False


def test_requires_review_operational_view_includes_pending_and_finalized_review(
    db_settings, db_engine
) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    setup = _default_setup(admin, seed, suffix="REVIEWVIEW")
    _gate, ticket_pending = _finalized_delivery(admin, seed, vehicle="QREV-1")
    pending_id, _ = _ready_inspection(admin, seed, ticket_pending, setup, value="18")
    _evaluate(admin, seed, pending_id)
    submitted = admin.post(
        f"/api/v1/procurement/quality-inspections/{pending_id}/submit-review",
        params=_params(seed),
        json={},
        headers={"Idempotency-Key": f"qsr-{uuid7()}"},
    )
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["status"] == "pending_review"
    _gate2, ticket_final = _finalized_delivery(admin, seed, vehicle="QREV-2")
    finalize_id, _ = _ready_inspection(admin, seed, ticket_final, setup, value="18")
    _evaluate(admin, seed, finalize_id)
    review_decision = _finalize_decision(
        admin,
        seed,
        finalize_id,
        outcome="requires_review",
        reason="Supervisor must confirm final disposition",
    )
    assert review_decision.status_code == 201, review_decision.text
    assert review_decision.json()["outcome"] == "requires_review"
    view = admin.get(
        "/api/v1/procurement/quality-operations/inspections",
        params={**_params(seed), "view": "requires_review"},
    )
    assert view.status_code == 200, view.text
    ids = {item["id"] for item in view.json()}
    assert str(pending_id) in ids
    assert str(finalize_id) in ids


def test_submit_review_requires_evaluated_inspection(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    setup = _default_setup(admin, seed, suffix="SUBMIT")
    _gate, ticket_id = _finalized_delivery(admin, seed, vehicle="QSUBMIT")
    inspection_id, _sample_id = _ready_inspection(admin, seed, ticket_id, setup, value="18")
    response = admin.post(
        f"/api/v1/procurement/quality-inspections/{inspection_id}/submit-review",
        params=_params(seed),
        json={},
        headers={"Idempotency-Key": f"qsr-{uuid7()}"},
    )
    assert response.status_code == 409, response.text
    detail = admin.get(
        f"/api/v1/procurement/quality-inspections/{inspection_id}", params=_params(seed)
    )
    assert detail.status_code == 200, detail.text
    assert detail.json()["status"] == "ready_for_evaluation"


def test_reinspect_idempotency_key_conflicts_on_specification_change(
    db_settings, db_engine
) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    setup = _default_setup(admin, seed, suffix="REINIDEM")
    _gate, ticket_id = _finalized_delivery(admin, seed, vehicle="QREIN-IDEM")
    inspection_id, _ = _ready_inspection(admin, seed, ticket_id, setup, value="18")
    _evaluate(admin, seed, inspection_id)
    second_spec = _create_spec(
        admin,
        seed,
        code="PADDY-REINIDEM-2",
        product_id=seed["product_id"],
        requirements=[
            {
                "parameter_id": str(setup["parameter_id"]),
                "deduction_policy_id": str(setup["policy_id"]),
            }
        ],
    )
    key = f"rein-{uuid7()}"
    first = admin.post(
        f"/api/v1/procurement/quality-inspections/{inspection_id}/reinspect",
        params=_params(seed),
        json={"reason": "Resample"},
        headers={"Idempotency-Key": key},
    )
    assert first.status_code == 201, first.text
    conflict = admin.post(
        f"/api/v1/procurement/quality-inspections/{inspection_id}/reinspect",
        params=_params(seed),
        json={"reason": "Resample", "specification_id": str(second_spec)},
        headers={"Idempotency-Key": key},
    )
    assert conflict.status_code == 409, conflict.text
    assert "procurement.idempotency_conflict" in conflict.text


def test_unscheduled_visit_requires_and_accepts_explicit_product_resolution(
    db_settings, db_engine
) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    setup = _default_setup(admin, seed, suffix="EXPLICITPROD")
    gate_id = _register_gate(
        admin,
        seed,
        vehicle="QEXP-1",
        supplier_id=seed["supplier_id"],
        expected_product_id=None,
    )
    ticket_id = _create_ticket(admin, seed, gate_id)
    _record_measurement(admin, seed, ticket_id, "loaded", "18000")
    _record_measurement(admin, seed, ticket_id, "empty", "8000")
    _finalize_ticket(admin, seed, ticket_id)
    missing = admin.post(
        "/api/v1/procurement/quality-inspections",
        params=_params(seed),
        json={
            "weighbridge_ticket_id": str(ticket_id),
            "specification_id": str(setup["specification_id"]),
        },
        headers={"Idempotency-Key": f"qi-{uuid7()}"},
    )
    assert missing.status_code == 422, missing.text
    assert "procurement.reference_invalid" in missing.text
    explicit = admin.post(
        "/api/v1/procurement/quality-inspections",
        params=_params(seed),
        json={
            "weighbridge_ticket_id": str(ticket_id),
            "specification_id": str(setup["specification_id"]),
            "product_id": str(seed["product_id"]),
        },
        headers={"Idempotency-Key": f"qi-{uuid7()}"},
    )
    assert explicit.status_code == 201, explicit.text
    assert explicit.json()["product_id"] == str(seed["product_id"])


def test_database_immutability_and_append_only_guards(
    db_settings, db_engine, privileged_engine
) -> None:
    import sqlalchemy as sa

    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    setup = _default_setup(admin, seed, suffix="TRIGGERS")
    _gate, ticket_id = _finalized_delivery(admin, seed, vehicle="QTRIG")
    inspection_id = _create_inspection(admin, seed, ticket_id, setup["specification_id"])
    sample_id = _add_sample(admin, seed, inspection_id)
    obs = _record_obs(admin, seed, inspection_id, sample_id, setup["parameter_id"], "18")
    evaluation = _evaluate(admin, seed, inspection_id)
    decision = _finalize_decision(admin, seed, inspection_id, outcome="accepted")
    assert decision.status_code == 201, decision.text
    decision_id = decision.json()["id"]
    evaluation_id = evaluation["evaluation"]["id"]
    line_id = evaluation["deduction_lines"][0]["id"]
    spec_id = setup["specification_id"]

    def expect_immutable(sql: str, params: dict, *, engine=None, expected: str = "23514") -> None:
        target_engine = db_engine if engine is None else engine
        with pytest.raises(sa.exc.DBAPIError) as caught, target_engine.begin() as conn:
            conn.execute(sa.text(sql), params)
        assert getattr(caught.value.orig, "sqlstate", None) == expected, sql

    expect_immutable(
        "UPDATE procurement.quality_specification SET description = 'mutated' WHERE id = :id",
        {"id": spec_id},
    )
    delete_spec_sql = "DELETE FROM procurement.quality_specification WHERE id = :id"
    expect_immutable(delete_spec_sql, {"id": spec_id}, engine=privileged_engine)
    expect_immutable(delete_spec_sql, {"id": spec_id}, engine=db_engine, expected="42501")
    expect_immutable(
        "UPDATE procurement.quality_specification_requirement "
        "SET min_acceptable = 12 WHERE specification_id = :id",
        {"id": spec_id},
    )
    expect_immutable(
        "UPDATE procurement.quality_parameter SET code = 'MUTATED' WHERE id = :id",
        {"id": setup["parameter_id"]},
    )
    expect_immutable(
        "UPDATE procurement.quality_observation SET observed_value = 19 WHERE id = :id",
        {"id": obs["id"]},
    )
    eval_sql = (
        "UPDATE procurement.quality_evaluation SET calculation_version = 'mutated' WHERE id = :id"
    )
    expect_immutable(eval_sql, {"id": evaluation_id}, engine=privileged_engine)
    expect_immutable(eval_sql, {"id": evaluation_id}, expected="42501")
    deduction_sql = (
        "UPDATE procurement.quality_evaluation_deduction SET deduction_amount = 0 WHERE id = :id"
    )
    expect_immutable(deduction_sql, {"id": line_id}, engine=privileged_engine)
    expect_immutable(deduction_sql, {"id": line_id}, expected="42501")
    expect_immutable(
        "UPDATE procurement.quality_decision SET outcome = 'rejected' WHERE id = :id",
        {"id": decision_id},
    )

    # Draft requirements remain editable while the parent specification is draft.
    draft = admin.post(
        f"/api/v1/procurement/quality-specifications/{spec_id}/new-version",
        params=_params(seed),
    )
    assert draft.status_code == 201, draft.text
    draft_spec_id = draft.json()["specification"]["id"]
    draft_requirement_id = draft.json()["requirements"][0]["id"]
    with db_engine.begin() as conn:
        conn.execute(
            sa.text(
                "UPDATE procurement.quality_specification_requirement "
                "SET min_acceptable = 12 WHERE id = :id"
            ),
            {"id": draft_requirement_id},
        )
        conn.execute(
            sa.text("DELETE FROM procurement.quality_specification_requirement WHERE id = :id"),
            {"id": draft_requirement_id},
        )
    assert draft_spec_id


def test_reinspection_can_explicitly_adopt_new_active_specification(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    setup_v1 = _default_setup(admin, seed, rejection="20", suffix="REV1")
    _gate, ticket_id = _finalized_delivery(admin, seed, vehicle="QREVISE")
    original_id = _create_inspection(admin, seed, ticket_id, setup_v1["specification_id"])
    sample_id = _add_sample(admin, seed, original_id)
    _record_obs(admin, seed, original_id, sample_id, setup_v1["parameter_id"], "25")
    _evaluate(admin, seed, original_id)
    first = _finalize_decision(
        admin, seed, original_id, outcome="rejected", reason="Excess moisture"
    )
    assert first.status_code == 201, first.text
    setup_v2 = _default_setup(admin, seed, rejection="20", suffix="REV2")
    retire_v1 = admin.post(
        f"/api/v1/procurement/quality-specifications/{setup_v1['specification_id']}/retire",
        params=_params(seed),
        json={"reason": "Replaced by revised terms"},
    )
    assert retire_v1.status_code == 200, retire_v1.text
    reinspected = admin.post(
        f"/api/v1/procurement/quality-inspections/{original_id}/reinspect",
        params=_params(seed),
        json={
            "reason": "Adopt revised contract terms",
            "specification_id": str(setup_v2["specification_id"]),
        },
        headers={"Idempotency-Key": f"qr-rev-{uuid7()}"},
    )
    assert reinspected.status_code == 201, reinspected.text
    body = reinspected.json()
    assert body["specification_id"] == str(setup_v2["specification_id"])
    replacement_id = UUID(body["id"])
    sample2 = _add_sample(admin, seed, replacement_id)
    _record_obs(admin, seed, replacement_id, sample2, setup_v2["parameter_id"], "14")
    evaluation = _evaluate(admin, seed, replacement_id)
    assert evaluation["evaluation"]["recommendation"] == "accepted"
    final = _finalize_decision(admin, seed, replacement_id, outcome="accepted")
    assert final.status_code == 201, final.text


def test_inspection_void_api_preserves_history_and_blocks_reuse(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    setup = _default_setup(admin, seed, suffix="VOIDAPI")
    _gate, ticket_id = _finalized_delivery(admin, seed, vehicle="QVOIDAPI")
    inspection_id, _ = _ready_inspection(admin, seed, ticket_id, setup, value="18")
    _evaluate(admin, seed, inspection_id)
    decision = _finalize_decision(admin, seed, inspection_id, outcome="accepted")
    assert decision.status_code == 201, decision.text
    void = admin.post(
        f"/api/v1/procurement/quality-inspections/{inspection_id}/void",
        params=_params(seed),
        json={"reason": "Inspection invalidated"},
        headers={"Idempotency-Key": f"qv-{uuid7()}"},
    )
    assert void.status_code == 200, void.text
    assert void.json()["status"] == "voided"
    history = admin.get(
        f"/api/v1/procurement/quality-inspections/{inspection_id}/decision",
        params=_params(seed),
    )
    assert history.status_code == 200
    assert history.json()["is_authoritative"] is False
    assert history.json()["superseded_at"] is not None
    eligible = admin.get(
        "/api/v1/procurement/quality-operations/inspections",
        params={**_params(seed), "view": "eligible_for_receiving"},
    )
    assert str(inspection_id) not in {item["id"] for item in eligible.json()}
    for path, payload in (
        (f"/api/v1/procurement/quality-inspections/{inspection_id}/evaluate", {}),
        (
            f"/api/v1/procurement/quality-inspections/{inspection_id}/finalize",
            {"outcome": "accepted"},
        ),
        (
            f"/api/v1/procurement/quality-inspections/{inspection_id}/reinspect",
            {"reason": "Attempt"},
        ),
    ):
        r = admin.post(
            path,
            params=_params(seed),
            json=payload,
            headers={"Idempotency-Key": f"q-{uuid7()}"},
        )
        assert r.status_code == 409, (path, r.text)
        assert "procurement.inspection_voided" in r.text


def test_requirement_add_update_delete_draft_endpoints(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    parameter_id = _create_parameter(admin, seed, code="MOIST-REQ", name="Moisture Req")
    policy_id = _create_policy(
        admin, seed, code="M-REQ", parameter_id=parameter_id, reference_value="14"
    )
    draft = admin.post(
        "/api/v1/procurement/quality-specifications",
        params=_params(seed),
        json={
            "code": "PADDY-REQLIFECYCLE",
            "effective_from": (_today() - timedelta(days=1)).isoformat(),
            "effective_to": (_today() + timedelta(days=365)).isoformat(),
            "product_id": str(seed["product_id"]),
        },
    )
    assert draft.status_code == 201, draft.text
    spec_id = draft.json()["specification"]["id"]
    added = admin.post(
        f"/api/v1/procurement/quality-specifications/{spec_id}/requirements",
        params=_params(seed),
        json={
            "parameter_id": str(parameter_id),
            "deduction_policy_id": str(policy_id),
            "required": True,
        },
    )
    assert added.status_code == 201, added.text
    requirement_id = added.json()["id"]
    updated = admin.patch(
        f"/api/v1/procurement/quality-specifications/{spec_id}/requirements/{requirement_id}",
        params=_params(seed),
        json={"min_acceptable": "10", "max_acceptable": "15"},
    )
    assert updated.status_code == 200, updated.text
    assert Decimal(updated.json()["min_acceptable"]) == Decimal("10")
    deleted = admin.delete(
        f"/api/v1/procurement/quality-specifications/{spec_id}/requirements/{requirement_id}",
        params=_params(seed),
    )
    assert deleted.status_code == 204, deleted.text
    detail = admin.get(
        f"/api/v1/procurement/quality-specifications/{spec_id}", params=_params(seed)
    )
    assert detail.status_code == 200
    assert detail.json()["requirements"] == []


def test_evaluate_after_ticket_void_rejected(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    setup = _default_setup(admin, seed, suffix="VOIDEVAL")
    _gate, ticket_id = _finalized_delivery(admin, seed, vehicle="QVOIDEVAL")
    inspection_id, _ = _ready_inspection(admin, seed, ticket_id, setup, value="18")
    void = admin.post(
        f"/api/v1/procurement/tickets/{ticket_id}/void",
        params=_params(seed),
        json={"reason": "Ticket voided before evaluation"},
        headers={"Idempotency-Key": f"vt-{uuid7()}"},
    )
    assert void.status_code == 200, void.text
    r = admin.post(
        f"/api/v1/procurement/quality-inspections/{inspection_id}/evaluate",
        params=_params(seed),
        json={},
        headers={"Idempotency-Key": f"qe-{uuid7()}"},
    )
    assert r.status_code == 409, r.text
    assert "procurement.ticket_not_eligible" in r.text


def test_scenario_l_negative_adjusted_quantity_rejected_via_api(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    param_a = _create_parameter(admin, seed, code="NEG-A", name="Impurity A")
    param_b = _create_parameter(admin, seed, code="NEG-B", name="Impurity B")
    policy_a = _create_policy(
        admin,
        seed,
        code="NEG-POL-A",
        policy_type="impurity_percentage",
        parameter_id=param_a,
    )
    policy_b = _create_policy(
        admin,
        seed,
        code="NEG-POL-B",
        policy_type="impurity_percentage",
        parameter_id=param_b,
    )
    spec = _create_spec(
        admin,
        seed,
        code="PADDY-NEG",
        product_id=seed["product_id"],
        requirements=[
            {"parameter_id": str(param_a), "deduction_policy_id": str(policy_a)},
            {"parameter_id": str(param_b), "deduction_policy_id": str(policy_b)},
        ],
    )
    _gate, ticket_id = _finalized_delivery(admin, seed, vehicle="QNEG")
    inspection_id = _create_inspection(admin, seed, ticket_id, spec)
    sample_id = _add_sample(admin, seed, inspection_id)
    _record_obs(admin, seed, inspection_id, sample_id, param_a, "60")
    _record_obs(admin, seed, inspection_id, sample_id, param_b, "60")
    r = admin.post(
        f"/api/v1/procurement/quality-inspections/{inspection_id}/evaluate",
        params=_params(seed),
        json={},
        headers={"Idempotency-Key": f"qe-{uuid7()}"},
    )
    assert r.status_code == 422, r.text
    assert "procurement.negative_adjusted_quantity" in r.text


def test_idempotent_quality_retries_normalize_request_fields(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    admin = _client(db_settings, seed["admin"])
    setup = _default_setup(admin, seed, suffix="NORMALIZE")
    _gate, ticket_id = _finalized_delivery(admin, seed, vehicle="QNORM")
    create_key = f"qi-norm-{uuid7()}"
    first = admin.post(
        "/api/v1/procurement/quality-inspections",
        params=_params(seed),
        json={
            "weighbridge_ticket_id": str(ticket_id),
            "specification_id": str(setup["specification_id"]),
            "inspection_method": "  lab   hand ",
        },
        headers={"Idempotency-Key": create_key},
    )
    assert first.status_code == 201, first.text
    replay = admin.post(
        "/api/v1/procurement/quality-inspections",
        params=_params(seed),
        json={
            "weighbridge_ticket_id": str(ticket_id),
            "specification_id": str(setup["specification_id"]),
            "inspection_method": "lab hand",
        },
        headers={"Idempotency-Key": create_key},
    )
    assert replay.status_code == 201, replay.text
    assert replay.json()["id"] == first.json()["id"]
    inspection_id = UUID(first.json()["id"])

    sample_key = f"qs-norm-{uuid7()}"
    sample_first = admin.post(
        f"/api/v1/procurement/quality-inspections/{inspection_id}/samples",
        params=_params(seed),
        json={"notes": "  mix   well "},
        headers={"Idempotency-Key": sample_key},
    )
    assert sample_first.status_code == 201, sample_first.text
    sample_replay = admin.post(
        f"/api/v1/procurement/quality-inspections/{inspection_id}/samples",
        params=_params(seed),
        json={"notes": "mix well"},
        headers={"Idempotency-Key": sample_key},
    )
    assert sample_replay.status_code == 201, sample_replay.text
    assert sample_replay.json()["id"] == sample_first.json()["id"]
    sample_id = sample_first.json()["id"]

    obs_key = f"qo-norm-{uuid7()}"
    obs_first = admin.post(
        f"/api/v1/procurement/quality-inspections/{inspection_id}/observations",
        params=_params(seed),
        json={
            "sample_id": sample_id,
            "parameter_id": str(setup["parameter_id"]),
            "value": "18.0",
            "measurement_method": " meter ",
        },
        headers={"Idempotency-Key": obs_key},
    )
    assert obs_first.status_code == 201, obs_first.text
    obs_replay = admin.post(
        f"/api/v1/procurement/quality-inspections/{inspection_id}/observations",
        params=_params(seed),
        json={
            "sample_id": sample_id,
            "parameter_id": str(setup["parameter_id"]),
            "value": "18",
            "measurement_method": "meter",
        },
        headers={"Idempotency-Key": obs_key},
    )
    assert obs_replay.status_code == 201, obs_replay.text
    assert obs_replay.json()["id"] == obs_first.json()["id"]

    correct_key = f"qoc-norm-{uuid7()}"
    correct_first = admin.post(
        f"/api/v1/procurement/quality-inspections/{inspection_id}/observations/{obs_first.json()['id']}/correct",
        params=_params(seed),
        json={
            "value": "16.0",
            "reason": "  meter   drifted ",
            "measurement_method": " bench ",
        },
        headers={"Idempotency-Key": correct_key},
    )
    assert correct_first.status_code == 201, correct_first.text
    correct_replay = admin.post(
        f"/api/v1/procurement/quality-inspections/{inspection_id}/observations/{obs_first.json()['id']}/correct",
        params=_params(seed),
        json={
            "value": "16",
            "reason": "meter drifted",
            "measurement_method": "bench",
        },
        headers={"Idempotency-Key": correct_key},
    )
    assert correct_replay.status_code == 201, correct_replay.text
    assert correct_replay.json()["id"] == correct_first.json()["id"]
