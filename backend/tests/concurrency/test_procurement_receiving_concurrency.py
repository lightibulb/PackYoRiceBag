"""P3.4 purchase receipt concurrency proofs: real PostgreSQL, independent sessions.

Barrier-started races cover duplicate posting, idempotent retry, duplicate
receipt creation, last-remaining commitment quantity consumption, duplicate
reversal, and posting racing upstream ticket voiding.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from threading import Barrier, Thread

import pytest
from sqlalchemy import func, select

from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.infrastructure.models import User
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
    gate_entries,
    purchase_orders,
    quality_inspections,
    quality_specifications,
    receipts,
    stations,
    tickets,
)
from pyrb.modules.procurement.domain.errors import (
    IneligibleTicketError,
    PurchaseOrderInUseError,
    ReceiptCommitmentNotEligibleError,
    ReceiptDuplicateError,
    ReceiptNotDraftError,
    ReceiptNotPostedError,
    ReceiptOverQuantityError,
    ReceiptQualityNotEligibleError,
)
from pyrb.modules.procurement.infrastructure.quality_models import (
    QualityDecision,
    QualityInspection,
)
from pyrb.modules.procurement.infrastructure.receipt_models import PurchaseReceipt
from pyrb.modules.procurement.infrastructure.weighbridge_models import WeighbridgeTicket
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = [pytest.mark.concurrency, pytest.mark.db, pytest.mark.timeout(180)]
ALL = frozenset(code for code, _ in pperms.PERMISSIONS)
TODAY = datetime.now(UTC).date()


def _uniq(prefix: str) -> str:
    return f"{prefix}{uuid7().hex[-12:].upper()}"


def _seed(db_engine):
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        actor = User(
            id=uuid7(),
            login_identity=f"p34race-{uuid7()}@example.com",
            password_hash="x",
            display_name="P34 Race",
            is_active=True,
        )
        session.add(actor)
        session.flush()
        org = Organization(id=uuid7(), code=_uniq("R34"), name="Receipt Race Org", status="active")
        session.add(org)
        session.flush()
        branch = Branch(id=uuid7(), organization_id=org.id, code="B1", name="Main", status="active")
        supplier = Party(
            id=uuid7(),
            organization_id=org.id,
            party_type="organization",
            display_name="Receipt Race Supplier",
            display_name_normalized="receipt race supplier",
            status="active",
            created_by_id=actor.id,
            updated_by_id=actor.id,
        )
        session.add_all([branch, supplier])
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
        warehouse = Warehouse(
            id=uuid7(),
            organization_id=org.id,
            branch_id=branch.id,
            code=_uniq("WH"),
            name="Main Warehouse",
            status="active",
        )
        session.add_all([product, kg, warehouse])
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
        session.add(location)
        session.commit()
        context = AuthorizationContext(user_id=actor.id, org_id=org.id, permissions=ALL)
        seed = {
            "factory": factory,
            "org_id": org.id,
            "branch_id": branch.id,
            "supplier_id": supplier.id,
            "product_id": product.id,
            "kg_id": kg.id,
            "warehouse_id": warehouse.id,
            "location_id": location.id,
            "context": context,
            "actor_id": actor.id,
        }
    finally:
        session.close()
    station_session = factory()
    try:
        station = stations.handle_create_station(
            station_session,
            seed["context"],
            branch_id=seed["branch_id"],
            code="WB-01",
            name="Main",
        )
        seed["station_id"] = station.id
    finally:
        station_session.close()
    return seed


def _contract_po(seed, *, ordered: str = "10000"):
    session = seed["factory"]()
    try:
        contract = contracts.handle_create_contract(
            session,
            seed["context"],
            branch_id=seed["branch_id"],
            supplier_party_id=seed["supplier_id"],
            contract_date=TODAY,
            effective_date=TODAY - timedelta(days=30),
            expiry_date=TODAY + timedelta(days=365),
            currency="PKR",
        )
        contract_line = contracts.handle_add_contract_line(
            session,
            seed["context"],
            contract_id=contract.id,
            product_id=seed["product_id"],
            contracted_quantity=ordered,
            unit_id=seed["kg_id"],
            price_basis_quantity="1",
            price_basis_unit_id=seed["kg_id"],
            unit_price="100",
        )
        contracts.handle_submit_contract(session, seed["context"], contract_id=contract.id)
        contracts.handle_approve_contract(session, seed["context"], contract_id=contract.id)
        po = purchase_orders.handle_create_purchase_order(
            session,
            seed["context"],
            branch_id=seed["branch_id"],
            supplier_party_id=seed["supplier_id"],
            contract_id=contract.id,
            order_date=TODAY,
            currency="PKR",
        )
        po_line = purchase_orders.handle_add_purchase_order_line(
            session,
            seed["context"],
            po_id=po.id,
            product_id=seed["product_id"],
            contract_line_id=contract_line.id,
            ordered_quantity=ordered,
            unit_id=seed["kg_id"],
            price_basis_quantity="1",
            price_basis_unit_id=seed["kg_id"],
            unit_price="100",
        )
        purchase_orders.handle_submit_purchase_order(session, seed["context"], po_id=po.id)
        purchase_orders.handle_approve_purchase_order(session, seed["context"], po_id=po.id)
        purchase_orders.handle_issue_purchase_order(session, seed["context"], po_id=po.id)
        return contract.id, po.id, po_line.id
    finally:
        session.close()


def _quality_setup(seed, *, contract_id, suffix: str):
    session = seed["factory"]()
    try:
        parameter = quality_specifications.handle_create_parameter(
            session,
            seed["context"],
            code=f"MOIST-{suffix}",
            name=f"Moisture {suffix}",
        )
        policy = quality_specifications.handle_create_policy(
            session,
            seed["context"],
            code=f"M-POL-{suffix}",
            policy_type="moisture_direct_percentage_point",
            calculation_basis="original_net_load",
            effective_from=TODAY - timedelta(days=1),
            effective_to=TODAY + timedelta(days=365),
            parameter_id=parameter.id,
            reference_value="14",
        )
        for target in ("approved", "active"):
            quality_specifications.handle_transition_policy(
                session, seed["context"], policy_id=policy.id, target=target
            )
        specification = quality_specifications.handle_create_specification(
            session,
            seed["context"],
            code=f"PADDY-{suffix}",
            effective_from=TODAY - timedelta(days=1),
            effective_to=TODAY + timedelta(days=365),
            contract_id=contract_id,
            requirements=[
                {
                    "parameter_id": parameter.id,
                    "deduction_policy_id": policy.id,
                    "required": True,
                }
            ],
        )
        for target in ("approved", "active"):
            quality_specifications.handle_transition_specification(
                session,
                seed["context"],
                specification_id=specification.id,
                target=target,
            )
        return parameter.id, specification.id
    finally:
        session.close()


def _finalized_inspection(
    seed,
    *,
    vehicle: str,
    contract_id: uuid.UUID,
    po_id: uuid.UUID,
    po_line_id: uuid.UUID,
    parameter_id: uuid.UUID,
    spec_id: uuid.UUID,
    loaded: str = "18000",
    empty: str = "8000",
):
    session = seed["factory"]()
    try:
        gate = gate_entries.handle_register_gate_entry(
            session,
            seed["context"],
            branch_id=seed["branch_id"],
            vehicle_registration=vehicle,
            supplier_party_id=seed["supplier_id"],
            contract_id=contract_id,
            purchase_order_id=po_id,
            purchase_order_line_id=po_line_id,
            expected_product_id=seed["product_id"],
        )
        ticket = tickets.handle_create_ticket(
            session,
            seed["context"],
            gate_entry_id=gate.id,
            station_id=seed["station_id"],
        )
        for role, weight in (("loaded", loaded), ("empty", empty)):
            tickets.handle_record_measurement(
                session,
                seed["context"],
                ticket_id=ticket.id,
                measurement_role=role,
                weight_value=weight,
                unit_id=seed["kg_id"],
                measured_at=datetime.now(UTC),
            )
        tickets.handle_finalize_ticket(session, seed["context"], ticket_id=ticket.id)
        inspection = quality_inspections.handle_create_inspection(
            session,
            seed["context"],
            weighbridge_ticket_id=ticket.id,
            specification_id=spec_id,
        )
        sample = quality_inspections.handle_record_sample(
            session, seed["context"], inspection_id=inspection.id
        )
        quality_inspections.handle_record_observation(
            session,
            seed["context"],
            inspection_id=inspection.id,
            sample_id=sample.id,
            parameter_id=parameter_id,
            value="18",
        )
        quality_inspections.handle_evaluate(session, seed["context"], inspection_id=inspection.id)
        quality_inspections.handle_finalize_decision(
            session,
            seed["context"],
            inspection_id=inspection.id,
            outcome="accepted",
        )
        return {
            "gate_id": gate.id,
            "ticket_id": ticket.id,
            "inspection_id": inspection.id,
        }
    finally:
        session.close()


def _create_draft(seed, inspection_id: uuid.UUID, *, key: str | None = None) -> uuid.UUID:
    session = seed["factory"]()
    try:
        return receipts.handle_create_receipt(
            session,
            seed["context"],
            quality_inspection_id=inspection_id,
            warehouse_id=seed["warehouse_id"],
            location_id=seed["location_id"],
            idempotency_key=key or f"pr-{uuid7()}",
        ).id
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


# --- Concurrent posting of the same draft -----------------------------------


def test_concurrent_post_same_receipt_only_one_movement(db_engine) -> None:
    seed = _seed(db_engine)
    contract_id, po_id, po_line_id = _contract_po(seed)
    parameter_id, spec_id = _quality_setup(seed, contract_id=contract_id, suffix="POST")
    delivery = _finalized_inspection(
        seed,
        vehicle="RC-01",
        contract_id=contract_id,
        po_id=po_id,
        po_line_id=po_line_id,
        parameter_id=parameter_id,
        spec_id=spec_id,
    )
    receipt_id = _create_draft(seed, delivery["inspection_id"])

    def post():
        session = seed["factory"]()
        try:
            return receipts.handle_post_receipt(
                session,
                seed["context"],
                receipt_id=receipt_id,
                idempotency_key=f"post-{uuid7()}",
            ).id
        finally:
            session.close()

    results = _run_together([post, post])
    successes = [r for r in results if r[0] == "ok"]
    errors = [r[1] for r in results if r[0] == "error"]
    assert len(successes) == 1, results
    assert all(isinstance(exc, ReceiptNotDraftError) for exc in errors), errors
    session = seed["factory"]()
    try:
        receipt = session.get(PurchaseReceipt, receipt_id)
        assert receipt.status == "posted"
        assert (
            session.execute(
                select(func.count())
                .select_from(StockMovement)
                .where(StockMovement.source_document_id == receipt_id)
            ).scalar_one()
            == 1
        )
        assert (
            session.execute(
                select(func.count())
                .select_from(InventoryLot)
                .where(InventoryLot.origin_document_id == receipt_id)
            ).scalar_one()
            == 1
        )
        balance = session.execute(
            select(StockBalance).where(StockBalance.lot_id == receipt.lot_id)
        ).scalar_one()
        assert Decimal(balance.on_hand_qty) == Decimal("10000.000000000000")
    finally:
        session.close()


def test_concurrent_post_same_idempotency_key_returns_same_receipt(db_engine) -> None:
    seed = _seed(db_engine)
    contract_id, po_id, po_line_id = _contract_po(seed)
    parameter_id, spec_id = _quality_setup(seed, contract_id=contract_id, suffix="POSTID")
    delivery = _finalized_inspection(
        seed,
        vehicle="RC-02",
        contract_id=contract_id,
        po_id=po_id,
        po_line_id=po_line_id,
        parameter_id=parameter_id,
        spec_id=spec_id,
    )
    receipt_id = _create_draft(seed, delivery["inspection_id"])
    key = f"post-same-{uuid7()}"

    def post():
        session = seed["factory"]()
        try:
            return receipts.handle_post_receipt(
                session,
                seed["context"],
                receipt_id=receipt_id,
                idempotency_key=key,
            ).id
        finally:
            session.close()

    results = _run_together([post, post])
    assert all(r[0] == "ok" for r in results), results
    assert {r[1] for r in results} == {receipt_id}
    session = seed["factory"]()
    try:
        assert (
            session.execute(
                select(func.count())
                .select_from(StockMovement)
                .where(StockMovement.source_document_id == receipt_id)
            ).scalar_one()
            == 1
        )
    finally:
        session.close()


# --- Concurrent receipt creation from the same source -----------------------


def test_concurrent_create_receipts_same_source_only_one_active(db_engine) -> None:
    seed = _seed(db_engine)
    contract_id, po_id, po_line_id = _contract_po(seed)
    parameter_id, spec_id = _quality_setup(seed, contract_id=contract_id, suffix="CREATE")
    delivery = _finalized_inspection(
        seed,
        vehicle="RC-03",
        contract_id=contract_id,
        po_id=po_id,
        po_line_id=po_line_id,
        parameter_id=parameter_id,
        spec_id=spec_id,
    )

    def create():
        session = seed["factory"]()
        try:
            return receipts.handle_create_receipt(
                session,
                seed["context"],
                quality_inspection_id=delivery["inspection_id"],
                warehouse_id=seed["warehouse_id"],
                location_id=seed["location_id"],
                idempotency_key=f"pr-{uuid7()}",
            ).id
        finally:
            session.close()

    results = _run_together([create, create])
    successes = [r for r in results if r[0] == "ok"]
    errors = [r[1] for r in results if r[0] == "error"]
    assert len(successes) == 1, results
    assert all(isinstance(exc, ReceiptDuplicateError) for exc in errors), errors
    session = seed["factory"]()
    try:
        rows = (
            session.execute(
                select(PurchaseReceipt).where(
                    PurchaseReceipt.quality_inspection_id == delivery["inspection_id"]
                )
            )
            .scalars()
            .all()
        )
        assert len(rows) == 1
    finally:
        session.close()


# --- Concurrent consumption of last remaining commitment quantity -----------


def test_concurrent_posting_consumes_last_remaining_quantity_once(db_engine) -> None:
    seed = _seed(db_engine)
    contract_id, po_id, po_line_id = _contract_po(seed, ordered="10000")
    parameter_id, spec_id = _quality_setup(seed, contract_id=contract_id, suffix="REMAIN")
    first = _finalized_inspection(
        seed,
        vehicle="RC-04",
        contract_id=contract_id,
        po_id=po_id,
        po_line_id=po_line_id,
        parameter_id=parameter_id,
        spec_id=spec_id,
    )
    second = _finalized_inspection(
        seed,
        vehicle="RC-05",
        contract_id=contract_id,
        po_id=po_id,
        po_line_id=po_line_id,
        parameter_id=parameter_id,
        spec_id=spec_id,
    )
    receipt_a = _create_draft(seed, first["inspection_id"])
    receipt_b = _create_draft(seed, second["inspection_id"])

    def post(receipt_id):
        session = seed["factory"]()
        try:
            return receipts.handle_post_receipt(
                session,
                seed["context"],
                receipt_id=receipt_id,
                idempotency_key=f"post-{uuid7()}",
            ).id
        finally:
            session.close()

    results = _run_together([lambda: post(receipt_a), lambda: post(receipt_b)])
    successes = [r for r in results if r[0] == "ok"]
    errors = [r[1] for r in results if r[0] == "error"]
    assert len(successes) == 1, results
    assert all(isinstance(exc, ReceiptOverQuantityError) for exc in errors), errors
    session = seed["factory"]()
    try:
        posted = (
            session.execute(
                select(PurchaseReceipt).where(
                    PurchaseReceipt.status == "posted",
                    PurchaseReceipt.quality_inspection_id.in_(
                        (first["inspection_id"], second["inspection_id"])
                    ),
                )
            )
            .scalars()
            .all()
        )
        assert len(posted) == 1
        movements = (
            session.execute(
                select(StockMovement).where(
                    StockMovement.source_document_id.in_((receipt_a, receipt_b))
                )
            )
            .scalars()
            .all()
        )
        assert len(movements) == 1
        assert Decimal(movements[0].quantity_delta) == Decimal("10000")
    finally:
        session.close()


# --- Concurrent reversal ----------------------------------------------------


def test_concurrent_reversal_only_one_succeeds(db_engine) -> None:
    seed = _seed(db_engine)
    contract_id, po_id, po_line_id = _contract_po(seed)
    parameter_id, spec_id = _quality_setup(seed, contract_id=contract_id, suffix="REV")
    delivery = _finalized_inspection(
        seed,
        vehicle="RC-06",
        contract_id=contract_id,
        po_id=po_id,
        po_line_id=po_line_id,
        parameter_id=parameter_id,
        spec_id=spec_id,
    )
    receipt_id = _create_draft(seed, delivery["inspection_id"])
    session = seed["factory"]()
    try:
        receipts.handle_post_receipt(
            session,
            seed["context"],
            receipt_id=receipt_id,
            idempotency_key=f"post-{uuid7()}",
        )
    finally:
        session.close()

    def reverse():
        session = seed["factory"]()
        try:
            return receipts.handle_reverse_receipt(
                session,
                seed["context"],
                receipt_id=receipt_id,
                reason="Concurrent reversal",
                idempotency_key=f"rev-{uuid7()}",
            ).id
        finally:
            session.close()

    results = _run_together([reverse, reverse])
    successes = [r for r in results if r[0] == "ok"]
    errors = [r[1] for r in results if r[0] == "error"]
    assert len(successes) == 1, results
    assert all(isinstance(exc, ReceiptNotPostedError) for exc in errors), errors
    session = seed["factory"]()
    try:
        receipt = session.get(PurchaseReceipt, receipt_id)
        assert receipt.status == "reversed"
        movements = (
            session.execute(
                select(StockMovement)
                .where(StockMovement.source_document_id == receipt_id)
                .order_by(StockMovement.movement_kind)
            )
            .scalars()
            .all()
        )
        assert len(movements) == 2
        assert {m.movement_kind for m in movements} == {"receipt", "reversal"}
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
        assert len(reversal_txns) == 1
        balance = session.execute(
            select(StockBalance).where(StockBalance.lot_id == receipt.lot_id)
        ).scalar_one()
        assert Decimal(balance.on_hand_qty) == Decimal("0")
    finally:
        session.close()


# --- Posting racing upstream ticket invalidation ----------------------------


def test_concurrent_post_vs_ticket_void(db_engine) -> None:
    seed = _seed(db_engine)
    contract_id, po_id, po_line_id = _contract_po(seed)
    parameter_id, spec_id = _quality_setup(seed, contract_id=contract_id, suffix="RACEVOID")
    delivery = _finalized_inspection(
        seed,
        vehicle="RC-07",
        contract_id=contract_id,
        po_id=po_id,
        po_line_id=po_line_id,
        parameter_id=parameter_id,
        spec_id=spec_id,
    )
    receipt_id = _create_draft(seed, delivery["inspection_id"])

    def post():
        session = seed["factory"]()
        try:
            return receipts.handle_post_receipt(
                session,
                seed["context"],
                receipt_id=receipt_id,
                idempotency_key=f"post-{uuid7()}",
            ).id
        finally:
            session.close()

    def void_ticket():
        session = seed["factory"]()
        try:
            return tickets.handle_void_ticket(
                session,
                seed["context"],
                ticket_id=delivery["ticket_id"],
                reason="Concurrent ticket void",
                idempotency_key=f"void-{uuid7()}",
            ).id
        finally:
            session.close()

    results = _run_together([post, void_ticket])
    post_result, void_result = results
    assert void_result[0] == "ok", results
    if post_result[0] == "ok":
        assert isinstance(post_result[1], uuid.UUID)
    else:
        assert isinstance(post_result[1], IneligibleTicketError), results
    session = seed["factory"]()
    try:
        receipt = session.get(PurchaseReceipt, receipt_id)
        ticket = session.get(WeighbridgeTicket, delivery["ticket_id"])
        assert ticket.status == "voided"
        movements = (
            session.execute(
                select(StockMovement).where(StockMovement.source_document_id == receipt_id)
            )
            .scalars()
            .all()
        )
        if post_result[0] == "ok":
            assert receipt.status == "posted"
            assert len(movements) == 1
        else:
            assert receipt.status == "draft"
            assert receipt.lot_id is None
            assert movements == []
        inspection = session.get(QualityInspection, delivery["inspection_id"])
        assert inspection is not None
    finally:
        session.close()


# --- Posting racing quality reinspection/supersession ----------------------


def test_concurrent_post_vs_quality_reinspection(db_engine) -> None:
    seed = _seed(db_engine)
    contract_id, po_id, po_line_id = _contract_po(seed)
    parameter_id, spec_id = _quality_setup(seed, contract_id=contract_id, suffix="RACEQC")
    delivery = _finalized_inspection(
        seed,
        vehicle="RC-08",
        contract_id=contract_id,
        po_id=po_id,
        po_line_id=po_line_id,
        parameter_id=parameter_id,
        spec_id=spec_id,
    )
    receipt_id = _create_draft(seed, delivery["inspection_id"])

    def post():
        session = seed["factory"]()
        try:
            return receipts.handle_post_receipt(
                session,
                seed["context"],
                receipt_id=receipt_id,
                idempotency_key=f"post-{uuid7()}",
            ).id
        finally:
            session.close()

    def reinspect():
        session = seed["factory"]()
        try:
            return quality_inspections.handle_reinspect(
                session,
                seed["context"],
                inspection_id=delivery["inspection_id"],
                reason="Concurrent reinspection",
                idempotency_key=f"reinspect-{uuid7()}",
            ).id
        finally:
            session.close()

    results = _run_together([post, reinspect])
    post_result, reinspect_result = results
    assert reinspect_result[0] == "ok", results
    if post_result[0] == "error":
        assert isinstance(post_result[1], ReceiptQualityNotEligibleError), results
    session = seed["factory"]()
    try:
        receipt = session.get(PurchaseReceipt, receipt_id)
        movements = (
            session.execute(
                select(StockMovement).where(StockMovement.source_document_id == receipt_id)
            )
            .scalars()
            .all()
        )
        if post_result[0] == "ok":
            assert receipt.status == "posted"
            assert len(movements) == 1
        else:
            assert receipt.status == "draft"
            assert receipt.lot_id is None
            assert movements == []
        original = session.get(QualityInspection, delivery["inspection_id"])
        assert original.status == "superseded"
        decision = (
            session.execute(
                select(QualityDecision).where(
                    QualityDecision.inspection_id == delivery["inspection_id"]
                )
            )
            .scalars()
            .one()
        )
        assert decision.is_authoritative is False
        assert decision.superseded_at is not None
    finally:
        session.close()


# --- Posting racing commitment cancellation --------------------------------


def test_concurrent_post_vs_purchase_order_cancel(db_engine) -> None:
    seed = _seed(db_engine)
    contract_id, po_id, po_line_id = _contract_po(seed)
    parameter_id, spec_id = _quality_setup(seed, contract_id=contract_id, suffix="RACECANCEL")
    delivery = _finalized_inspection(
        seed,
        vehicle="RC-09",
        contract_id=contract_id,
        po_id=po_id,
        po_line_id=po_line_id,
        parameter_id=parameter_id,
        spec_id=spec_id,
    )
    receipt_id = _create_draft(seed, delivery["inspection_id"])

    def post():
        session = seed["factory"]()
        try:
            return receipts.handle_post_receipt(
                session,
                seed["context"],
                receipt_id=receipt_id,
                idempotency_key=f"post-{uuid7()}",
            ).id
        finally:
            session.close()

    def cancel_po():
        session = seed["factory"]()
        try:
            return purchase_orders.handle_cancel_purchase_order(
                session,
                seed["context"],
                po_id=po_id,
                reason="Concurrent cancellation",
            ).id
        finally:
            session.close()

    results = _run_together([post, cancel_po])
    post_result = results[0]
    successes = [r for r in results if r[0] == "ok"]
    errors = [r[1] for r in results if r[0] == "error"]
    assert len(successes) == 1, results
    if post_result[0] == "ok":
        assert len(errors) == 1 and isinstance(errors[0], PurchaseOrderInUseError), errors
    else:
        assert len(errors) == 1 and isinstance(errors[0], ReceiptCommitmentNotEligibleError), errors
    session = seed["factory"]()
    try:
        from pyrb.modules.procurement.infrastructure.models import PurchaseOrder

        receipt = session.get(PurchaseReceipt, receipt_id)
        po = session.get(PurchaseOrder, po_id)
        movements = (
            session.execute(
                select(StockMovement).where(StockMovement.source_document_id == receipt_id)
            )
            .scalars()
            .all()
        )
        if post_result[0] == "ok":
            assert receipt.status == "posted"
            assert po.status in ("approved", "issued")
            assert len(movements) == 1
        else:
            assert receipt.status == "draft"
            assert receipt.lot_id is None
            assert po.status == "cancelled"
            assert movements == []
    finally:
        session.close()


# --- Concurrent identical-key reversal --------------------------------------


def test_concurrent_reverse_same_idempotency_key_returns_same_receipt(db_engine) -> None:
    seed = _seed(db_engine)
    contract_id, po_id, po_line_id = _contract_po(seed)
    parameter_id, spec_id = _quality_setup(seed, contract_id=contract_id, suffix="RACEREVID")
    delivery = _finalized_inspection(
        seed,
        vehicle="RC-10",
        contract_id=contract_id,
        po_id=po_id,
        po_line_id=po_line_id,
        parameter_id=parameter_id,
        spec_id=spec_id,
    )
    receipt_id = _create_draft(seed, delivery["inspection_id"])
    session = seed["factory"]()
    try:
        receipts.handle_post_receipt(
            session,
            seed["context"],
            receipt_id=receipt_id,
            idempotency_key=f"post-{uuid7()}",
        )
    finally:
        session.close()
    key = f"reverse-same-{uuid7()}"

    def reverse():
        session = seed["factory"]()
        try:
            return receipts.handle_reverse_receipt(
                session,
                seed["context"],
                receipt_id=receipt_id,
                reason="Concurrent identical reversal",
                idempotency_key=key,
            ).id
        finally:
            session.close()

    results = _run_together([reverse, reverse])
    assert all(r[0] == "ok" for r in results), results
    assert {r[1] for r in results} == {receipt_id}
    session = seed["factory"]()
    try:
        receipt = session.get(PurchaseReceipt, receipt_id)
        assert receipt.status == "reversed"
        movements = (
            session.execute(
                select(StockMovement).where(StockMovement.source_document_id == receipt_id)
            )
            .scalars()
            .all()
        )
        assert len(movements) == 2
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
        assert len(reversal_txns) == 1
    finally:
        session.close()
