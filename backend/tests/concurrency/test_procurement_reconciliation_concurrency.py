"""P3.5 reconciliation/settlement concurrency proofs: real PostgreSQL.

Barrier-started races cover concurrent calculation/approval/settlement,
receipt reversal vs calculation, quality supersession vs calculation, contract
amendment vs calculation, concurrent discrepancy resolution, duplicate scope
settlement prevention, and duplicate idempotency requests.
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
from pyrb.modules.inventory.infrastructure.models import StockBalance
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
    reconciliations,
    stations,
    tickets,
)
from pyrb.modules.procurement.domain.errors import (
    DiscrepancyAlreadyResolvedError,
    DuplicateSettlementPreparationError,
    ReconciliationDuplicateError,
    ReconciliationNoPostedReceiptsError,
)
from pyrb.modules.procurement.infrastructure.models import Contract
from pyrb.modules.procurement.infrastructure.quality_models import (
    QualityDecision,
    QualityInspection,
)
from pyrb.modules.procurement.infrastructure.receipt_models import PurchaseReceipt
from pyrb.modules.procurement.infrastructure.reconciliation_models import (
    Reconciliation,
    ReconciliationCalculation,
    ReconciliationDiscrepancy,
    SettlementPreparation,
)
from pyrb.platform.audit.models import AuditEvent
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
            login_identity=f"p35race-{uuid7()}@example.com",
            password_hash="x",
            display_name="P35 Race",
            is_active=True,
        )
        session.add(actor)
        session.flush()
        org = Organization(id=uuid7(), code=_uniq("R35"), name="Recon Race Org", status="active")
        session.add(org)
        session.flush()
        branch = Branch(id=uuid7(), organization_id=org.id, code="B1", name="Main", status="active")
        supplier = Party(
            id=uuid7(),
            organization_id=org.id,
            party_type="organization",
            display_name="Recon Race Supplier",
            display_name_normalized="recon race supplier",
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


def _contract_po(seed, *, contracted="10000", price="100", create_po=True):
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
            contracted_quantity=contracted,
            unit_id=seed["kg_id"],
            price_basis_quantity="1",
            price_basis_unit_id=seed["kg_id"],
            unit_price=price,
        )
        contracts.handle_submit_contract(session, seed["context"], contract_id=contract.id)
        contracts.handle_approve_contract(session, seed["context"], contract_id=contract.id)
        if not create_po:
            return contract.id, contract_line.id, None, None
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
            ordered_quantity=contracted,
            unit_id=seed["kg_id"],
            price_basis_quantity="1",
            price_basis_unit_id=seed["kg_id"],
            unit_price=price,
        )
        purchase_orders.handle_submit_purchase_order(session, seed["context"], po_id=po.id)
        purchase_orders.handle_approve_purchase_order(session, seed["context"], po_id=po.id)
        purchase_orders.handle_issue_purchase_order(session, seed["context"], po_id=po.id)
        return contract.id, contract_line.id, po.id, po_line.id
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
    po_id: uuid.UUID | None,
    po_line_id: uuid.UUID | None,
    parameter_id: uuid.UUID,
    spec_id: uuid.UUID,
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
        for role, weight in (("loaded", "18000"), ("empty", "8000")):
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
            value="14",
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


def _posted_receipt(seed, inspection_id: uuid.UUID) -> uuid.UUID:
    session = seed["factory"]()
    try:
        receipt = receipts.handle_create_receipt(
            session,
            seed["context"],
            quality_inspection_id=inspection_id,
            warehouse_id=seed["warehouse_id"],
            location_id=seed["location_id"],
            idempotency_key=f"pr-{uuid7()}",
        )
        posted = receipts.handle_post_receipt(
            session,
            seed["context"],
            receipt_id=receipt.id,
            idempotency_key=f"post-{uuid7()}",
        )
        return posted.id
    finally:
        session.close()


def _setup_reconcile(
    seed,
    *,
    suffix: str,
    contracted: str = "10000",
    create_po: bool = True,
    vehicle_prefix: str = "RC",
):
    contract_id, contract_line_id, po_id, po_line_id = _contract_po(
        seed, contracted=contracted, create_po=create_po
    )
    parameter_id, spec_id = _quality_setup(seed, contract_id=contract_id, suffix=suffix)
    delivery = _finalized_inspection(
        seed,
        vehicle=f"{vehicle_prefix}-{suffix}",
        contract_id=contract_id,
        po_id=po_id,
        po_line_id=po_line_id,
        parameter_id=parameter_id,
        spec_id=spec_id,
    )
    receipt_id = _posted_receipt(seed, delivery["inspection_id"])
    session = seed["factory"]()
    try:
        if create_po:
            reconciliation = reconciliations.handle_create_reconciliation(
                session,
                seed["context"],
                scope_type="purchase_order",
                purchase_order_id=po_id,
                idempotency_key=f"rec-{uuid7()}",
            )
        else:
            reconciliation = reconciliations.handle_create_reconciliation(
                session,
                seed["context"],
                scope_type="contract",
                contract_id=contract_id,
                idempotency_key=f"rec-{uuid7()}",
            )
        return {
            "contract_id": contract_id,
            "contract_line_id": contract_line_id,
            "po_id": po_id,
            "po_line_id": po_line_id,
            "parameter_id": parameter_id,
            "spec_id": spec_id,
            "inspection_id": delivery["inspection_id"],
            "ticket_id": delivery["ticket_id"],
            "receipt_id": receipt_id,
            "reconciliation_id": reconciliation.id,
        }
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


def test_concurrent_calculation_same_reconciliation_one_snapshot(db_engine) -> None:
    seed = _seed(db_engine)
    ctx = _setup_reconcile(seed, suffix="CALC")
    rec_id = ctx["reconciliation_id"]

    def calculate():
        session = seed["factory"]()
        try:
            return reconciliations.handle_calculate_reconciliation(
                session, seed["context"], reconciliation_id=rec_id
            ).id
        finally:
            session.close()

    results = _run_together([calculate, calculate])
    assert all(item[0] == "ok" for item in results), results
    assert {item[1] for item in results} == {rec_id}
    session = seed["factory"]()
    try:
        row = session.get(Reconciliation, rec_id)
        assert row is not None
        assert row.status == "calculated"
        assert (
            session.execute(
                select(func.count())
                .select_from(ReconciliationCalculation)
                .where(ReconciliationCalculation.reconciliation_id == rec_id)
            ).scalar_one()
            == 1
        )
        assert (
            session.execute(
                select(func.count())
                .select_from(AuditEvent)
                .where(
                    AuditEvent.org_id == seed["org_id"],
                    AuditEvent.action == "procurement.reconciliation.calculated",
                )
            ).scalar_one()
            == 1
        )
    finally:
        session.close()


def test_concurrent_receipt_reversal_vs_calculation_is_consistent(db_engine) -> None:
    seed = _seed(db_engine)
    ctx = _setup_reconcile(seed, suffix="REV", contracted="20000")
    rec_id = ctx["reconciliation_id"]
    receipt_id = ctx["receipt_id"]

    def calculate():
        session = seed["factory"]()
        try:
            return reconciliations.handle_calculate_reconciliation(
                session, seed["context"], reconciliation_id=rec_id
            ).id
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

    results = _run_together([calculate, reverse])
    calc_result, reverse_result = results
    assert reverse_result[0] == "ok", results
    if calc_result[0] == "error":
        assert isinstance(calc_result[1], ReconciliationNoPostedReceiptsError), results
    session = seed["factory"]()
    try:
        receipt = session.get(PurchaseReceipt, receipt_id)
        assert receipt is not None
        assert receipt.status == "reversed"
        row = session.get(Reconciliation, rec_id)
        assert row is not None
        calculations = (
            session.execute(
                select(ReconciliationCalculation).where(
                    ReconciliationCalculation.reconciliation_id == rec_id
                )
            )
            .scalars()
            .all()
        )
        if calc_result[0] == "ok":
            assert row.status == "calculated"
            assert len(calculations) == 1
            assert row.approved_at is None
        else:
            assert row.status == "draft"
            assert calculations == []
        balance = session.execute(
            select(StockBalance).where(StockBalance.lot_id == receipt.lot_id)
        ).scalar_one()
        assert Decimal(balance.on_hand_qty) == Decimal("0.000000000000")
    finally:
        session.close()


def test_concurrent_quality_supersession_vs_calculation(db_engine) -> None:
    seed = _seed(db_engine)
    ctx = _setup_reconcile(seed, suffix="QC")
    rec_id = ctx["reconciliation_id"]
    inspection_id = ctx["inspection_id"]

    def calculate():
        session = seed["factory"]()
        try:
            return reconciliations.handle_calculate_reconciliation(
                session, seed["context"], reconciliation_id=rec_id
            ).id
        finally:
            session.close()

    def reinspect():
        session = seed["factory"]()
        try:
            return quality_inspections.handle_reinspect(
                session,
                seed["context"],
                inspection_id=inspection_id,
                reason="Concurrent reinspection",
                idempotency_key=f"re-{uuid7()}",
            ).id
        finally:
            session.close()

    results = _run_together([calculate, reinspect])
    assert all(item[0] == "ok" for item in results), results
    session = seed["factory"]()
    try:
        original = session.get(QualityInspection, inspection_id)
        assert original is not None
        assert original.status == "superseded"
        decision = (
            session.execute(
                select(QualityDecision).where(QualityDecision.inspection_id == inspection_id)
            )
            .scalars()
            .one()
        )
        assert decision.is_authoritative is False
        assert decision.superseded_at is not None
        row = session.get(Reconciliation, rec_id)
        assert row is not None
        assert row.status == "calculated"
        calc = (
            session.execute(
                select(ReconciliationCalculation).where(
                    ReconciliationCalculation.reconciliation_id == rec_id
                )
            )
            .scalars()
            .one()
        )
        source_snapshot = calc.source_snapshot
        receipt_snapshot = source_snapshot["receipts"][0]
        # Whichever transaction won, the snapshot is internally consistent.
        assert receipt_snapshot["receipt_id"] == str(ctx["receipt_id"])
        valid = receipt_snapshot["source_snapshot"]["source_evidence_valid"]
        if valid:
            # Calculation captured evidence before supersession; approval must
            # detect the stale source rather than silently approving.
            try:
                reconciliations.handle_approve_reconciliation(
                    session, seed["context"], reconciliation_id=rec_id
                )
            except Exception as exc:
                assert "stale" in getattr(exc, "code", "")
            else:
                raise AssertionError("stale calculation was approved")
            session.rollback()
        else:
            disc = (
                session.execute(
                    select(ReconciliationDiscrepancy).where(
                        ReconciliationDiscrepancy.calculation_id == calc.id,
                        ReconciliationDiscrepancy.discrepancy_type == "source_evidence_invalid",
                    )
                )
                .scalars()
                .one()
            )
            assert disc.severity == "blocking"
    finally:
        session.close()


def test_concurrent_contract_amendment_vs_calculation(db_engine) -> None:
    seed = _seed(db_engine)
    ctx = _setup_reconcile(seed, suffix="AMEND", create_po=False)
    rec_id = ctx["reconciliation_id"]

    def calculate():
        session = seed["factory"]()
        try:
            return reconciliations.handle_calculate_reconciliation(
                session, seed["context"], reconciliation_id=rec_id
            ).id
        finally:
            session.close()

    def amend():
        session = seed["factory"]()
        try:
            return contracts.handle_amend_contract(
                session,
                seed["context"],
                contract_id=ctx["contract_id"],
                reason="Concurrent price amendment",
                changes={},
                line_changes=[{"line_id": ctx["contract_line_id"], "unit_price": "110"}],
            ).id
        finally:
            session.close()

    results = _run_together([calculate, amend])
    assert all(item[0] == "ok" for item in results), results
    session = seed["factory"]()
    try:
        calc = (
            session.execute(
                select(ReconciliationCalculation).where(
                    ReconciliationCalculation.reconciliation_id == rec_id
                )
            )
            .scalars()
            .one()
        )
        amount = Decimal(calc.proposed_payable_amount)
        assert amount in {Decimal("1000000.00"), Decimal("1100000.00")}
        contract = session.get(Contract, ctx["contract_id"])
        assert contract is not None
        assert contract.revision == 2
        row = session.get(Reconciliation, rec_id)
        assert row is not None
        if amount == Decimal("1000000.00"):
            # Snapshot used pre-amendment price; approval must be stale.
            try:
                reconciliations.handle_approve_reconciliation(
                    session, seed["context"], reconciliation_id=rec_id
                )
            except Exception as exc:
                assert "stale" in getattr(exc, "code", "")
            else:
                raise AssertionError("pre-amendment snapshot was approved")
            session.rollback()
    finally:
        session.close()


def test_concurrent_discrepancy_resolution_only_one_wins(db_engine) -> None:
    seed = _seed(db_engine)
    ctx = _setup_reconcile(seed, suffix="DISC", contracted="15000")
    rec_id = ctx["reconciliation_id"]
    session = seed["factory"]()
    try:
        reconciliations.handle_calculate_reconciliation(
            session, seed["context"], reconciliation_id=rec_id
        )
        discrepancy = (
            session.execute(
                select(ReconciliationDiscrepancy).where(
                    ReconciliationDiscrepancy.reconciliation_id == rec_id,
                    ReconciliationDiscrepancy.status == "open",
                )
            )
            .scalars()
            .one()
        )
        discrepancy_id = discrepancy.id
    finally:
        session.close()

    def resolve(reason: str):
        session = seed["factory"]()
        try:
            return reconciliations.handle_resolve_discrepancy(
                session,
                seed["context"],
                reconciliation_id=rec_id,
                discrepancy_id=discrepancy_id,
                reason=reason,
            ).id
        finally:
            session.close()

    results = _run_together(
        [lambda: resolve("First resolution"), lambda: resolve("Second resolution")]
    )
    successes = [item for item in results if item[0] == "ok"]
    errors = [item[1] for item in results if item[0] == "error"]
    assert len(successes) == 1, results
    assert len(errors) == 1 and isinstance(errors[0], DiscrepancyAlreadyResolvedError)
    session = seed["factory"]()
    try:
        disc = session.get(ReconciliationDiscrepancy, discrepancy_id)
        assert disc is not None
        assert disc.status == "resolved"
        assert disc.version == 1
        assert disc.resolution_reason in {"First resolution", "Second resolution"}
        assert (
            session.execute(
                select(func.count())
                .select_from(AuditEvent)
                .where(
                    AuditEvent.org_id == seed["org_id"],
                    AuditEvent.action == "procurement.reconciliation_discrepancy.resolved",
                )
            ).scalar_one()
            == 1
        )
    finally:
        session.close()


def test_concurrent_approval_single_audit_and_state(db_engine) -> None:
    seed = _seed(db_engine)
    ctx = _setup_reconcile(seed, suffix="APPR")
    rec_id = ctx["reconciliation_id"]
    session = seed["factory"]()
    try:
        reconciliations.handle_calculate_reconciliation(
            session, seed["context"], reconciliation_id=rec_id
        )
    finally:
        session.close()

    def approve():
        session = seed["factory"]()
        try:
            return reconciliations.handle_approve_reconciliation(
                session, seed["context"], reconciliation_id=rec_id
            ).id
        finally:
            session.close()

    results = _run_together([approve, approve])
    assert all(item[0] == "ok" for item in results), results
    assert {item[1] for item in results} == {rec_id}
    session = seed["factory"]()
    try:
        row = session.get(Reconciliation, rec_id)
        assert row is not None
        assert row.status == "approved"
        assert row.approved_calculation_id is not None
        assert (
            session.execute(
                select(func.count())
                .select_from(AuditEvent)
                .where(
                    AuditEvent.org_id == seed["org_id"],
                    AuditEvent.action == "procurement.reconciliation.approved",
                )
            ).scalar_one()
            == 1
        )
    finally:
        session.close()


def _approved_reconciliation(seed, suffix: str) -> uuid.UUID:
    ctx = _setup_reconcile(seed, suffix=suffix)
    session = seed["factory"]()
    try:
        reconciliations.handle_calculate_reconciliation(
            session, seed["context"], reconciliation_id=ctx["reconciliation_id"]
        )
        reconciliations.handle_approve_reconciliation(
            session, seed["context"], reconciliation_id=ctx["reconciliation_id"]
        )
        return ctx["reconciliation_id"]
    finally:
        session.close()


def test_concurrent_prepare_settlement_same_key_returns_same_record(db_engine) -> None:
    seed = _seed(db_engine)
    rec_id = _approved_reconciliation(seed, "PREPKEY")
    key = f"prep-same-{uuid7()}"

    def prepare():
        session = seed["factory"]()
        try:
            return reconciliations.handle_prepare_settlement(
                session,
                seed["context"],
                reconciliation_id=rec_id,
                idempotency_key=key,
            ).id
        finally:
            session.close()

    results = _run_together([prepare, prepare])
    assert all(item[0] == "ok" for item in results), results
    assert len({item[1] for item in results}) == 1
    session = seed["factory"]()
    try:
        rows = (
            session.execute(
                select(SettlementPreparation).where(
                    SettlementPreparation.reconciliation_id == rec_id
                )
            )
            .scalars()
            .all()
        )
        assert len(rows) == 1
        assert (
            session.execute(
                select(func.count())
                .select_from(AuditEvent)
                .where(
                    AuditEvent.org_id == seed["org_id"],
                    AuditEvent.action == "procurement.settlement_preparation.prepared",
                )
            ).scalar_one()
            == 1
        )
    finally:
        session.close()


def test_concurrent_prepare_settlement_different_keys_one_obligation(db_engine) -> None:
    seed = _seed(db_engine)
    rec_id = _approved_reconciliation(seed, "PREPDUP")

    def prepare():
        session = seed["factory"]()
        try:
            return reconciliations.handle_prepare_settlement(
                session,
                seed["context"],
                reconciliation_id=rec_id,
                idempotency_key=f"prep-{uuid7()}",
            ).id
        finally:
            session.close()

    results = _run_together([prepare, prepare])
    successes = [item for item in results if item[0] == "ok"]
    errors = [item[1] for item in results if item[0] == "error"]
    assert len(successes) == 1, results
    assert len(errors) == 1 and isinstance(errors[0], DuplicateSettlementPreparationError)
    session = seed["factory"]()
    try:
        assert (
            session.execute(
                select(func.count())
                .select_from(SettlementPreparation)
                .where(SettlementPreparation.reconciliation_id == rec_id)
            ).scalar_one()
            == 1
        )
    finally:
        session.close()


def test_concurrent_create_reconciliation_same_idempotency_key(db_engine) -> None:
    seed = _seed(db_engine)
    _, _line, po_id, _po_line = _contract_po(seed)
    key = f"rec-same-{uuid7()}"

    def create():
        session = seed["factory"]()
        try:
            return reconciliations.handle_create_reconciliation(
                session,
                seed["context"],
                scope_type="purchase_order",
                purchase_order_id=po_id,
                idempotency_key=key,
            ).id
        finally:
            session.close()

    results = _run_together([create, create])
    assert all(item[0] == "ok" for item in results), results
    assert len({item[1] for item in results}) == 1
    session = seed["factory"]()
    try:
        assert (
            session.execute(
                select(func.count())
                .select_from(Reconciliation)
                .where(Reconciliation.purchase_order_id == po_id)
            ).scalar_one()
            == 1
        )
    finally:
        session.close()


def test_concurrent_create_reconciliation_different_keys_duplicate_scope(db_engine) -> None:
    seed = _seed(db_engine)
    _, _line, po_id, _po_line = _contract_po(seed)

    def create():
        session = seed["factory"]()
        try:
            return reconciliations.handle_create_reconciliation(
                session,
                seed["context"],
                scope_type="purchase_order",
                purchase_order_id=po_id,
                idempotency_key=f"rec-{uuid7()}",
            ).id
        finally:
            session.close()

    results = _run_together([create, create])
    successes = [item for item in results if item[0] == "ok"]
    errors = [item[1] for item in results if item[0] == "error"]
    assert len(successes) == 1, results
    assert len(errors) == 1 and isinstance(errors[0], ReconciliationDuplicateError), results
    session = seed["factory"]()
    try:
        assert (
            session.execute(
                select(func.count())
                .select_from(Reconciliation)
                .where(Reconciliation.purchase_order_id == po_id)
            ).scalar_one()
            == 1
        )
    finally:
        session.close()
