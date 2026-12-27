"""P3.1 HTTP contracts and purchase orders: authorization, lifecycle, audit,
eligibility, amendments, filters, idempotency and organization isolation.

Real PostgreSQL. Marker db/security (also integration by directory auto-marker).
"""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy import select

from pyrb.config import Settings
from pyrb.main import create_app
from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.infrastructure.authorization_repositories import PermissionRepository
from pyrb.modules.iam.infrastructure.models import (
    Grant,
    Membership,
    Role,
    RolePermission,
    User,
)
from pyrb.modules.mdm.infrastructure.models import Party, PartyRole
from pyrb.modules.mdm.infrastructure.product_models import Product
from pyrb.modules.mdm.infrastructure.uom_models import UnitOfMeasure
from pyrb.modules.org.infrastructure.models import Branch, Organization
from pyrb.modules.procurement.application import permissions as pperms
from pyrb.modules.procurement.infrastructure.models import ContractRevision
from pyrb.platform.audit.models import AuditEvent
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = [pytest.mark.db, pytest.mark.security]
PASSWORD = "p31-api-password"
ALL = frozenset(code for code, _ in pperms.PERMISSIONS)
MAUND_FACTOR = Decimal("37.32417216")


def _dec(value) -> Decimal:
    return Decimal(str(value))


def _uniq(prefix: str) -> str:
    return f"{prefix}{uuid7().hex[-12:].upper()}"


def _add_user(session, org_id, codes):
    user = User(
        id=uuid7(),
        login_identity=f"p31-{uuid7()}@example.com",
        password_hash=hash_password(PASSWORD),
        display_name="P31 API",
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
    return user, membership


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
        org = Organization(id=uuid7(), code=_uniq("P31"), name="P31 Org", status="active")
        other_org = Organization(id=uuid7(), code=_uniq("P32"), name="Other Org", status="active")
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
            organization_id=other_org.id,
            code="B2",
            name="Other Branch",
            status="active",
        )
        session.add_all([branch, other_branch])
        session.flush()
        supplier = Party(
            id=uuid7(),
            organization_id=org.id,
            party_type="organization",
            display_name="Paddy Supplier",
            display_name_normalized="paddy supplier",
            status="active",
            created_by_id=actor.id,
            updated_by_id=actor.id,
        )
        no_role_party = Party(
            id=uuid7(),
            organization_id=org.id,
            party_type="individual",
            display_name="Not A Supplier",
            display_name_normalized="not a supplier",
            status="active",
            created_by_id=actor.id,
            updated_by_id=actor.id,
        )
        session.add_all([supplier, no_role_party])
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
        service = Product(
            id=uuid7(),
            organization_id=org.id,
            code="SVC",
            name="Service",
            name_normalized="service",
            product_type="service",
            status="active",
            created_by_id=actor.id,
            updated_by_id=actor.id,
        )
        session.add_all([product, service])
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
        pc = UnitOfMeasure(
            id=uuid7(),
            organization_id=org.id,
            code="PC",
            name="Piece",
            dimension_code="count",
            factor_to_canonical=Decimal("1"),
            is_canonical=True,
            is_system_defined=True,
            is_active=True,
            created_by_id=actor.id,
            updated_by_id=actor.id,
        )
        session.add_all([kg, maund, pc])
        session.flush()
        admin, _ = _add_user(session, org.id, ALL)
        reader, _ = _add_user(session, org.id, {pperms.CONTRACTS_READ, pperms.PURCHASE_ORDERS_READ})
        other_admin, _ = _add_user(session, other_org.id, ALL)
        session.commit()
        return {
            "factory": factory,
            "org_id": org.id,
            "other_org_id": other_org.id,
            "branch_id": branch.id,
            "other_branch_id": other_branch.id,
            "supplier_id": supplier.id,
            "no_role_party_id": no_role_party.id,
            "product_id": product.id,
            "service_id": service.id,
            "kg_id": kg.id,
            "maund_id": maund.id,
            "pc_id": pc.id,
            "admin": admin.login_identity,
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


def _contract_payload(seed, **overrides):
    payload = {
        "branch_id": str(seed["branch_id"]),
        "supplier_party_id": str(seed["supplier_id"]),
        "contract_date": "2026-06-01",
        "effective_date": "2026-06-01",
        "expiry_date": "2026-12-31",
        "currency": "PKR",
    }
    payload.update(overrides)
    return payload


def _line_payload(seed, **overrides):
    payload = {
        "product_id": str(seed["product_id"]),
        "contracted_quantity": "100",
        "unit_id": str(seed["kg_id"]),
        "price_basis_quantity": "40",
        "price_basis_unit_id": str(seed["kg_id"]),
        "unit_price": "4000",
    }
    payload.update(overrides)
    return payload


def _po_payload(seed, **overrides):
    payload = {
        "branch_id": str(seed["branch_id"]),
        "supplier_party_id": str(seed["supplier_id"]),
        "order_date": "2026-07-01",
        "currency": "PKR",
    }
    payload.update(overrides)
    return payload


def _po_line_payload(seed, **overrides):
    payload = {
        "product_id": str(seed["product_id"]),
        "ordered_quantity": "60",
        "unit_id": str(seed["kg_id"]),
        "price_basis_quantity": "40",
        "price_basis_unit_id": str(seed["kg_id"]),
        "unit_price": "4000",
    }
    payload.update(overrides)
    return payload


def _approved_contract(client, seed, *, quantity="100"):
    params = {"org_id": str(seed["org_id"])}
    r = client.post(
        "/api/v1/procurement/contracts",
        params=params,
        json=_contract_payload(seed),
        headers={"Idempotency-Key": f"c-{uuid7()}"},
    )
    assert r.status_code == 201, r.text
    contract_id = r.json()["id"]
    r = client.post(
        f"/api/v1/procurement/contracts/{contract_id}/lines",
        params=params,
        json=_line_payload(seed, contracted_quantity=quantity),
    )
    assert r.status_code == 201, r.text
    line_id = r.json()["id"]
    r = client.post(f"/api/v1/procurement/contracts/{contract_id}/submit", params=params)
    assert r.status_code == 200, r.text
    r = client.post(f"/api/v1/procurement/contracts/{contract_id}/approve", params=params)
    assert r.status_code == 200, r.text
    return contract_id, line_id


def test_http_contract_po_lifecycle_allocation_amendment_and_audit(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    params = {"org_id": str(seed["org_id"])}
    client = _client(db_settings, seed["admin"])
    try:
        # Create contract with Idempotency-Key replay and conflicting payload guard.
        key = f"contract-{uuid7()}"
        body = _contract_payload(seed)
        r = client.post(
            "/api/v1/procurement/contracts",
            params=params,
            json=body,
            headers={"Idempotency-Key": key},
        )
        assert r.status_code == 201, r.text
        contract = r.json()
        contract_id = contract["id"]
        assert contract["contract_number"].startswith("PC-2026-")
        assert contract["status"] == "draft"
        assert _dec(contract["total_amount"]) == Decimal("0")
        replay = client.post(
            "/api/v1/procurement/contracts",
            params=params,
            json=body,
            headers={"Idempotency-Key": key},
        )
        assert replay.status_code == 201
        assert replay.json()["id"] == contract_id
        conflict = client.post(
            "/api/v1/procurement/contracts",
            params=params,
            json={**body, "notes": "different payload"},
            headers={"Idempotency-Key": key},
        )
        assert conflict.status_code == 409
        assert conflict.json()["code"] == "procurement.idempotency_conflict"

        # Line amount is server computed: 100 kg / 40 kg * PKR 4000 = 10000.00.
        r = client.post(
            f"/api/v1/procurement/contracts/{contract_id}/lines",
            params=params,
            json=_line_payload(seed),
        )
        assert r.status_code == 201, r.text
        line = r.json()
        assert _dec(line["line_amount"]) == Decimal("10000.00")
        assert line["calculation_trace"]["unrounded_amount"]
        assert line["unit_code_snapshot"] == "KG"
        line_id = line["id"]
        r = client.get(f"/api/v1/procurement/contracts/{contract_id}", params=params)
        assert r.status_code == 200, r.text
        detail = r.json()
        assert _dec(detail["contract"]["total_amount"]) == Decimal("10000.00")
        assert len(detail["lines"]) == 1
        assert _dec(detail["lines"][0]["remaining_quantity"]) == Decimal("100")

        # Draft header/line editing and optimistic version conflicts.
        r = client.patch(
            f"/api/v1/procurement/contracts/{contract_id}",
            params={**params, "expected_version": 99},
            json={"notes": "stale"},
        )
        assert r.status_code == 409
        assert r.json()["code"] == "procurement.version_conflict"
        r = client.patch(
            f"/api/v1/procurement/contracts/{contract_id}",
            params=params,
            json={"notes": "Seasonal paddy contract", "delivery_terms": "Mill gate"},
        )
        assert r.status_code == 200, r.text
        assert r.json()["notes"] == "Seasonal paddy contract"
        r = client.patch(
            f"/api/v1/procurement/contracts/{contract_id}/lines/{line_id}",
            params=params,
            json={"contracted_quantity": "100"},
        )
        assert r.status_code == 200, r.text

        r = client.post(f"/api/v1/procurement/contracts/{contract_id}/submit", params=params)
        assert r.status_code == 200 and r.json()["status"] == "pending_approval"
        # Idempotent repeat submit emits no error/duplicate state.
        assert (
            client.post(
                f"/api/v1/procurement/contracts/{contract_id}/submit", params=params
            ).status_code
            == 200
        )
        r = client.post(f"/api/v1/procurement/contracts/{contract_id}/approve", params=params)
        assert r.status_code == 200 and r.json()["status"] == "approved"
        assert r.json()["revision"] == 1
        assert (
            client.post(
                f"/api/v1/procurement/contracts/{contract_id}/approve", params=params
            ).status_code
            == 200
        )
        # Draft edits are forbidden after approval.
        r = client.patch(
            f"/api/v1/procurement/contracts/{contract_id}",
            params=params,
            json={"notes": "should fail"},
        )
        assert r.status_code == 409
        assert r.json()["code"] == "procurement.invalid_transition"

        # Contract-linked purchase order consumes allocation on approval.
        r = client.post(
            "/api/v1/procurement/purchase-orders",
            params=params,
            json=_po_payload(seed, contract_id=contract_id),
        )
        assert r.status_code == 201, r.text
        po = r.json()
        assert po["order_number"].startswith("PO-2026-")
        assert po["status"] == "draft"
        po_id = po["id"]
        r = client.post(
            f"/api/v1/procurement/purchase-orders/{po_id}/lines",
            params=params,
            json=_po_line_payload(seed, contract_line_id=line_id),
        )
        assert r.status_code == 201, r.text
        po_line = r.json()
        assert _dec(po_line["line_amount"]) == Decimal("6000.00")
        assert (
            client.post(
                f"/api/v1/procurement/purchase-orders/{po_id}/submit", params=params
            ).status_code
            == 200
        )
        r = client.post(f"/api/v1/procurement/purchase-orders/{po_id}/approve", params=params)
        assert r.status_code == 200 and r.json()["status"] == "approved"
        r = client.get(f"/api/v1/procurement/contracts/{contract_id}", params=params)
        assert _dec(r.json()["lines"][0]["allocated_quantity"]) == Decimal("60")
        assert _dec(r.json()["lines"][0]["remaining_quantity"]) == Decimal("40")

        # Over-allocation on a second order is rejected atomically.
        r = client.post(
            "/api/v1/procurement/purchase-orders",
            params=params,
            json=_po_payload(seed, contract_id=contract_id),
        )
        po2_id = r.json()["id"]
        assert (
            client.post(
                f"/api/v1/procurement/purchase-orders/{po2_id}/lines",
                params=params,
                json=_po_line_payload(seed, contract_line_id=line_id, ordered_quantity="50"),
            ).status_code
            == 201
        )
        assert (
            client.post(
                f"/api/v1/procurement/purchase-orders/{po2_id}/submit", params=params
            ).status_code
            == 200
        )
        r = client.post(f"/api/v1/procurement/purchase-orders/{po2_id}/approve", params=params)
        assert r.status_code == 409
        assert r.json()["code"] == "procurement.insufficient_allocation"

        # Issue then cancel releases allocation.
        assert (
            client.post(
                f"/api/v1/procurement/purchase-orders/{po_id}/issue", params=params
            ).status_code
            == 200
        )
        r = client.post(
            f"/api/v1/procurement/purchase-orders/{po_id}/cancel",
            params=params,
            json={"reason": "Supplier request"},
        )
        assert r.status_code == 200 and r.json()["status"] == "cancelled"
        r = client.get(f"/api/v1/procurement/contracts/{contract_id}", params=params)
        assert _dec(r.json()["lines"][0]["allocated_quantity"]) == Decimal("0")
        assert _dec(r.json()["lines"][0]["remaining_quantity"]) == Decimal("100")

        # Amendment reducing below allocated is rejected; valid amendment snapshots.
        r = client.post(
            "/api/v1/procurement/purchase-orders",
            params=params,
            json=_po_payload(seed, contract_id=contract_id),
        )
        po3_id = r.json()["id"]
        assert (
            client.post(
                f"/api/v1/procurement/purchase-orders/{po3_id}/lines",
                params=params,
                json=_po_line_payload(seed, contract_line_id=line_id),
            ).status_code
            == 201
        )
        assert (
            client.post(
                f"/api/v1/procurement/purchase-orders/{po3_id}/submit", params=params
            ).status_code
            == 200
        )
        assert (
            client.post(
                f"/api/v1/procurement/purchase-orders/{po3_id}/approve", params=params
            ).status_code
            == 200
        )
        r = client.post(
            f"/api/v1/procurement/contracts/{contract_id}/amend",
            params=params,
            json={
                "reason": "Reduce to 50",
                "lines": [{"line_id": line_id, "contracted_quantity": "50"}],
            },
        )
        assert r.status_code == 409
        assert r.json()["code"] == "procurement.insufficient_allocation"
        r = client.post(
            f"/api/v1/procurement/contracts/{contract_id}/amend",
            params=params,
            json={
                "reason": "Increase season volume",
                "lines": [{"line_id": line_id, "contracted_quantity": "150"}],
            },
        )
        assert r.status_code == 200, r.text
        assert r.json()["revision"] == 2
        session = seed["factory"]()
        try:
            revisions = (
                session.execute(
                    select(ContractRevision)
                    .where(ContractRevision.contract_id == uuid.UUID(contract_id))
                    .order_by(ContractRevision.revision_no)
                )
                .scalars()
                .all()
            )
            assert [r.revision_no for r in revisions] == [1, 2]
            assert revisions[0].snapshot["lines"][0]["contracted_quantity"] == "100.000"
            assert revisions[1].snapshot["lines"][0]["contracted_quantity"] == "150.000"
        finally:
            session.close()

        # Contract with active consuming PO cannot be cancelled; close works.
        r = client.post(f"/api/v1/procurement/contracts/{contract_id}/cancel", params=params)
        assert r.status_code == 409
        assert r.json()["code"] == "procurement.contract_in_use"
        r = client.post(
            f"/api/v1/procurement/contracts/{contract_id}/close",
            params=params,
            json={"reason": "Season complete"},
        )
        assert r.status_code == 200 and r.json()["status"] == "closed"
        assert (
            client.post(
                f"/api/v1/procurement/contracts/{contract_id}/close", params=params
            ).status_code
            == 200
        )

        # Audit events were persisted in the same transaction with stable actions.
        session = seed["factory"]()
        try:
            actions = (
                session.execute(
                    select(AuditEvent.action).where(AuditEvent.resource_id == contract_id)
                )
                .scalars()
                .all()
            )
            assert "procurement.contract.created" in actions
            assert "procurement.contract.submitted" in actions
            assert "procurement.contract.approved" in actions
            assert "procurement.contract.amended" in actions
            assert "procurement.contract.closed" in actions
            assert actions.count("procurement.contract.approved") == 1
        finally:
            session.close()
    finally:
        client.__exit__(None, None, None)


def test_http_permissions_filters_eligibility_and_org_isolation(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    params = {"org_id": str(seed["org_id"])}
    reader = _client(db_settings, seed["reader"])
    admin = _client(db_settings, seed["admin"])
    other = _client(db_settings, seed["other_admin"])
    try:
        contract_id, _line_id = _approved_contract(admin, seed)
        assert (
            reader.get(f"/api/v1/procurement/contracts/{contract_id}", params=params).status_code
            == 200
        )
        assert (
            reader.post(
                "/api/v1/procurement/contracts", params=params, json=_contract_payload(seed)
            ).status_code
            == 403
        )
        assert (
            reader.post(
                f"/api/v1/procurement/contracts/{contract_id}/approve", params=params
            ).status_code
            == 403
        )
        assert (
            reader.post(
                "/api/v1/procurement/purchase-orders",
                params=params,
                json=_po_payload(seed),
            ).status_code
            == 403
        )

        # Cross-org document read is indistinguishable from missing.
        other_params = {"org_id": str(seed["other_org_id"])}
        r = other.get(f"/api/v1/procurement/contracts/{contract_id}", params=other_params)
        assert r.status_code == 404
        assert r.json()["code"] == "procurement.contract_not_found"
        # Foreign branch/supplier are rejected, not leaked.
        r = admin.post(
            "/api/v1/procurement/contracts",
            params=params,
            json=_contract_payload(seed, branch_id=str(seed["other_branch_id"])),
        )
        assert r.status_code == 422
        r = admin.post(
            "/api/v1/procurement/contracts",
            params=params,
            json=_contract_payload(seed, supplier_party_id=str(seed["no_role_party_id"])),
        )
        assert r.status_code == 422
        assert r.json()["code"] == "procurement.supplier_not_eligible"
        r = admin.post(
            "/api/v1/procurement/contracts",
            params=params,
            json=_contract_payload(seed, currency="12A"),
        )
        assert r.status_code == 422
        assert r.json()["code"] == "procurement.invalid"

        # Invalid product/service/unit/date/qty lines raise actionable codes.
        r = admin.post(
            "/api/v1/procurement/contracts",
            params=params,
            json=_contract_payload(seed),
        )
        cid = r.json()["id"]
        checks = [
            (
                _line_payload(seed, product_id=str(seed["service_id"])),
                "procurement.product_not_eligible",
            ),
            (
                _line_payload(seed, unit_id=str(seed["pc_id"])),
                "procurement.unit_incompatible",
            ),
            (
                _line_payload(seed, contracted_quantity="0"),
                "procurement.quantity_invalid",
            ),
            (
                _line_payload(
                    seed,
                    delivery_window_start_date="2026-08-01",
                    delivery_window_end_date="2026-07-01",
                ),
                "procurement.invalid",
            ),
        ]
        for payload, expected_code in checks:
            r = admin.post(
                f"/api/v1/procurement/contracts/{cid}/lines",
                params=params,
                json=payload,
            )
            assert r.status_code in (409, 422), r.text
            assert r.json()["code"] == expected_code, r.text

        # Filtering/pagination/filter validation.
        r = admin.get(
            "/api/v1/procurement/contracts",
            params={
                **params,
                "status": "approved",
                "supplier_party_id": str(seed["supplier_id"]),
                "branch_id": str(seed["branch_id"]),
                "product_id": str(seed["product_id"]),
                "date_from": "2026-01-01",
                "date_to": "2026-12-31",
                "limit": 2,
                "offset": 0,
            },
        )
        assert r.status_code == 200, r.text
        assert [c["id"] for c in r.json()] == [contract_id]
        bad = admin.get("/api/v1/procurement/contracts", params={**params, "status": "bogus"})
        assert bad.status_code == 422
        assert bad.json()["code"] == "procurement.invalid"

        # Expired/out-of-window contract rejects a new linked order.
        r = admin.post(
            "/api/v1/procurement/purchase-orders",
            params=params,
            json=_po_payload(seed, contract_id=contract_id, order_date="2027-01-05"),
        )
        assert r.status_code == 409
        assert r.json()["code"] == "procurement.contract_expired"

        # Supplier deactivation: historical contract remains readable, new PO refused.
        session = seed["factory"]()
        try:
            from sqlalchemy import update

            session.execute(
                update(Party).where(Party.id == seed["supplier_id"]).values(status="inactive")
            )
            session.commit()
        finally:
            session.close()
        assert (
            admin.get(f"/api/v1/procurement/contracts/{contract_id}", params=params).status_code
            == 200
        )
        r = admin.post(
            "/api/v1/procurement/purchase-orders",
            params=params,
            json=_po_payload(seed, contract_id=contract_id),
        )
        assert r.status_code == 422
        assert r.json()["code"] == "procurement.supplier_not_eligible"
    finally:
        reader.__exit__(None, None, None)
        admin.__exit__(None, None, None)
        other.__exit__(None, None, None)


def test_http_standalone_po_and_maund_unit_contract(db_settings, db_engine) -> None:
    seed = _seed(db_engine)
    params = {"org_id": str(seed["org_id"])}
    admin = _client(db_settings, seed["admin"])
    try:
        # Standalone PO: no contract required, no allocation created.
        r = admin.post(
            "/api/v1/procurement/purchase-orders",
            params=params,
            json=_po_payload(seed, external_ref="STANDALONE-1"),
        )
        assert r.status_code == 201, r.text
        po_id = r.json()["id"]
        r = admin.post(
            f"/api/v1/procurement/purchase-orders/{po_id}/lines",
            params=params,
            json=_po_line_payload(seed),
        )
        assert r.status_code == 201, r.text
        assert (
            admin.post(
                f"/api/v1/procurement/purchase-orders/{po_id}/submit", params=params
            ).status_code
            == 200
        )
        assert (
            admin.post(
                f"/api/v1/procurement/purchase-orders/{po_id}/approve", params=params
            ).status_code
            == 200
        )
        assert (
            admin.post(
                f"/api/v1/procurement/purchase-orders/{po_id}/issue", params=params
            ).status_code
            == 200
        )
        # Duplicate external_ref is a 409 conflict.
        dup = admin.post(
            "/api/v1/procurement/purchase-orders",
            params=params,
            json=_po_payload(seed, external_ref="STANDALONE-1"),
        )
        assert dup.status_code == 409
        assert dup.json()["code"] == "procurement.duplicate_reference"

        # Configured maund contract with kg purchase order uses snapshot factors.
        r = admin.post(
            "/api/v1/procurement/contracts",
            params=params,
            json=_contract_payload(seed, contract_date="2026-06-01"),
        )
        contract_id = r.json()["id"]
        r = admin.post(
            f"/api/v1/procurement/contracts/{contract_id}/lines",
            params=params,
            json=_line_payload(
                seed,
                contracted_quantity="100",
                unit_id=str(seed["maund_id"]),
                price_basis_quantity="1",
                price_basis_unit_id=str(seed["maund_id"]),
                unit_price="4000",
            ),
        )
        assert r.status_code == 201, r.text
        maund_line = r.json()
        assert maund_line["unit_code_snapshot"] == "MAUND"
        assert _dec(maund_line["unit_factor_snapshot"]) == MAUND_FACTOR
        line_id = maund_line["id"]
        assert (
            admin.post(
                f"/api/v1/procurement/contracts/{contract_id}/submit", params=params
            ).status_code
            == 200
        )
        assert (
            admin.post(
                f"/api/v1/procurement/contracts/{contract_id}/approve", params=params
            ).status_code
            == 200
        )
        r = admin.post(
            "/api/v1/procurement/purchase-orders",
            params=params,
            json=_po_payload(seed, contract_id=contract_id),
        )
        po2_id = r.json()["id"]
        r = admin.post(
            f"/api/v1/procurement/purchase-orders/{po2_id}/lines",
            params=params,
            json=_po_line_payload(
                seed,
                contract_line_id=line_id,
                ordered_quantity="100",
                unit_id=str(seed["kg_id"]),
                price_basis_quantity="1",
                price_basis_unit_id=str(seed["maund_id"]),
                unit_price="4000",
            ),
        )
        assert r.status_code == 201, r.text
        assert (
            admin.post(
                f"/api/v1/procurement/purchase-orders/{po2_id}/submit", params=params
            ).status_code
            == 200
        )
        assert (
            admin.post(
                f"/api/v1/procurement/purchase-orders/{po2_id}/approve", params=params
            ).status_code
            == 200
        )
        detail = admin.get(f"/api/v1/procurement/contracts/{contract_id}", params=params).json()
        allocated = _dec(detail["lines"][0]["allocated_quantity"])
        assert allocated > Decimal("0")
        assert allocated == (Decimal("100") / MAUND_FACTOR).quantize(Decimal("0.000000000001"))
    finally:
        admin.__exit__(None, None, None)


def test_create_idempotency_returns_original_after_master_data_deactivation(
    db_settings, db_engine
) -> None:
    seed = _seed(db_engine)
    client = _client(db_settings, seed["admin"])
    params = {"org_id": str(seed["org_id"])}
    contract_key = f"contract-deact-{uuid7()}"
    contract_body = _contract_payload(seed)
    first = client.post(
        "/api/v1/procurement/contracts",
        params=params,
        json=contract_body,
        headers={"Idempotency-Key": contract_key},
    )
    assert first.status_code == 201, first.text

    def set_supplier_status(status: str) -> None:
        session = seed["factory"]()
        try:
            session.execute(
                sa.text("UPDATE mdm.party SET status = :status WHERE id = :id"),
                {"status": status, "id": seed["supplier_id"]},
            )
            session.commit()
        finally:
            session.close()

    set_supplier_status("inactive")
    replay = client.post(
        "/api/v1/procurement/contracts",
        params=params,
        json=contract_body,
        headers={"Idempotency-Key": contract_key},
    )
    assert replay.status_code == 201, replay.text
    assert replay.json()["id"] == first.json()["id"]

    set_supplier_status("active")
    po_key = f"po-deact-{uuid7()}"
    po_body = _po_payload(seed)
    po_first = client.post(
        "/api/v1/procurement/purchase-orders",
        params=params,
        json=po_body,
        headers={"Idempotency-Key": po_key},
    )
    assert po_first.status_code == 201, po_first.text
    set_supplier_status("inactive")
    po_replay = client.post(
        "/api/v1/procurement/purchase-orders",
        params=params,
        json=po_body,
        headers={"Idempotency-Key": po_key},
    )
    assert po_replay.status_code == 201, po_replay.text
    assert po_replay.json()["id"] == po_first.json()["id"]
