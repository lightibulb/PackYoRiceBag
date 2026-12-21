"""P3.1 procurement concurrency proof: contract allocation, numbering, cancel/approve.

Real PostgreSQL, independent sessions, Barrier-started races. All assertions are
interleaving-independent invariants.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from threading import Barrier, Thread

import pytest

from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.domain.authorization import AuthorizationContext
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.mdm.infrastructure.models import Party, PartyRole
from pyrb.modules.mdm.infrastructure.product_models import Product
from pyrb.modules.mdm.infrastructure.uom_models import UnitOfMeasure
from pyrb.modules.org.infrastructure.models import Branch, Organization
from pyrb.modules.procurement.application import permissions as pperms
from pyrb.modules.procurement.application.commands import contracts, purchase_orders
from pyrb.modules.procurement.domain.errors import (
    InsufficientAllocationError,
    InvalidTransitionError,
)
from pyrb.modules.procurement.infrastructure.models import Contract, PurchaseOrder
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
            login_identity=f"p31race-{uuid7()}@example.com",
            password_hash=hash_password("p31race-password"),
            display_name="P31 Race",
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
        session.add_all([product, kg])
        session.commit()
        context = AuthorizationContext(user_id=actor.id, org_id=org.id, permissions=ALL)
        return {
            "factory": factory,
            "org_id": org.id,
            "branch_id": branch.id,
            "supplier_id": supplier.id,
            "product_id": product.id,
            "kg_id": kg.id,
            "context": context,
        }
    finally:
        session.close()


def _approved_contract(seed, *, quantity="10000"):
    session = seed["factory"]()
    try:
        ctx = seed["context"]
        contract = contracts.handle_create_contract(
            session,
            ctx,
            branch_id=seed["branch_id"],
            supplier_party_id=seed["supplier_id"],
            contract_date=date(2026, 6, 1),
            effective_date=date(2026, 6, 1),
            expiry_date=date(2026, 12, 31),
            currency="PKR",
        )
        line = contracts.handle_add_contract_line(
            session,
            ctx,
            contract_id=contract.id,
            product_id=seed["product_id"],
            contracted_quantity=quantity,
            unit_id=seed["kg_id"],
            price_basis_quantity="1",
            price_basis_unit_id=seed["kg_id"],
            unit_price="100",
        )
        contracts.handle_submit_contract(session, ctx, contract_id=contract.id)
        contracts.handle_approve_contract(session, ctx, contract_id=contract.id)
        return contract.id, line.id
    finally:
        session.close()


def _pending_po(seed, contract_id, line_id, *, quantity="8000"):
    session = seed["factory"]()
    try:
        ctx = seed["context"]
        po = purchase_orders.handle_create_purchase_order(
            session,
            ctx,
            branch_id=seed["branch_id"],
            supplier_party_id=seed["supplier_id"],
            contract_id=contract_id,
            order_date=date(2026, 7, 1),
            currency="PKR",
        )
        purchase_orders.handle_add_purchase_order_line(
            session,
            ctx,
            po_id=po.id,
            product_id=seed["product_id"],
            contract_line_id=line_id,
            ordered_quantity=quantity,
            unit_id=seed["kg_id"],
            price_basis_quantity="1",
            price_basis_unit_id=seed["kg_id"],
            unit_price="100",
        )
        purchase_orders.handle_submit_purchase_order(session, ctx, po_id=po.id)
        return po.id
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


def test_concurrent_po_approval_never_over_allocates(db_engine) -> None:
    seed = _seed(db_engine)
    contract_id, line_id = _approved_contract(seed)
    po1 = _pending_po(seed, contract_id, line_id)
    po2 = _pending_po(seed, contract_id, line_id)

    def approve(po_id):
        session = seed["factory"]()
        try:
            purchase_orders.handle_approve_purchase_order(session, seed["context"], po_id=po_id)
            return "approved"
        except InsufficientAllocationError:
            session.rollback()
            return "insufficient"
        finally:
            session.close()

    results = _run_together([lambda: approve(po1), lambda: approve(po2)])
    outcomes = sorted(outcome for _kind, outcome in results)
    assert outcomes == ["approved", "insufficient"], results

    session = seed["factory"]()
    try:
        statuses = sorted(
            session.query(PurchaseOrder.status).filter(PurchaseOrder.id.in_([po1, po2])).all()
        )
        assert statuses == [("approved",), ("pending_approval",)]
        contract = session.get(Contract, contract_id)
        assert contract is not None
    finally:
        session.close()
    from pyrb.modules.procurement.application.allocation import (
        allocated_by_contract_line,
    )
    from pyrb.modules.procurement.infrastructure.models import ContractLine

    session = seed["factory"]()
    try:
        line = session.get(ContractLine, line_id)
        assert line is not None
        allocated = allocated_by_contract_line(session, seed["org_id"], contract_id, [line])
        assert allocated[line_id] == Decimal("8000.000000000000")
    finally:
        session.close()


def test_concurrent_contract_creation_allocates_unique_numbers(db_engine) -> None:
    seed = _seed(db_engine)

    def create(index):
        session = seed["factory"]()
        try:
            contract = contracts.handle_create_contract(
                session,
                seed["context"],
                branch_id=seed["branch_id"],
                supplier_party_id=seed["supplier_id"],
                contract_date=date(2026, 6, 1),
                effective_date=date(2026, 6, 1),
                expiry_date=date(2026, 12, 31),
                currency="PKR",
                external_ref=f"RACE-{index}",
            )
            return contract.contract_number
        finally:
            session.close()

    results = _run_together([lambda: create(0), lambda: create(1)])
    assert all(kind == "ok" for kind, _value in results), results
    numbers = [value for _kind, value in results]
    assert len(set(numbers)) == 2
    assert sorted(numbers) == ["PC-2026-000001", "PC-2026-000002"]


def test_concurrent_approve_and_cancel_leave_consistent_state(db_engine) -> None:
    seed = _seed(db_engine)
    contract_id, line_id = _approved_contract(seed)
    po_id = _pending_po(seed, contract_id, line_id, quantity="3000")

    def approve():
        session = seed["factory"]()
        try:
            purchase_orders.handle_approve_purchase_order(session, seed["context"], po_id=po_id)
            return "approved"
        except InvalidTransitionError:
            session.rollback()
            return "invalid_transition"
        finally:
            session.close()

    def cancel():
        session = seed["factory"]()
        try:
            purchase_orders.handle_cancel_purchase_order(
                session, seed["context"], po_id=po_id, reason="Race cancel"
            )
            return "cancelled"
        except InvalidTransitionError:
            session.rollback()
            return "invalid_transition"
        finally:
            session.close()

    results = _run_together([approve, cancel])
    outcomes = sorted(outcome for _kind, outcome in results)
    assert outcomes in (
        ["approved", "cancelled"],
        ["cancelled", "invalid_transition"],
    ), results
    session = seed["factory"]()
    try:
        po = session.get(PurchaseOrder, po_id)
        assert po is not None
        assert po.status == "cancelled"
    finally:
        session.close()
    from pyrb.modules.procurement.application.allocation import (
        allocated_by_contract_line,
    )
    from pyrb.modules.procurement.infrastructure.models import ContractLine

    session = seed["factory"]()
    try:
        line = session.get(ContractLine, line_id)
        assert line is not None
        allocated = allocated_by_contract_line(session, seed["org_id"], contract_id, [line])
        assert allocated[line_id] == Decimal("0")
    finally:
        session.close()
