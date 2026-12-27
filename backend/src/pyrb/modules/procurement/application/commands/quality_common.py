"""Shared P3.3 command helpers: eligibility, references, snapshots, locking.

Handlers own transactions; these helpers never commit. Lock order is documented
in ``quality_repositories`` and matches P3.2 (gate -> ticket) before the quality
inspection aggregate.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam import AuthorizationContext
from pyrb.modules.procurement.application.commands import common
from pyrb.modules.procurement.domain.errors import (
    DeductionPolicyNotEligibleError,
    GateEntryNotFoundError,
    IneligibleTicketError,
    MissingRequiredObservationError,
    ProcurementInvalidError,
    ProcurementReferenceInvalidError,
    QualityParameterNotFoundError,
    QualitySpecificationNotFoundError,
    UnsupportedProductAllocationError,
    WeighbridgeTicketNotFoundError,
)
from pyrb.modules.procurement.domain.quality_rules import (
    DeductionLineResult,
    EvaluationResult,
    ObservationValue,
    PolicyRule,
    RequirementRule,
    effective_on,
    evaluate_quality,
)
from pyrb.modules.procurement.domain.rules import normalize_optional_text
from pyrb.modules.procurement.domain.weighbridge_rules import (
    TICKET_STATUS_FINALIZED,
)
from pyrb.modules.procurement.infrastructure.models import (
    Contract,
    PurchaseOrder,
)
from pyrb.modules.procurement.infrastructure.quality_models import (
    DeductionPolicy,
    QualityInspection,
    QualityObservation,
    QualityParameter,
    QualitySpecification,
    QualitySpecificationRequirement,
)
from pyrb.modules.procurement.infrastructure.quality_repositories import (
    DeductionPolicyRepository,
    QualityObservationRepository,
    QualityParameterRepository,
    QualitySpecificationRepository,
    QualitySpecificationRequirementRepository,
)
from pyrb.modules.procurement.infrastructure.repositories import (
    ContractLineRepository,
    ContractRepository,
    GateEntryRepository,
    PurchaseOrderLineRepository,
    PurchaseOrderRepository,
    WeighbridgeTicketRepository,
    WeighmentEventRepository,
)
from pyrb.modules.procurement.infrastructure.weighbridge_models import (
    GateEntry,
    WeighbridgeTicket,
)
from pyrb.platform.audit.catalogue import CATEGORY_BUSINESS
from pyrb.platform.audit.context import AuditResource
from pyrb.platform.audit.service import AuditRecorder, user_action_spec

ELIGIBLE_POLICY_STATUSES = frozenset({"active", "retired"})


def audit_quality(
    session: SASession,
    context: AuthorizationContext,
    *,
    action: str,
    org_id: uuid.UUID,
    branch_id: uuid.UUID | None,
    resource_type: str,
    resource_id: uuid.UUID,
    metadata: dict[str, Any] | None = None,
) -> None:
    AuditRecorder(session).record(
        user_action_spec(
            action=action,
            category=CATEGORY_BUSINESS,
            user_id=context.user_id,
            org_id=org_id,
            branch_id=branch_id,
            resource=AuditResource(type=resource_type, id=str(resource_id)),
            metadata=metadata,
        )
    )


def normalize_optional_method(value: Any, *, field: str) -> str | None:
    return normalize_optional_text(value, field=field, max_length=64)


def validate_inspected_at(value: datetime | None) -> datetime:
    if value is None:
        return datetime.now(UTC)
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    if value > datetime.now(UTC):
        raise ProcurementInvalidError("inspected_at must not be in the future.")
    return value


def validate_collected_at(value: datetime | None) -> datetime:
    if value is None:
        return datetime.now(UTC)
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    if value > datetime.now(UTC):
        raise ProcurementInvalidError("collected_at must not be in the future.")
    return value


def validate_measured_at(value: datetime | None) -> datetime:
    if value is None:
        return datetime.now(UTC)
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    if value > datetime.now(UTC):
        raise ProcurementInvalidError("measured_at must not be in the future.")
    return value


def validate_inspection_date(value: date | None, inspected_at: datetime) -> date:
    if value is None:
        return inspected_at.date()
    if value > datetime.now(UTC).date():
        raise ProcurementInvalidError("inspection_date must not be in the future.")
    return value


def validate_optional_branch(
    session: SASession, org_id: uuid.UUID, branch_id: uuid.UUID | None
) -> None:
    if branch_id is not None:
        common.validate_branch(session, org_id, branch_id)


def lock_quality_ticket(
    session: SASession,
    context: AuthorizationContext,
    ticket_id: uuid.UUID,
) -> tuple[WeighbridgeTicket, GateEntry]:
    """Lock gate first, then ticket, then re-read (P3.2-compatible order)."""
    row = WeighbridgeTicketRepository(session).get_in_org(ticket_id, context.org_id)
    if row is None:
        raise WeighbridgeTicketNotFoundError()
    gate = GateEntryRepository(session).get_for_update(row.gate_entry_id, context.org_id)
    if gate is None:
        raise GateEntryNotFoundError()
    ticket = WeighbridgeTicketRepository(session).get_for_update(ticket_id, context.org_id)
    if ticket is None:
        raise WeighbridgeTicketNotFoundError()
    return ticket, gate


def assert_ticket_eligible(
    session: SASession,
    *,
    org_id: uuid.UUID,
    ticket: WeighbridgeTicket,
    gate: GateEntry,
) -> None:
    """Use actual P3.2 evidence, not merely a foreign-key identifier."""
    if (
        ticket.organization_id != org_id
        or ticket.gate_entry_id != gate.id
        or ticket.branch_id != gate.branch_id
    ):
        raise IneligibleTicketError()
    if ticket.status != TICKET_STATUS_FINALIZED or ticket.voided_at is not None:
        raise IneligibleTicketError()
    if (
        ticket.net_load_weight is None
        or Decimal(ticket.net_load_weight) <= 0
        or ticket.net_load_unit_code != "KG"
        or ticket.loaded_weighment_event_id is None
        or ticket.empty_weighment_event_id is None
    ):
        raise IneligibleTicketError()
    event_repo = WeighmentEventRepository(session)
    loaded = event_repo.get_in_org(ticket.loaded_weighment_event_id, org_id)
    empty = event_repo.get_in_org(ticket.empty_weighment_event_id, org_id)
    if (
        loaded is None
        or empty is None
        or not loaded.is_active
        or not empty.is_active
        or loaded.ticket_id != ticket.id
        or empty.ticket_id != ticket.id
        or loaded.measurement_role != "loaded"
        or empty.measurement_role != "empty"
        or loaded.canonical_weight != ticket.loaded_weight_canonical
        or empty.canonical_weight != ticket.empty_weight_canonical
    ):
        raise IneligibleTicketError()
    if Decimal(loaded.canonical_weight) - Decimal(empty.canonical_weight) != Decimal(
        ticket.net_load_weight
    ):
        raise IneligibleTicketError()


def _distinct_products(
    lines: Iterable[Any],
) -> set[tuple[uuid.UUID, uuid.UUID | None]]:
    return {(line.product_id, line.product_variant_id) for line in lines}


def resolve_ticket_product(
    session: SASession,
    *,
    org_id: uuid.UUID,
    gate: GateEntry,
) -> tuple[uuid.UUID | None, uuid.UUID | None]:
    """Resolve at most one product/variant from the visit's commercial references.

    A visit with no product reference returns (None, None); the inspection
    handler may then accept an explicit active product/variant resolution.
    """
    if gate.expected_product_id is not None:
        return gate.expected_product_id, gate.expected_product_variant_id
    candidates: set[tuple[uuid.UUID, uuid.UUID | None]] = set()
    if gate.purchase_order_line_id is not None and gate.purchase_order_id is not None:
        line = PurchaseOrderLineRepository(session).get_in_order(
            gate.purchase_order_line_id, gate.purchase_order_id, org_id
        )
        if line is None:
            raise ProcurementReferenceInvalidError("Purchase order line reference is invalid.")
        candidates.add((line.product_id, line.product_variant_id))
    elif gate.purchase_order_id is not None:
        po_lines = PurchaseOrderLineRepository(session).list_for_order(
            gate.purchase_order_id, org_id
        )
        candidates.update(_distinct_products(po_lines))
    elif gate.contract_id is not None:
        contract_lines = ContractLineRepository(session).list_for_contract(gate.contract_id, org_id)
        candidates.update(_distinct_products(contract_lines))
    if len(candidates) > 1:
        raise UnsupportedProductAllocationError()
    if not candidates:
        return None, None
    product_id, variant_id = next(iter(candidates))
    return product_id, variant_id


def _line_matches_product(
    line: Any,
    product_id: uuid.UUID,
    product_variant_id: uuid.UUID | None,
) -> bool:
    if line.product_id != product_id:
        return False
    return not (
        product_variant_id is not None
        and line.product_variant_id is not None
        and product_variant_id != line.product_variant_id
    )


def validate_commercial_references(
    session: SASession,
    *,
    org_id: uuid.UUID,
    gate: GateEntry,
    product_id: uuid.UUID,
    product_variant_id: uuid.UUID | None,
) -> tuple[uuid.UUID | None, uuid.UUID | None, uuid.UUID | None]:
    """Re-check ticket/gate/contract/PO supplier and product agreement."""
    contract: Contract | None = None
    if gate.contract_id is not None:
        contract = ContractRepository(session).get_in_org(gate.contract_id, org_id)
        if contract is None or contract.branch_id != gate.branch_id:
            raise ProcurementReferenceInvalidError("Contract reference is invalid for this branch.")
    po: PurchaseOrder | None = None
    if gate.purchase_order_id is not None:
        po = PurchaseOrderRepository(session).get_in_org(gate.purchase_order_id, org_id)
        if po is None or po.branch_id != gate.branch_id:
            raise ProcurementReferenceInvalidError(
                "Purchase order reference is invalid for this branch."
            )
        if po.contract_id is not None and gate.contract_id != po.contract_id:
            raise ProcurementReferenceInvalidError("Purchase order and contract do not agree.")
    if gate.purchase_order_line_id is not None:
        if po is None:
            raise ProcurementReferenceInvalidError(
                "A purchase order line reference requires its purchase order."
            )
        line = PurchaseOrderLineRepository(session).get_in_order(
            gate.purchase_order_line_id, po.id, org_id
        )
        if line is None:
            raise ProcurementReferenceInvalidError("Purchase order line reference is invalid.")
        if not _line_matches_product(line, product_id, product_variant_id):
            raise ProcurementReferenceInvalidError(
                "The resolved product does not match the purchase order line."
            )
    elif po is not None:
        po_lines = PurchaseOrderLineRepository(session).list_for_order(po.id, org_id)
        if po_lines and not any(
            _line_matches_product(line, product_id, product_variant_id) for line in po_lines
        ):
            raise ProcurementReferenceInvalidError(
                "The resolved product does not match the purchase order lines."
            )
    if contract is not None:
        contract_lines = ContractLineRepository(session).list_for_contract(contract.id, org_id)
        if contract_lines and not any(
            _line_matches_product(line, product_id, product_variant_id) for line in contract_lines
        ):
            raise ProcurementReferenceInvalidError(
                "The resolved product does not match the contract lines."
            )
    resolved_supplier = common.resolve_supplier_reference(
        gate.supplier_party_id,
        None if contract is None else contract.supplier_party_id,
        None if po is None else po.supplier_party_id,
    )
    if gate.supplier_party_id is not None and resolved_supplier != gate.supplier_party_id:
        raise ProcurementReferenceInvalidError("Supplier references do not match.")
    if gate.supplier_party_id is None and resolved_supplier is not None:
        raise ProcurementReferenceInvalidError(
            "The supplier is absent from the gate entry but present on the commitment."
        )
    return resolved_supplier, gate.contract_id, gate.purchase_order_id


def validate_specification_scope(
    specification: QualitySpecification,
    *,
    branch_id: uuid.UUID,
    product_id: uuid.UUID,
    contract_id: uuid.UUID | None,
    inspection_date: date,
    require_active: bool = True,
) -> None:
    if require_active and specification.status != "active":
        raise QualitySpecificationNotFoundError()
    if specification.branch_id is not None and specification.branch_id != branch_id:
        raise QualitySpecificationNotFoundError()
    if specification.product_id is not None and specification.product_id != product_id:
        raise QualitySpecificationNotFoundError()
    if contract_id is None:
        if specification.contract_id is not None:
            raise QualitySpecificationNotFoundError()
    elif specification.contract_id != contract_id:
        raise QualitySpecificationNotFoundError()
    if not effective_on(
        effective_from=specification.effective_from,
        effective_to=specification.effective_to,
        on_date=inspection_date,
    ):
        raise QualitySpecificationNotFoundError()


def resolve_specification(
    session: SASession,
    *,
    org_id: uuid.UUID,
    branch_id: uuid.UUID,
    product_id: uuid.UUID,
    contract_id: uuid.UUID | None,
    inspection_date: date,
    specification_id: uuid.UUID | None,
) -> QualitySpecification:
    repo = QualitySpecificationRepository(session)
    if specification_id is not None:
        specification = repo.get_in_org(specification_id, org_id)
        if specification is None:
            raise QualitySpecificationNotFoundError()
        validate_specification_scope(
            specification,
            branch_id=branch_id,
            product_id=product_id,
            contract_id=contract_id,
            inspection_date=inspection_date,
        )
    elif contract_id is not None:
        candidates = repo.list_active_for_contract(
            org_id,
            contract_id=contract_id,
            product_id=product_id,
            branch_id=branch_id,
            on_date=inspection_date,
        )
        if not candidates:
            from pyrb.modules.procurement.domain.errors import (
                MissingQualitySpecificationError,
            )

            raise MissingQualitySpecificationError(
                "A contract delivery requires an active contract-specific quality "
                "specification; no default is silently substituted."
            )
        if len(candidates) > 1:
            from pyrb.modules.procurement.domain.errors import AmbiguousQualityPolicyError

            raise AmbiguousQualityPolicyError()
        specification = candidates[0]
    else:
        candidates = repo.list_active_for_product(
            org_id,
            product_id=product_id,
            branch_id=branch_id,
            on_date=inspection_date,
        )
        if len(candidates) > 1:
            from pyrb.modules.procurement.domain.errors import AmbiguousQualityPolicyError

            raise AmbiguousQualityPolicyError()
        if not candidates:
            candidates = repo.list_active_default(
                org_id, branch_id=branch_id, on_date=inspection_date
            )
            if len(candidates) > 1:
                from pyrb.modules.procurement.domain.errors import AmbiguousQualityPolicyError

                raise AmbiguousQualityPolicyError()
            if not candidates:
                from pyrb.modules.procurement.domain.errors import (
                    MissingQualitySpecificationError,
                )

                raise MissingQualitySpecificationError()
        specification = candidates[0]
    locked = repo.get_for_share(specification.id, org_id)
    if locked is None:
        raise QualitySpecificationNotFoundError()
    validate_specification_scope(
        locked,
        branch_id=branch_id,
        product_id=product_id,
        contract_id=contract_id,
        inspection_date=inspection_date,
    )
    return locked


def load_requirements(
    session: SASession,
    specification_id: uuid.UUID,
    org_id: uuid.UUID,
) -> list[QualitySpecificationRequirement]:
    return QualitySpecificationRequirementRepository(session).list_for_specification(
        specification_id, org_id
    )


def _policy_rule(policy: DeductionPolicy) -> PolicyRule:
    return PolicyRule(
        id=str(policy.id),
        code=policy.code,
        version=policy.policy_version,
        policy_type=policy.policy_type,
        parameter_id=None if policy.parameter_id is None else str(policy.parameter_id),
        reference_value=None if policy.reference_value is None else Decimal(policy.reference_value),
        calculation_basis=policy.calculation_basis,
        fixed_mass_kg=None if policy.fixed_mass_kg is None else Decimal(policy.fixed_mass_kg),
        tare_per_package_kg=None
        if policy.tare_per_package_kg is None
        else Decimal(policy.tare_per_package_kg),
        rounding_scale=policy.rounding_scale,
        affects=policy.affects,
    )


def build_requirement_rules(
    session: SASession,
    *,
    org_id: uuid.UUID,
    requirements: list[QualitySpecificationRequirement],
    inspection_date: date,
    allow_retired_policies: bool = True,
    lock_policies: bool = False,
) -> tuple[
    list[RequirementRule], dict[uuid.UUID, QualityParameter], dict[uuid.UUID, DeductionPolicy]
]:
    parameter_repo = QualityParameterRepository(session)
    policy_ids = {
        requirement.deduction_policy_id
        for requirement in requirements
        if requirement.deduction_policy_id is not None
    }
    policy_repo = DeductionPolicyRepository(session)
    if lock_policies:
        policy_map = {
            policy.id: policy for policy in policy_repo.get_many_for_share(policy_ids, org_id)
        }
    else:
        policy_map = policy_repo.get_by_ids(policy_ids, org_id)
    parameters: dict[uuid.UUID, QualityParameter] = {}
    rules: list[RequirementRule] = []
    allowed = ELIGIBLE_POLICY_STATUSES if allow_retired_policies else frozenset({"active"})
    for requirement in requirements:
        parameter = parameter_repo.get_in_org(requirement.parameter_id, org_id)
        if parameter is None:
            raise QualityParameterNotFoundError()
        parameters[parameter.id] = parameter
        policy = None
        if requirement.deduction_policy_id is not None:
            policy = policy_map.get(requirement.deduction_policy_id)
            if policy is None:
                from pyrb.modules.procurement.domain.errors import (
                    DeductionPolicyNotFoundError,
                )

                raise DeductionPolicyNotFoundError()
            if policy.status not in allowed:
                raise DeductionPolicyNotEligibleError()
            if not effective_on(
                effective_from=policy.effective_from,
                effective_to=policy.effective_to,
                on_date=inspection_date,
            ):
                raise DeductionPolicyNotEligibleError()
            if policy.parameter_id != requirement.parameter_id:
                raise DeductionPolicyNotEligibleError(
                    "The deduction policy applies to a different quality parameter."
                )
        rules.append(
            RequirementRule(
                sequence_no=requirement.sequence_no,
                parameter_id=str(parameter.id),
                parameter_code=parameter.code,
                parameter_name=parameter.name,
                parameter_min_value=Decimal(parameter.min_value),
                parameter_max_value=Decimal(parameter.max_value),
                parameter_decimal_places=parameter.decimal_places,
                required=requirement.required,
                reference_value=None
                if requirement.reference_value is None
                else Decimal(requirement.reference_value),
                min_acceptable=None
                if requirement.min_acceptable is None
                else Decimal(requirement.min_acceptable),
                max_acceptable=None
                if requirement.max_acceptable is None
                else Decimal(requirement.max_acceptable),
                warning_threshold=None
                if requirement.warning_threshold is None
                else Decimal(requirement.warning_threshold),
                rejection_threshold=None
                if requirement.rejection_threshold is None
                else Decimal(requirement.rejection_threshold),
                policy=None if policy is None else _policy_rule(policy),
            )
        )
    return rules, parameters, policy_map


def load_packaging_policy(
    session: SASession,
    *,
    org_id: uuid.UUID,
    specification: QualitySpecification,
    inspection_date: date,
    allow_retired: bool = False,
    for_share: bool = False,
) -> DeductionPolicy | None:
    if specification.packaging_policy_id is None:
        return None
    policy_repo = DeductionPolicyRepository(session)
    if for_share:
        locked = policy_repo.get_many_for_share([specification.packaging_policy_id], org_id)
        policy = locked[0] if locked else None
    else:
        policy = policy_repo.get_in_org(specification.packaging_policy_id, org_id)
    if policy is None:
        raise DeductionPolicyNotEligibleError()
    allowed = ELIGIBLE_POLICY_STATUSES if allow_retired else frozenset({"active"})
    if policy.status not in allowed:
        raise DeductionPolicyNotEligibleError()
    if policy.policy_type != "packaging_tare":
        raise DeductionPolicyNotEligibleError("The packaging policy type is invalid.")
    if not effective_on(
        effective_from=policy.effective_from,
        effective_to=policy.effective_to,
        on_date=inspection_date,
    ):
        raise DeductionPolicyNotEligibleError()
    return policy


def collect_observations(
    session: SASession,
    *,
    inspection: QualityInspection,
    requirements: list[RequirementRule],
    parameters: dict[uuid.UUID, QualityParameter],
) -> tuple[dict[str, ObservationValue], list[str], list[str]]:
    active = QualityObservationRepository(session).list_active_for_inspection(
        inspection.id, inspection.organization_id
    )
    if inspection.designated_sample_id is not None:
        active = [row for row in active if row.sample_id == inspection.designated_sample_id]
    grouped: dict[uuid.UUID, list[QualityObservation]] = {}
    for row in active:
        grouped.setdefault(row.parameter_id, []).append(row)
    selected: dict[str, ObservationValue] = {}
    missing: list[str] = []
    conflicts: list[str] = []
    for requirement in requirements:
        parameter_id = uuid.UUID(requirement.parameter_id)
        rows = grouped.get(parameter_id, [])
        code = (
            parameters[parameter_id].code
            if parameter_id in parameters
            else requirement.parameter_code
        )
        if not rows:
            if requirement.required or requirement.policy is not None:
                missing.append(code)
            continue
        if len(rows) > 1:
            conflicts.append(code)
            continue
        row = rows[0]
        selected[requirement.parameter_id] = ObservationValue(
            parameter_id=requirement.parameter_id,
            parameter_code=code,
            sample_id=str(row.sample_id),
            observation_id=str(row.id),
            value=Decimal(row.observed_value),
        )
    return selected, missing, conflicts


def selected_observations(
    session: SASession,
    *,
    inspection: QualityInspection,
    requirements: list[RequirementRule],
    parameters: dict[uuid.UUID, QualityParameter],
) -> dict[str, ObservationValue]:
    selected, missing, conflicts = collect_observations(
        session,
        inspection=inspection,
        requirements=requirements,
        parameters=parameters,
    )
    if missing:
        raise MissingRequiredObservationError(
            "Missing required quality observations: " + ", ".join(sorted(missing))
        )
    if conflicts:
        from pyrb.modules.procurement.domain.errors import ConflictingObservationError

        raise ConflictingObservationError(
            "Multiple active observations exist for: " + ", ".join(sorted(conflicts))
        )
    return selected


def prepare_evaluation(
    session: SASession,
    *,
    inspection: QualityInspection,
    ticket: WeighbridgeTicket,
    specification: QualitySpecification,
    packaging_quantity: int | None,
    require_active_documents: bool = True,
) -> tuple[
    EvaluationResult,
    dict[str, Any],
    dict[str, Any],
    dict[str, Any],
    dict[str, Any],
]:
    requirements_rows = load_requirements(session, specification.id, inspection.organization_id)
    rules, parameters, policy_map = build_requirement_rules(
        session,
        org_id=inspection.organization_id,
        requirements=requirements_rows,
        inspection_date=inspection.inspection_date,
        allow_retired_policies=not require_active_documents,
        lock_policies=require_active_documents,
    )
    packaging_policy = load_packaging_policy(
        session,
        org_id=inspection.organization_id,
        specification=specification,
        inspection_date=inspection.inspection_date,
        allow_retired=not require_active_documents,
        for_share=require_active_documents,
    )
    observations = selected_observations(
        session,
        inspection=inspection,
        requirements=rules,
        parameters=parameters,
    )
    event_repo = WeighmentEventRepository(session)
    loaded_event = (
        None
        if ticket.loaded_weighment_event_id is None
        else event_repo.get_in_org(ticket.loaded_weighment_event_id, inspection.organization_id)
    )
    empty_event = (
        None
        if ticket.empty_weighment_event_id is None
        else event_repo.get_in_org(ticket.empty_weighment_event_id, inspection.organization_id)
    )
    if packaging_policy is not None and packaging_policy.id not in policy_map:
        policy_map[packaging_policy.id] = packaging_policy
    result = evaluate_quality(
        physical_net_load=Decimal(ticket.net_load_weight or 0),
        requirements=rules,
        observations=observations,
        packaging_policy=None if packaging_policy is None else _policy_rule(packaging_policy),
        packaging_quantity=packaging_quantity,
    )
    specification_snapshot = _specification_snapshot(
        specification=specification,
        requirements=requirements_rows,
        parameters=parameters,
        policies=policy_map,
        packaging_policy=packaging_policy,
    )
    inputs = _inputs_snapshot(
        ticket=ticket,
        inspection=inspection,
        observations=observations,
        packaging_quantity=packaging_quantity,
        rules=rules,
        loaded_event=loaded_event,
        empty_event=empty_event,
    )
    policy_snapshot = _policy_snapshot(policy_map, packaging_policy)
    return (
        result,
        specification_snapshot,
        inputs,
        policy_snapshot,
        {
            "requirements": requirements_rows,
            "parameters": parameters,
            "policies": policy_map,
            "packaging_policy": packaging_policy,
        },
    )


def _decimal_text(value: Decimal | None) -> str | None:
    return None if value is None else format(value, "f")


def _canonical_decimal(value: Decimal, scale: int) -> str:
    """Format at the storage scale so same-session ORM values compare stably."""
    quantum = Decimal(1).scaleb(-scale)
    return format(Decimal(value).quantize(quantum), "f")


def _policy_snapshot(
    policies: dict[uuid.UUID, DeductionPolicy],
    packaging_policy: DeductionPolicy | None,
) -> dict[str, Any]:
    def _one(policy: DeductionPolicy) -> dict[str, Any]:
        return {
            "id": str(policy.id),
            "code": policy.code,
            "policy_version": policy.policy_version,
            "policy_type": policy.policy_type,
            "parameter_id": None if policy.parameter_id is None else str(policy.parameter_id),
            "reference_value": _decimal_text(
                None if policy.reference_value is None else Decimal(policy.reference_value)
            ),
            "calculation_basis": policy.calculation_basis,
            "fixed_mass_kg": _decimal_text(
                None if policy.fixed_mass_kg is None else Decimal(policy.fixed_mass_kg)
            ),
            "tare_per_package_kg": _decimal_text(
                None if policy.tare_per_package_kg is None else Decimal(policy.tare_per_package_kg)
            ),
            "rounding_scale": policy.rounding_scale,
            "rounding_mode": policy.rounding_mode,
            "affects": policy.affects,
            "effective_from": policy.effective_from.isoformat(),
            "effective_to": None
            if policy.effective_to is None
            else policy.effective_to.isoformat(),
        }

    snapshot = [_one(policy) for policy in sorted(policies.values(), key=lambda row: str(row.id))]
    return {
        "policies": snapshot,
        "packaging_policy": None if packaging_policy is None else _one(packaging_policy),
    }


def _specification_snapshot(
    *,
    specification: QualitySpecification,
    requirements: list[QualitySpecificationRequirement],
    parameters: dict[uuid.UUID, QualityParameter],
    policies: dict[uuid.UUID, DeductionPolicy],
    packaging_policy: DeductionPolicy | None,
) -> dict[str, Any]:
    return {
        "specification": {
            "id": str(specification.id),
            "code": specification.code,
            "spec_version": specification.spec_version,
            "branch_id": None if specification.branch_id is None else str(specification.branch_id),
            "contract_id": None
            if specification.contract_id is None
            else str(specification.contract_id),
            "product_id": None
            if specification.product_id is None
            else str(specification.product_id),
            "effective_from": specification.effective_from.isoformat(),
            "effective_to": None
            if specification.effective_to is None
            else specification.effective_to.isoformat(),
            "status": specification.status,
        },
        "requirements": [
            {
                "sequence_no": requirement.sequence_no,
                "parameter_id": str(requirement.parameter_id),
                "parameter_code": parameters[requirement.parameter_id].code,
                "parameter_name": parameters[requirement.parameter_id].name,
                "parameter_min_value": _decimal_text(
                    Decimal(parameters[requirement.parameter_id].min_value)
                ),
                "parameter_max_value": _decimal_text(
                    Decimal(parameters[requirement.parameter_id].max_value)
                ),
                "parameter_decimal_places": parameters[requirement.parameter_id].decimal_places,
                "required": requirement.required,
                "reference_value": _decimal_text(
                    None
                    if requirement.reference_value is None
                    else Decimal(requirement.reference_value)
                ),
                "min_acceptable": _decimal_text(
                    None
                    if requirement.min_acceptable is None
                    else Decimal(requirement.min_acceptable)
                ),
                "max_acceptable": _decimal_text(
                    None
                    if requirement.max_acceptable is None
                    else Decimal(requirement.max_acceptable)
                ),
                "warning_threshold": _decimal_text(
                    None
                    if requirement.warning_threshold is None
                    else Decimal(requirement.warning_threshold)
                ),
                "rejection_threshold": _decimal_text(
                    None
                    if requirement.rejection_threshold is None
                    else Decimal(requirement.rejection_threshold)
                ),
                "deduction_policy_id": None
                if requirement.deduction_policy_id is None
                else str(requirement.deduction_policy_id),
                "policy": None
                if requirement.deduction_policy_id is None
                else next(
                    (
                        _policy_snapshot_entry(policies[requirement.deduction_policy_id])
                        for _ in (0,)
                        if requirement.deduction_policy_id in policies
                    ),
                    None,
                ),
            }
            for requirement in requirements
        ],
        "packaging_policy": None
        if packaging_policy is None
        else _policy_snapshot_entry(packaging_policy),
    }


def _policy_snapshot_entry(policy: DeductionPolicy) -> dict[str, Any]:
    return {
        "id": str(policy.id),
        "code": policy.code,
        "policy_version": policy.policy_version,
        "policy_type": policy.policy_type,
        "parameter_id": None if policy.parameter_id is None else str(policy.parameter_id),
        "reference_value": _decimal_text(
            None if policy.reference_value is None else Decimal(policy.reference_value)
        ),
        "calculation_basis": policy.calculation_basis,
        "fixed_mass_kg": _decimal_text(
            None if policy.fixed_mass_kg is None else Decimal(policy.fixed_mass_kg)
        ),
        "tare_per_package_kg": _decimal_text(
            None if policy.tare_per_package_kg is None else Decimal(policy.tare_per_package_kg)
        ),
        "rounding_scale": policy.rounding_scale,
        "rounding_mode": policy.rounding_mode,
        "affects": policy.affects,
        "effective_from": policy.effective_from.isoformat(),
        "effective_to": None if policy.effective_to is None else policy.effective_to.isoformat(),
    }


def _measurement_snapshot(event: Any) -> dict[str, Any] | None:
    if event is None:
        return None
    return {
        "id": str(event.id),
        "measurement_role": event.measurement_role,
        "weight_value": _canonical_decimal(Decimal(event.weight_value), 3),
        "unit_id": str(event.unit_id),
        "unit_code_snapshot": event.unit_code_snapshot,
        "unit_factor_snapshot": _canonical_decimal(Decimal(event.unit_factor_snapshot), 12),
        "dimension_code": event.dimension_code,
        "canonical_weight": _canonical_decimal(Decimal(event.canonical_weight), 12),
    }


def _inputs_snapshot(
    *,
    ticket: WeighbridgeTicket,
    inspection: QualityInspection,
    observations: dict[str, ObservationValue],
    packaging_quantity: int | None,
    rules: list[RequirementRule],
    loaded_event: Any,
    empty_event: Any,
) -> dict[str, Any]:
    ordered = []
    for requirement in sorted(rules, key=lambda row: row.sequence_no):
        observation = observations.get(requirement.parameter_id)
        if observation is None:
            continue
        ordered.append(
            {
                "parameter_id": requirement.parameter_id,
                "parameter_code": requirement.parameter_code,
                "sample_id": observation.sample_id,
                "observation_id": observation.observation_id,
                "value": _canonical_decimal(observation.value, 6),
                "unit": "percentage_point",
            }
        )
    return {
        "ticket_id": str(ticket.id),
        "gate_entry_id": str(ticket.gate_entry_id),
        "loaded_weighment_event_id": str(ticket.loaded_weighment_event_id),
        "empty_weighment_event_id": str(ticket.empty_weighment_event_id),
        "loaded_measurement": _measurement_snapshot(loaded_event),
        "empty_measurement": _measurement_snapshot(empty_event),
        "physical_net_load": _canonical_decimal(Decimal(ticket.net_load_weight or 0), 12),
        "physical_net_load_unit_code": ticket.net_load_unit_code,
        "designated_sample_id": None
        if inspection.designated_sample_id is None
        else str(inspection.designated_sample_id),
        "designated_sample_reason": inspection.designated_sample_reason,
        "packaging_quantity": packaging_quantity,
        "observations": ordered,
    }


def deduction_lines_snapshot(lines: tuple[DeductionLineResult, ...]) -> list[dict[str, Any]]:
    return [
        {
            "sequence_no": line.sequence_no,
            "rule_key": line.rule_key,
            "policy_id": line.policy.id,
            "policy_code": line.policy.code,
            "policy_version": line.policy.version,
            "policy_type": line.policy.policy_type,
            "parameter_id": line.parameter_id,
            "parameter_code": line.parameter_code,
            "calculation_basis": line.calculation_basis,
            "basis_quantity": format(line.basis_quantity, "f"),
            "unrounded_amount": format(line.unrounded_amount, "f"),
            "deduction_amount": format(line.deduction_amount, "f"),
            "explanation": line.explanation,
            "affects": line.affects,
        }
        for line in lines
    ]
