"""P3.3 procurement quality concurrency proof: real PostgreSQL, independent sessions.

Barrier-started races cover concurrent inspection creation, observation
correction, evaluation, finalization, voiding, reinspection, ticket invalidation,
idempotency, rollback, uniqueness, referential integrity, and decimal persistence.
"""

from __future__ import annotations

import time
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from threading import Barrier, Thread

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.domain.errors import AuthorizationDeniedError
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.mdm.infrastructure.models import Party, PartyRole
from pyrb.modules.mdm.infrastructure.product_models import Product
from pyrb.modules.mdm.infrastructure.uom_models import UnitOfMeasure
from pyrb.modules.org.infrastructure.models import Branch, Organization
from pyrb.modules.procurement.application import permissions as pperms
from pyrb.modules.procurement.application.commands import (
    gate_entries,
    quality_inspections,
    quality_specifications,
    stations,
    tickets,
)
from pyrb.modules.procurement.domain.errors import (
    ActiveInspectionConflictError,
    ConflictingQualityDecisionError,
    DeductionPolicyInUseError,
    IdempotencyConflictError,
    IneligibleTicketError,
    InvalidTransitionError,
    QualityInspectionFinalizedError,
    QualityInspectionSupersededError,
    QualityInspectionVoidedError,
    QualityObservationNotFoundError,
)
from pyrb.modules.procurement.infrastructure.quality_models import (
    QualityDecision,
    QualityEvaluation,
    QualityInspection,
    QualityObservation,
)
from pyrb.modules.procurement.infrastructure.weighbridge_models import WeighbridgeTicket
from pyrb.platform.db import create_session_factory
from pyrb.platform.errors import integrity_constraint_name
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
            login_identity=f"p33race-{uuid7()}@example.com",
            password_hash="x",
            display_name="P33 Race",
            is_active=True,
        )
        session.add(actor)
        session.flush()
        org = Organization(id=uuid7(), code=_uniq("Q33"), name="Quality Race Org", status="active")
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
            display_name="Quality Race Supplier",
            display_name_normalized="quality race supplier",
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
        seed = {
            "factory": factory,
            "org_id": org.id,
            "branch_id": branch.id,
            "supplier_id": supplier.id,
            "product_id": product.id,
            "kg_id": kg.id,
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


def _finalized_ticket(seed, *, vehicle: str) -> uuid.UUID:
    session = seed["factory"]()
    try:
        gate = gate_entries.handle_register_gate_entry(
            session,
            seed["context"],
            branch_id=seed["branch_id"],
            vehicle_registration=vehicle,
            supplier_party_id=seed["supplier_id"],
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
        return ticket.id
    finally:
        session.close()


def _quality_setup(
    seed,
    *,
    suffix: str,
    policy_type: str = "moisture_direct_percentage_point",
    reference: str = "14",
    rejection: str | None = None,
):
    session = seed["factory"]()
    try:
        parameter = quality_specifications.handle_create_parameter(
            session,
            seed["context"],
            code=f"MOISTURE-{suffix}",
            name=f"Moisture {suffix}",
        )
        policy = quality_specifications.handle_create_policy(
            session,
            seed["context"],
            code=f"M-POL-{suffix}",
            policy_type=policy_type,
            calculation_basis="original_net_load",
            effective_from=TODAY - timedelta(days=1),
            effective_to=TODAY + timedelta(days=365),
            parameter_id=parameter.id,
            reference_value=reference,
        )
        quality_specifications.handle_transition_policy(
            session, seed["context"], policy_id=policy.id, target="approved"
        )
        quality_specifications.handle_transition_policy(
            session, seed["context"], policy_id=policy.id, target="active"
        )
        requirement = {
            "parameter_id": parameter.id,
            "deduction_policy_id": policy.id,
            "required": True,
        }
        if rejection is not None:
            requirement["rejection_threshold"] = rejection
        specification = quality_specifications.handle_create_specification(
            session,
            seed["context"],
            code=f"PADDY-{suffix}",
            effective_from=TODAY - timedelta(days=1),
            effective_to=TODAY + timedelta(days=365),
            product_id=seed["product_id"],
            requirements=[requirement],
        )
        quality_specifications.handle_transition_specification(
            session, seed["context"], specification_id=specification.id, target="approved"
        )
        quality_specifications.handle_transition_specification(
            session, seed["context"], specification_id=specification.id, target="active"
        )
        return {
            "parameter_id": parameter.id,
            "policy_id": policy.id,
            "specification_id": specification.id,
        }
    finally:
        session.close()


def _inspection(
    seed,
    ticket_id: uuid.UUID,
    spec_id: uuid.UUID,
    parameter_id: uuid.UUID,
    *,
    value: str = "18",
    evaluate: bool = True,
    finalize_outcome: str | None = None,
):
    session = seed["factory"]()
    try:
        inspection = quality_inspections.handle_create_inspection(
            session,
            seed["context"],
            weighbridge_ticket_id=ticket_id,
            specification_id=spec_id,
        )
        sample = quality_inspections.handle_record_sample(
            session, seed["context"], inspection_id=inspection.id
        )
        observation = quality_inspections.handle_record_observation(
            session,
            seed["context"],
            inspection_id=inspection.id,
            sample_id=sample.id,
            parameter_id=parameter_id,
            value=value,
        )
        evaluation = None
        if evaluate:
            evaluation = quality_inspections.handle_evaluate(
                session, seed["context"], inspection_id=inspection.id
            )
        if finalize_outcome is not None:
            quality_inspections.handle_finalize_decision(
                session,
                seed["context"],
                inspection_id=inspection.id,
                outcome=finalize_outcome,
                reason="Concurrency fixture",
            )
        return {
            "inspection_id": inspection.id,
            "sample_id": sample.id,
            "observation_id": observation.id,
            "evaluation_id": None if evaluation is None else evaluation.id,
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


# --- Concurrent inspection creation -----------------------------------------


def test_concurrent_inspection_creation_only_one_active(db_engine) -> None:
    seed = _seed(db_engine)
    setup = _quality_setup(seed, suffix="CREATE")
    ticket_id = _finalized_ticket(seed, vehicle="ER-1")

    def create():
        session = seed["factory"]()
        try:
            return quality_inspections.handle_create_inspection(
                session,
                seed["context"],
                weighbridge_ticket_id=ticket_id,
                specification_id=setup["specification_id"],
                idempotency_key=f"qi-{uuid7()}",
            ).id
        finally:
            session.close()

    results = _run_together([create, create])
    ids = [r[1] for r in results if r[0] == "ok"]
    errors = [r[1] for r in results if r[0] == "error"]
    assert len(ids) == 1, results
    assert all(isinstance(exc, ActiveInspectionConflictError) for exc in errors), errors
    session = seed["factory"]()
    try:
        rows = (
            session.execute(
                select(QualityInspection).where(
                    QualityInspection.weighbridge_ticket_id == ticket_id
                )
            )
            .scalars()
            .all()
        )
        assert len(rows) == 1
    finally:
        session.close()


# --- Concurrent observation correction --------------------------------------


def test_concurrent_observation_correction_only_one_new_active(db_engine) -> None:
    seed = _seed(db_engine)
    setup = _quality_setup(seed, suffix="CORR")
    ticket_id = _finalized_ticket(seed, vehicle="ER-2")
    fixture = _inspection(
        seed, ticket_id, setup["specification_id"], setup["parameter_id"], evaluate=False
    )

    def correct(value: str):
        session = seed["factory"]()
        try:
            return quality_inspections.handle_correct_observation(
                session,
                seed["context"],
                inspection_id=fixture["inspection_id"],
                observation_id=fixture["observation_id"],
                value=value,
                reason=f"Correction to {value}",
            ).id
        finally:
            session.close()

    results = _run_together([lambda: correct("16"), lambda: correct("15")])
    successes = [r for r in results if r[0] == "ok"]
    errors = [r[1] for r in results if r[0] == "error"]
    assert len(successes) == 1, results
    assert all(isinstance(exc, QualityObservationNotFoundError) for exc in errors), errors
    session = seed["factory"]()
    try:
        rows = (
            session.execute(
                select(QualityObservation).where(
                    QualityObservation.inspection_id == fixture["inspection_id"]
                )
            )
            .scalars()
            .all()
        )
        assert len(rows) == 2
        assert sum(1 for row in rows if row.is_active) == 1
    finally:
        session.close()


# --- Evaluation and correction consistency ----------------------------------


def test_concurrent_evaluation_and_observation_correction(db_engine) -> None:
    seed = _seed(db_engine)
    setup = _quality_setup(seed, suffix="EVALCORR")
    ticket_id = _finalized_ticket(seed, vehicle="ER-3")
    fixture = _inspection(
        seed, ticket_id, setup["specification_id"], setup["parameter_id"], evaluate=False
    )

    def evaluate():
        session = seed["factory"]()
        try:
            return quality_inspections.handle_evaluate(
                session,
                seed["context"],
                inspection_id=fixture["inspection_id"],
            ).id
        finally:
            session.close()

    def correct():
        session = seed["factory"]()
        try:
            return quality_inspections.handle_correct_observation(
                session,
                seed["context"],
                inspection_id=fixture["inspection_id"],
                observation_id=fixture["observation_id"],
                value="16",
                reason="Concurrent correction",
            ).id
        finally:
            session.close()

    results = _run_together([evaluate, correct])
    errors = [r[1] for r in results if r[0] == "error"]
    assert not errors, errors
    session = seed["factory"]()
    try:
        inspection = session.get(QualityInspection, fixture["inspection_id"])
        active = (
            session.execute(
                select(QualityObservation).where(
                    QualityObservation.inspection_id == fixture["inspection_id"],
                    QualityObservation.is_active.is_(True),
                )
            )
            .scalars()
            .all()
        )
        assert len(active) == 1
        assert Decimal(active[0].observed_value) == Decimal("16")
        evaluations = (
            session.execute(
                select(QualityEvaluation).where(
                    QualityEvaluation.inspection_id == fixture["inspection_id"]
                )
            )
            .scalars()
            .all()
        )
        # Interleaving-independent consistency: either the correction ran after
        # evaluation (evaluation invalidated; current pointer cleared) or the
        # correction ran first (the current evaluation is based on value 16).
        if inspection.current_evaluation_id is None:
            assert inspection.status == "ready_for_evaluation"
        else:
            current = session.get(QualityEvaluation, inspection.current_evaluation_id)
            assert current is not None
            assert inspection.status == "evaluated"
            assert current.total_deduction == Decimal("200.000000000000")
        for evaluation in evaluations:
            assert evaluation.physical_net_load == Decimal("10000.000000000000")
            assert Decimal(evaluation.total_deduction) <= Decimal(evaluation.physical_net_load)
    finally:
        session.close()


def _evaluation_lock_wait_test(seed, setup, lock_table: str, lock_id: uuid.UUID) -> None:
    ticket_id = _finalized_ticket(seed, vehicle=f"ER-LOCK-{lock_table[-4:].upper()}")
    fixture = _inspection(
        seed, ticket_id, setup["specification_id"], setup["parameter_id"], evaluate=False
    )
    holder = seed["factory"]()
    probe = seed["factory"]()
    finished = []
    errors: list[BaseException] = []
    try:
        lock_sql = {
            "quality_specification": text(
                "SELECT id FROM procurement.quality_specification WHERE id = :id FOR UPDATE"
            ),
            "deduction_policy": text(
                "SELECT id FROM procurement.deduction_policy WHERE id = :id FOR UPDATE"
            ),
        }[lock_table]
        holder.execute(lock_sql, {"id": lock_id})

        def evaluate() -> None:
            session = seed["factory"]()
            try:
                finished.append(
                    quality_inspections.handle_evaluate(
                        session,
                        seed["context"],
                        inspection_id=fixture["inspection_id"],
                    ).id
                )
            except BaseException as exc:
                errors.append(exc)
            finally:
                session.close()

        thread = Thread(target=evaluate, daemon=True)
        thread.start()
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            waiting = probe.execute(
                text(
                    "SELECT count(*) FROM pg_stat_activity "
                    "WHERE usename = current_user AND pid <> pg_backend_pid() "
                    "AND wait_event_type = 'Lock' AND state = 'active'"
                )
            ).scalar_one()
            probe.rollback()
            if waiting:
                break
            time.sleep(0.05)
        else:
            raise AssertionError(f"evaluation did not wait for {lock_table} lock")
        assert thread.is_alive()
        holder.rollback()
        thread.join(timeout=30)
        assert not thread.is_alive(), "evaluation worker hung after lock release"
        assert not errors, errors
        assert finished
    finally:
        if holder.in_transaction():
            holder.rollback()
        holder.close()
        probe.close()


@pytest.mark.parametrize("lock_target", ["specification", "policy"])
def test_evaluation_takes_shared_locks_on_active_spec_and_policy(
    db_engine, lock_target: str
) -> None:
    seed = _seed(db_engine)
    setup = _quality_setup(seed, suffix="EVAL-LOCK")
    if lock_target == "specification":
        _evaluation_lock_wait_test(seed, setup, "quality_specification", setup["specification_id"])
    else:
        _evaluation_lock_wait_test(seed, setup, "deduction_policy", setup["policy_id"])


# --- Concurrent finalization ------------------------------------------------


def test_concurrent_finalization_only_one_authoritative_decision(db_engine) -> None:
    seed = _seed(db_engine)
    setup = _quality_setup(seed, suffix="FINAL")
    ticket_id = _finalized_ticket(seed, vehicle="ER-4")
    fixture = _inspection(seed, ticket_id, setup["specification_id"], setup["parameter_id"])

    def finalize():
        session = seed["factory"]()
        try:
            return quality_inspections.handle_finalize_decision(
                session,
                seed["context"],
                inspection_id=fixture["inspection_id"],
                outcome="accepted",
                idempotency_key=f"qd-{uuid7()}",
            ).id
        finally:
            session.close()

    results = _run_together([finalize, finalize])
    successes = [r for r in results if r[0] == "ok"]
    errors = [r[1] for r in results if r[0] == "error"]
    assert len(successes) == 1, results
    assert all(isinstance(exc, QualityInspectionFinalizedError) for exc in errors), errors
    session = seed["factory"]()
    try:
        decisions = (
            session.execute(
                select(QualityDecision).where(
                    QualityDecision.inspection_id == fixture["inspection_id"]
                )
            )
            .scalars()
            .all()
        )
        assert len(decisions) == 1
        assert decisions[0].is_authoritative is True
    finally:
        session.close()


# --- Finalization vs inspection voiding -------------------------------------


def test_concurrent_finalization_vs_inspection_voiding(db_engine) -> None:
    seed = _seed(db_engine)
    setup = _quality_setup(seed, suffix="VOID")
    ticket_id = _finalized_ticket(seed, vehicle="ER-5")
    fixture = _inspection(seed, ticket_id, setup["specification_id"], setup["parameter_id"])

    def finalize():
        session = seed["factory"]()
        try:
            return quality_inspections.handle_finalize_decision(
                session,
                seed["context"],
                inspection_id=fixture["inspection_id"],
                outcome="accepted",
            ).id
        finally:
            session.close()

    def void():
        session = seed["factory"]()
        try:
            return quality_inspections.handle_void_inspection(
                session,
                seed["context"],
                inspection_id=fixture["inspection_id"],
                reason="Concurrent void",
            ).id
        finally:
            session.close()

    results = _run_together([finalize, void])
    errors = [r[1] for r in results if r[0] == "error"]
    assert all(isinstance(exc, QualityInspectionVoidedError) for exc in errors), errors
    session = seed["factory"]()
    try:
        inspection = session.get(QualityInspection, fixture["inspection_id"])
        assert inspection.status == "voided"
        decision = session.execute(
            select(QualityDecision).where(QualityDecision.inspection_id == fixture["inspection_id"])
        ).scalar_one_or_none()
        if decision is not None:
            assert decision.is_authoritative is False
            assert decision.superseded_at is not None
    finally:
        session.close()


# --- Finalization vs ticket voiding -----------------------------------------


def test_concurrent_finalization_vs_ticket_voiding(db_engine) -> None:
    seed = _seed(db_engine)
    setup = _quality_setup(seed, suffix="TVOID")
    ticket_id = _finalized_ticket(seed, vehicle="ER-6")
    fixture = _inspection(seed, ticket_id, setup["specification_id"], setup["parameter_id"])

    def finalize():
        session = seed["factory"]()
        try:
            return quality_inspections.handle_finalize_decision(
                session,
                seed["context"],
                inspection_id=fixture["inspection_id"],
                outcome="accepted",
            ).id
        finally:
            session.close()

    def void_ticket():
        session = seed["factory"]()
        try:
            return tickets.handle_void_ticket(
                session,
                seed["context"],
                ticket_id=ticket_id,
                reason="Concurrent ticket invalidation",
            ).id
        finally:
            session.close()

    results = _run_together([finalize, void_ticket])
    errors = [r[1] for r in results if r[0] == "error"]
    assert all(isinstance(exc, IneligibleTicketError) for exc in errors), errors
    session = seed["factory"]()
    try:
        ticket = session.get(WeighbridgeTicket, ticket_id)
        assert ticket.status == "voided"
        decision = session.execute(
            select(QualityDecision).where(QualityDecision.inspection_id == fixture["inspection_id"])
        ).scalar_one_or_none()
        if decision is not None:
            # Historical decision is preserved but deactivated by ticket voiding.
            assert decision.is_authoritative is False
            assert decision.superseded_at is not None
    finally:
        session.close()


# --- Concurrent reinspection ------------------------------------------------


def test_concurrent_reinspection_only_one_replacement(db_engine) -> None:
    seed = _seed(db_engine)
    setup = _quality_setup(seed, suffix="REINSPECT", rejection="20")
    ticket_id = _finalized_ticket(seed, vehicle="ER-7")
    fixture = _inspection(
        seed,
        ticket_id,
        setup["specification_id"],
        setup["parameter_id"],
        value="25",
        finalize_outcome="rejected",
    )

    def reinspect(reason: str):
        session = seed["factory"]()
        try:
            return quality_inspections.handle_reinspect(
                session,
                seed["context"],
                inspection_id=fixture["inspection_id"],
                reason=reason,
            ).id
        finally:
            session.close()

    results = _run_together(
        [lambda: reinspect("First request"), lambda: reinspect("Second request")]
    )
    successes = [r for r in results if r[0] == "ok"]
    errors = [r[1] for r in results if r[0] == "error"]
    assert len(successes) == 1, results
    assert all(isinstance(exc, QualityInspectionSupersededError) for exc in errors), errors
    session = seed["factory"]()
    try:
        original = session.get(QualityInspection, fixture["inspection_id"])
        assert original.status == "superseded"
        active = (
            session.execute(
                select(QualityInspection).where(
                    QualityInspection.weighbridge_ticket_id == ticket_id,
                    QualityInspection.status.notin_(("superseded", "voided")),
                )
            )
            .scalars()
            .all()
        )
        assert len(active) == 1
        old_decision = session.execute(
            select(QualityDecision).where(QualityDecision.inspection_id == fixture["inspection_id"])
        ).scalar_one()
        assert old_decision.is_authoritative is False
    finally:
        session.close()


# --- Idempotency key conflicts under a race ---------------------------------


def test_idempotency_conflict_under_race(db_engine) -> None:
    seed = _seed(db_engine)
    setup = _quality_setup(seed, suffix="IDEM")
    ticket_id = _finalized_ticket(seed, vehicle="ER-8")
    fixture = _inspection(seed, ticket_id, setup["specification_id"], setup["parameter_id"])
    key = f"race-key-{uuid7()}"

    def finalize(outcome: str):
        session = seed["factory"]()
        try:
            return quality_inspections.handle_finalize_decision(
                session,
                seed["context"],
                inspection_id=fixture["inspection_id"],
                outcome=outcome,
                reason="Race",
                idempotency_key=key,
            ).id
        finally:
            session.close()

    results = _run_together([lambda: finalize("accepted"), lambda: finalize("rejected")])
    successes = [r for r in results if r[0] == "ok"]
    errors = [r[1] for r in results if r[0] == "error"]
    assert len(successes) == 1, results
    assert all(isinstance(exc, IdempotencyConflictError) for exc in errors), errors
    session = seed["factory"]()
    try:
        decisions = (
            session.execute(
                select(QualityDecision).where(
                    QualityDecision.inspection_id == fixture["inspection_id"]
                )
            )
            .scalars()
            .all()
        )
        assert len(decisions) == 1
    finally:
        session.close()


# --- Transaction rollback ----------------------------------------------------


def test_transaction_rollback_on_denied_override_finalization(db_engine) -> None:
    seed = _seed(db_engine)
    setup = _quality_setup(seed, suffix="ROLLBACK", rejection="20")
    ticket_id = _finalized_ticket(seed, vehicle="ER-9")
    fixture = _inspection(
        seed,
        ticket_id,
        setup["specification_id"],
        setup["parameter_id"],
        value="25",
    )
    limited_context = AuthorizationContext(
        user_id=seed["actor_id"],
        org_id=seed["org_id"],
        permissions=ALL - {pperms.QUALITY_INSPECTIONS_OVERRIDE},
    )
    session = seed["factory"]()
    try:
        with pytest.raises(AuthorizationDeniedError):
            quality_inspections.handle_finalize_decision(
                session,
                limited_context,
                inspection_id=fixture["inspection_id"],
                outcome="accepted",
                override_reason="Attempt without capability",
            )
    finally:
        session.rollback()
        session.close()
    session = seed["factory"]()
    try:
        inspection = session.get(QualityInspection, fixture["inspection_id"])
        assert inspection.status == "evaluated"
        assert inspection.finalized_at is None
        assert (
            session.execute(
                select(QualityDecision).where(
                    QualityDecision.inspection_id == fixture["inspection_id"]
                )
            ).scalar_one_or_none()
            is None
        )
    finally:
        session.close()


# --- Unique constraints and referential integrity ---------------------------


def test_unique_constraints_and_referential_integrity(db_engine) -> None:
    seed = _seed(db_engine)
    setup = _quality_setup(seed, suffix="INTEG")
    ticket_id = _finalized_ticket(seed, vehicle="ER-10")
    fixture = _inspection(
        seed,
        ticket_id,
        setup["specification_id"],
        setup["parameter_id"],
        evaluate=False,
    )
    session = seed["factory"]()
    try:
        inspection = session.get(QualityInspection, fixture["inspection_id"])
        duplicate = QualityObservation(
            id=uuid7(),
            organization_id=seed["org_id"],
            branch_id=seed["branch_id"],
            inspection_id=inspection.id,
            sample_id=fixture["sample_id"],
            parameter_id=setup["parameter_id"],
            sequence_no=99,
            observed_value=Decimal("19"),
            measurement_method=None,
            is_active=True,
            supersedes_observation_id=None,
            correction_reason=None,
            measured_at=datetime.now(UTC),
            recorded_by_id=seed["actor_id"],
        )
        session.add(duplicate)
        with pytest.raises(IntegrityError) as exc_info:
            session.commit()
        assert integrity_constraint_name(exc_info.value) == (
            "uq_quality_observation_active_sample_parameter"
        )
        session.rollback()
    finally:
        session.close()

    session = seed["factory"]()
    try:
        inspection = session.get(QualityInspection, fixture["inspection_id"])
        orphan = QualityObservation(
            id=uuid7(),
            organization_id=seed["org_id"],
            branch_id=seed["branch_id"],
            inspection_id=inspection.id,
            sample_id=fixture["sample_id"],
            parameter_id=uuid7(),
            sequence_no=100,
            observed_value=Decimal("19"),
            measurement_method=None,
            is_active=True,
            supersedes_observation_id=None,
            correction_reason=None,
            measured_at=datetime.now(UTC),
            recorded_by_id=seed["actor_id"],
        )
        session.add(orphan)
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()
    finally:
        session.close()


# --- Decimal persistence -----------------------------------------------------


def test_decimal_persistence_exact_scale(db_engine) -> None:
    seed = _seed(db_engine)
    setup = _quality_setup(
        seed,
        suffix="DECIMAL",
        policy_type="dry_matter_equivalent",
        reference="14",
    )
    ticket_id = _finalized_ticket(seed, vehicle="ER-11")
    fixture = _inspection(seed, ticket_id, setup["specification_id"], setup["parameter_id"])
    session = seed["factory"]()
    try:
        evaluation = session.get(QualityEvaluation, fixture["evaluation_id"])
        assert evaluation is not None
        assert evaluation.physical_net_load == Decimal("10000.000000000000")
        assert evaluation.total_deduction == Decimal("465.116279069767")
        assert evaluation.quality_adjusted_quantity == Decimal("9534.883720930233")
        assert evaluation.physical_net_load_unit_code == "KG"
        line = session.execute(
            select(QualityEvaluation).where(QualityEvaluation.id == fixture["evaluation_id"])
        ).scalar_one()
        assert line.calculation_version == "p3.3-v1"
        assert session.get(WeighbridgeTicket, ticket_id).status == "finalized"
    finally:
        session.close()


# --- Concurrent evaluation ----------------------------------------------------


def test_concurrent_evaluation_only_one_current_result(db_engine) -> None:
    seed = _seed(db_engine)
    setup = _quality_setup(seed, suffix="EVALRACE")
    ticket_id = _finalized_ticket(seed, vehicle="ER-12")
    fixture = _inspection(
        seed,
        ticket_id,
        setup["specification_id"],
        setup["parameter_id"],
        evaluate=False,
    )

    def evaluate():
        session = seed["factory"]()
        try:
            return quality_inspections.handle_evaluate(
                session,
                seed["context"],
                inspection_id=fixture["inspection_id"],
                idempotency_key=f"qe-{uuid7()}",
            ).id
        finally:
            session.close()

    results = _run_together([evaluate, evaluate])
    successes = [r for r in results if r[0] == "ok"]
    errors = [r[1] for r in results if r[0] == "error"]
    assert len(successes) == 1, results
    assert all(isinstance(exc, InvalidTransitionError) for exc in errors), errors
    session = seed["factory"]()
    try:
        inspection = session.get(QualityInspection, fixture["inspection_id"])
        assert inspection.status == "evaluated"
        assert inspection.current_evaluation_id == successes[0][1]
        evaluations = (
            session.execute(
                select(QualityEvaluation).where(
                    QualityEvaluation.inspection_id == fixture["inspection_id"]
                )
            )
            .scalars()
            .all()
        )
        assert len(evaluations) == 1
    finally:
        session.close()


# --- Finalization vs reinspection -------------------------------------------


def test_concurrent_finalization_vs_reinspection(db_engine) -> None:
    seed = _seed(db_engine)
    setup = _quality_setup(seed, suffix="FINALREINSPECT")
    ticket_id = _finalized_ticket(seed, vehicle="ER-13")
    fixture = _inspection(seed, ticket_id, setup["specification_id"], setup["parameter_id"])

    def finalize():
        session = seed["factory"]()
        try:
            return quality_inspections.handle_finalize_decision(
                session,
                seed["context"],
                inspection_id=fixture["inspection_id"],
                outcome="accepted",
            ).id
        finally:
            session.close()

    def reinspect():
        session = seed["factory"]()
        try:
            return quality_inspections.handle_reinspect(
                session,
                seed["context"],
                inspection_id=fixture["inspection_id"],
                reason="Concurrent reinspection",
            ).id
        finally:
            session.close()

    results = _run_together([finalize, reinspect])
    errors = [r[1] for r in results if r[0] == "error"]
    assert all(isinstance(exc, QualityInspectionSupersededError) for exc in errors), errors
    session = seed["factory"]()
    try:
        original = session.get(QualityInspection, fixture["inspection_id"])
        assert original.status == "superseded"
        replacements = (
            session.execute(
                select(QualityInspection).where(
                    QualityInspection.reinspects_inspection_id == original.id
                )
            )
            .scalars()
            .all()
        )
        assert len(replacements) == 1
        decision = session.execute(
            select(QualityDecision).where(QualityDecision.inspection_id == original.id)
        ).scalar_one_or_none()
        if decision is not None:
            assert decision.is_authoritative is False
            assert decision.superseded_at is not None
    finally:
        session.close()


# --- Policy retirement vs specification approval ----------------------------


def test_concurrent_specification_approval_vs_policy_retirement(db_engine) -> None:
    seed = _seed(db_engine)
    session = seed["factory"]()
    try:
        parameter = quality_specifications.handle_create_parameter(
            session,
            seed["context"],
            code="MOISTURE-POLRACE",
            name="Moisture",
        )
        policy = quality_specifications.handle_create_policy(
            session,
            seed["context"],
            code="M-POLRACE",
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
            code="PADDY-POLRACE",
            effective_from=TODAY - timedelta(days=1),
            effective_to=TODAY + timedelta(days=365),
            product_id=seed["product_id"],
            requirements=[
                {
                    "parameter_id": parameter.id,
                    "deduction_policy_id": policy.id,
                    "required": True,
                }
            ],
        )
        spec_id = specification.id
        policy_id = policy.id
    finally:
        session.close()

    def approve_spec():
        session = seed["factory"]()
        try:
            quality_specifications.handle_transition_specification(
                session,
                seed["context"],
                specification_id=spec_id,
                target="approved",
            )
            return spec_id
        finally:
            session.close()

    def retire_policy():
        session = seed["factory"]()
        try:
            quality_specifications.handle_transition_policy(
                session,
                seed["context"],
                policy_id=policy_id,
                target="retired",
                reason="Concurrent retire",
            )
            return policy_id
        finally:
            session.close()

    results = _run_together([approve_spec, retire_policy])
    successes = [r for r in results if r[0] == "ok"]
    errors = [r[1] for r in results if r[0] == "error"]
    assert len(successes) == 1, results
    assert all(isinstance(exc, DeductionPolicyInUseError) for exc in errors), errors
    from pyrb.modules.procurement.infrastructure.quality_models import (
        DeductionPolicy,
        QualitySpecification,
    )

    session = seed["factory"]()
    try:
        assert session.get(QualitySpecification, spec_id).status == "approved"
        assert session.get(DeductionPolicy, policy_id).status == "active"
    finally:
        session.close()


# --- Late commit failure rollback -------------------------------------------


def test_finalization_commit_conflict_rolls_back_partial_state(db_engine) -> None:
    seed = _seed(db_engine)
    setup = _quality_setup(seed, suffix="LATEROLLBACK")
    ticket_id = _finalized_ticket(seed, vehicle="ER-14")
    fixture = _inspection(seed, ticket_id, setup["specification_id"], setup["parameter_id"])
    # Create an unrelated superseded inspection + authoritative decision for the
    # same ticket so finalization of the target inspection hits the partial
    # unique authoritative-decision index at commit time.
    session = seed["factory"]()
    try:
        target = session.get(QualityInspection, fixture["inspection_id"])
        other_id = uuid7()
        now = datetime.now(UTC)
        session.add(
            QualityInspection(
                id=other_id,
                organization_id=seed["org_id"],
                branch_id=seed["branch_id"],
                inspection_number=f"QI-CONFLICT-{uuid7().hex[-8:].upper()}",
                gate_entry_id=target.gate_entry_id,
                weighbridge_ticket_id=ticket_id,
                supplier_party_id=target.supplier_party_id,
                product_id=target.product_id,
                product_variant_id=target.product_variant_id,
                contract_id=target.contract_id,
                purchase_order_id=target.purchase_order_id,
                purchase_order_line_id=target.purchase_order_line_id,
                specification_id=target.specification_id,
                status="superseded",
                inspection_date=target.inspection_date,
                inspected_at=target.inspected_at,
                superseded_by_inspection_id=target.id,
                superseded_at=now,
                version=0,
                created_by_id=seed["actor_id"],
                updated_by_id=seed["actor_id"],
            )
        )
        session.flush()
        session.add(
            QualityDecision(
                id=uuid7(),
                organization_id=seed["org_id"],
                branch_id=seed["branch_id"],
                inspection_id=other_id,
                evaluation_id=fixture["evaluation_id"],
                weighbridge_ticket_id=ticket_id,
                outcome="accepted",
                calculated_recommendation="accepted",
                reason=None,
                is_override=False,
                is_authoritative=True,
                superseded_at=None,
                decided_at=now,
                decided_by_id=seed["actor_id"],
            )
        )
        session.commit()
    finally:
        session.close()
    finalize_session = seed["factory"]()
    try:
        with pytest.raises(ConflictingQualityDecisionError):
            quality_inspections.handle_finalize_decision(
                finalize_session,
                seed["context"],
                inspection_id=fixture["inspection_id"],
                outcome="accepted",
            )
    finally:
        finalize_session.rollback()
        finalize_session.close()
    session = seed["factory"]()
    try:
        target = session.get(QualityInspection, fixture["inspection_id"])
        assert target.status == "evaluated"
        assert target.finalized_at is None
        assert (
            session.execute(
                select(QualityDecision).where(
                    QualityDecision.inspection_id == fixture["inspection_id"]
                )
            ).scalar_one_or_none()
            is None
        )
    finally:
        session.close()
