"""P3.3 quality read services and view builders.

Reads are organization-bounded; a foreign document is indistinguishable from a
missing one (404). No writes and no audit events for reads (P1.4 read policy).
Bounded lists use deterministic ordering and limit/offset (max 200 at the API).
"""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session as SASession

from pyrb.modules.procurement.application.dto import (
    DeductionPolicyView,
    QualityDecisionView,
    QualityEvaluationDeductionView,
    QualityEvaluationDetailView,
    QualityEvaluationView,
    QualityInspectionDetailView,
    QualityInspectionView,
    QualityObservationView,
    QualityParameterView,
    QualitySampleView,
    QualitySpecificationDetailView,
    QualitySpecificationRequirementView,
    QualitySpecificationView,
)
from pyrb.modules.procurement.domain.errors import (
    DeductionPolicyNotFoundError,
    ProcurementInvalidError,
    QualityEvaluationNotFoundError,
    QualityInspectionNotFoundError,
    QualityParameterNotFoundError,
    QualitySpecificationNotFoundError,
)
from pyrb.modules.procurement.domain.quality_rules import (
    DOCUMENT_STATUSES,
    INSPECTION_STATUSES,
    RECOMMENDATIONS,
)
from pyrb.modules.procurement.infrastructure.quality_models import (
    DeductionPolicy,
    QualityDecision,
    QualityEvaluation,
    QualityEvaluationDeduction,
    QualityInspection,
    QualityObservation,
    QualityParameter,
    QualitySample,
    QualitySpecification,
    QualitySpecificationRequirement,
)
from pyrb.modules.procurement.infrastructure.quality_repositories import (
    DeductionPolicyRepository,
    QualityDecisionRepository,
    QualityEvaluationDeductionRepository,
    QualityEvaluationRepository,
    QualityInspectionRepository,
    QualityObservationRepository,
    QualityParameterRepository,
    QualitySampleRepository,
    QualitySpecificationRepository,
    QualitySpecificationRequirementRepository,
)

OPERATIONAL_VIEWS = frozenset(
    {
        "awaiting_sampling",
        "awaiting_evaluation",
        "requires_review",
        "finalized_accepted",
        "rejected",
        "requires_reinspection",
        "eligible_for_receiving",
    }
)


def parameter_view(row: QualityParameter) -> QualityParameterView:
    return QualityParameterView(
        id=row.id,
        organization_id=row.organization_id,
        code=row.code,
        name=row.name,
        description=row.description,
        value_kind=row.value_kind,
        min_value=Decimal(row.min_value),
        max_value=Decimal(row.max_value),
        decimal_places=row.decimal_places,
        measurement_method=row.measurement_method,
        is_active=row.is_active,
        created_at=row.created_at,
        updated_at=row.updated_at,
        created_by_id=row.created_by_id,
        updated_by_id=row.updated_by_id,
    )


def get_parameter(
    session: SASession, parameter_id: uuid.UUID, org_id: uuid.UUID
) -> QualityParameterView:
    row = QualityParameterRepository(session).get_in_org(parameter_id, org_id)
    if row is None:
        raise QualityParameterNotFoundError()
    return parameter_view(row)


def list_parameters(
    session: SASession,
    org_id: uuid.UUID,
    *,
    is_active: bool | None = None,
    code: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[QualityParameterView]:
    rows = QualityParameterRepository(session).list_in_org(
        org_id, is_active=is_active, code=code, limit=limit, offset=offset
    )
    return [parameter_view(row) for row in rows]


def policy_view(row: DeductionPolicy) -> DeductionPolicyView:
    return DeductionPolicyView(
        id=row.id,
        organization_id=row.organization_id,
        branch_id=row.branch_id,
        code=row.code,
        policy_version=row.policy_version,
        description=row.description,
        policy_type=row.policy_type,
        parameter_id=row.parameter_id,
        reference_value=None if row.reference_value is None else Decimal(row.reference_value),
        calculation_basis=row.calculation_basis,
        fixed_mass_kg=None if row.fixed_mass_kg is None else Decimal(row.fixed_mass_kg),
        tare_per_package_kg=None
        if row.tare_per_package_kg is None
        else Decimal(row.tare_per_package_kg),
        rounding_scale=row.rounding_scale,
        rounding_mode=row.rounding_mode,
        affects=row.affects,
        effective_from=row.effective_from,
        effective_to=row.effective_to,
        status=row.status,
        approved_at=row.approved_at,
        approved_by_id=row.approved_by_id,
        activated_at=row.activated_at,
        activated_by_id=row.activated_by_id,
        retired_at=row.retired_at,
        retired_by_id=row.retired_by_id,
        retire_reason=row.retire_reason,
        version=row.version,
        created_at=row.created_at,
        updated_at=row.updated_at,
        created_by_id=row.created_by_id,
        updated_by_id=row.updated_by_id,
    )


def get_policy(session: SASession, policy_id: uuid.UUID, org_id: uuid.UUID) -> DeductionPolicyView:
    row = DeductionPolicyRepository(session).get_in_org(policy_id, org_id)
    if row is None:
        raise DeductionPolicyNotFoundError()
    return policy_view(row)


def list_policies(
    session: SASession,
    org_id: uuid.UUID,
    *,
    status: str | None = None,
    statuses: tuple[str, ...] | None = None,
    policy_type: str | None = None,
    parameter_id: uuid.UUID | None = None,
    code: str | None = None,
    branch_id: uuid.UUID | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[DeductionPolicyView]:
    if status is not None and status not in DOCUMENT_STATUSES:
        raise ProcurementInvalidError("Unknown deduction policy status filter.")
    if statuses is not None and set(statuses) - DOCUMENT_STATUSES:
        raise ProcurementInvalidError("Unknown deduction policy status filter.")
    rows = DeductionPolicyRepository(session).list_in_org(
        org_id,
        status=status,
        statuses=statuses,
        policy_type=policy_type,
        parameter_id=parameter_id,
        code=code,
        branch_id=branch_id,
        limit=limit,
        offset=offset,
    )
    return [policy_view(row) for row in rows]


def _requirement_view(
    row: QualitySpecificationRequirement,
    parameters: dict[uuid.UUID, QualityParameter],
    policies: dict[uuid.UUID, DeductionPolicy],
) -> QualitySpecificationRequirementView:
    parameter = parameters[row.parameter_id]
    policy = None if row.deduction_policy_id is None else policies.get(row.deduction_policy_id)
    return QualitySpecificationRequirementView(
        id=row.id,
        specification_id=row.specification_id,
        sequence_no=row.sequence_no,
        parameter_id=row.parameter_id,
        parameter_code=parameter.code,
        parameter_name=parameter.name,
        parameter_min_value=Decimal(parameter.min_value),
        parameter_max_value=Decimal(parameter.max_value),
        parameter_decimal_places=parameter.decimal_places,
        reference_value=None if row.reference_value is None else Decimal(row.reference_value),
        min_acceptable=None if row.min_acceptable is None else Decimal(row.min_acceptable),
        max_acceptable=None if row.max_acceptable is None else Decimal(row.max_acceptable),
        warning_threshold=None if row.warning_threshold is None else Decimal(row.warning_threshold),
        rejection_threshold=None
        if row.rejection_threshold is None
        else Decimal(row.rejection_threshold),
        required=row.required,
        deduction_policy_id=row.deduction_policy_id,
        deduction_policy_code=None if policy is None else policy.code,
        deduction_policy_version=None if policy is None else policy.policy_version,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _specification_view(
    row: QualitySpecification, requirement_count: int
) -> QualitySpecificationView:
    return QualitySpecificationView(
        id=row.id,
        organization_id=row.organization_id,
        branch_id=row.branch_id,
        code=row.code,
        spec_version=row.spec_version,
        description=row.description,
        contract_id=row.contract_id,
        product_id=row.product_id,
        packaging_policy_id=row.packaging_policy_id,
        effective_from=row.effective_from,
        effective_to=row.effective_to,
        status=row.status,
        approved_at=row.approved_at,
        approved_by_id=row.approved_by_id,
        activated_at=row.activated_at,
        activated_by_id=row.activated_by_id,
        retired_at=row.retired_at,
        retired_by_id=row.retired_by_id,
        retire_reason=row.retire_reason,
        version=row.version,
        created_at=row.created_at,
        updated_at=row.updated_at,
        created_by_id=row.created_by_id,
        updated_by_id=row.updated_by_id,
        requirement_count=requirement_count,
    )


def specification_detail_view(
    session: SASession, row: QualitySpecification, org_id: uuid.UUID
) -> QualitySpecificationDetailView:
    requirements = QualitySpecificationRequirementRepository(session).list_for_specification(
        row.id, org_id
    )
    parameter_ids = {requirement.parameter_id for requirement in requirements}
    policy_ids = {
        requirement.deduction_policy_id
        for requirement in requirements
        if requirement.deduction_policy_id is not None
    }
    parameters = QualityParameterRepository(session).get_by_ids(parameter_ids, org_id)
    policies = DeductionPolicyRepository(session).get_by_ids(policy_ids, org_id)
    return QualitySpecificationDetailView(
        specification=_specification_view(row, len(requirements)),
        requirements=tuple(
            _requirement_view(requirement, parameters, policies) for requirement in requirements
        ),
    )


def get_specification(
    session: SASession, specification_id: uuid.UUID, org_id: uuid.UUID
) -> QualitySpecificationView:
    row = QualitySpecificationRepository(session).get_in_org(specification_id, org_id)
    if row is None:
        raise QualitySpecificationNotFoundError()
    counts = QualitySpecificationRequirementRepository(session).count_by_specifications(
        {row.id}, org_id
    )
    return _specification_view(row, counts.get(row.id, 0))


def get_specification_detail(
    session: SASession, specification_id: uuid.UUID, org_id: uuid.UUID
) -> QualitySpecificationDetailView:
    row = QualitySpecificationRepository(session).get_in_org(specification_id, org_id)
    if row is None:
        raise QualitySpecificationNotFoundError()
    return specification_detail_view(session, row, org_id)


def list_specifications(
    session: SASession,
    org_id: uuid.UUID,
    *,
    status: str | None = None,
    statuses: tuple[str, ...] | None = None,
    code: str | None = None,
    contract_id: uuid.UUID | None = None,
    product_id: uuid.UUID | None = None,
    branch_id: uuid.UUID | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[QualitySpecificationView]:
    if status is not None and status not in DOCUMENT_STATUSES:
        raise ProcurementInvalidError("Unknown quality specification status filter.")
    if statuses is not None and set(statuses) - DOCUMENT_STATUSES:
        raise ProcurementInvalidError("Unknown quality specification status filter.")
    rows = QualitySpecificationRepository(session).list_in_org(
        org_id,
        status=status,
        statuses=statuses,
        code=code,
        contract_id=contract_id,
        product_id=product_id,
        branch_id=branch_id,
        limit=limit,
        offset=offset,
    )
    counts = QualitySpecificationRequirementRepository(session).count_by_specifications(
        {row.id for row in rows}, org_id
    )
    return [_specification_view(row, counts.get(row.id, 0)) for row in rows]


def inspection_view(row: QualityInspection) -> QualityInspectionView:
    return QualityInspectionView(
        id=row.id,
        organization_id=row.organization_id,
        branch_id=row.branch_id,
        inspection_number=row.inspection_number,
        gate_entry_id=row.gate_entry_id,
        weighbridge_ticket_id=row.weighbridge_ticket_id,
        supplier_party_id=row.supplier_party_id,
        product_id=row.product_id,
        product_variant_id=row.product_variant_id,
        contract_id=row.contract_id,
        purchase_order_id=row.purchase_order_id,
        purchase_order_line_id=row.purchase_order_line_id,
        specification_id=row.specification_id,
        status=row.status,
        inspection_date=row.inspection_date,
        inspected_at=row.inspected_at,
        recorded_at=row.recorded_at,
        inspection_method=row.inspection_method,
        designated_sample_id=row.designated_sample_id,
        designated_sample_reason=row.designated_sample_reason,
        current_evaluation_id=row.current_evaluation_id,
        reinspects_inspection_id=row.reinspects_inspection_id,
        reinspection_reason=row.reinspection_reason,
        superseded_by_inspection_id=row.superseded_by_inspection_id,
        superseded_at=row.superseded_at,
        voided_at=row.voided_at,
        voided_by_id=row.voided_by_id,
        void_reason=row.void_reason,
        finalized_at=row.finalized_at,
        finalized_by_id=row.finalized_by_id,
        version=row.version,
        created_at=row.created_at,
        updated_at=row.updated_at,
        created_by_id=row.created_by_id,
        updated_by_id=row.updated_by_id,
    )


def sample_view(row: QualitySample) -> QualitySampleView:
    return QualitySampleView(
        id=row.id,
        inspection_id=row.inspection_id,
        sequence_no=row.sequence_no,
        collected_at=row.collected_at,
        collected_by_id=row.collected_by_id,
        notes=row.notes,
        created_at=row.created_at,
    )


def observation_view(
    row: QualityObservation, parameter: QualityParameter
) -> QualityObservationView:
    return QualityObservationView(
        id=row.id,
        inspection_id=row.inspection_id,
        sample_id=row.sample_id,
        parameter_id=row.parameter_id,
        parameter_code=parameter.code,
        parameter_name=parameter.name,
        sequence_no=row.sequence_no,
        observed_value=Decimal(row.observed_value),
        measurement_method=row.measurement_method,
        is_active=row.is_active,
        supersedes_observation_id=row.supersedes_observation_id,
        correction_reason=row.correction_reason,
        measured_at=row.measured_at,
        recorded_at=row.recorded_at,
        recorded_by_id=row.recorded_by_id,
    )


def evaluation_view(row: QualityEvaluation) -> QualityEvaluationView:
    return QualityEvaluationView(
        id=row.id,
        organization_id=row.organization_id,
        branch_id=row.branch_id,
        inspection_id=row.inspection_id,
        sequence_no=row.sequence_no,
        specification_id=row.specification_id,
        physical_net_load=Decimal(row.physical_net_load),
        physical_net_load_unit_code=row.physical_net_load_unit_code,
        total_deduction=Decimal(row.total_deduction),
        quality_adjusted_quantity=Decimal(row.quality_adjusted_quantity),
        recommendation=row.recommendation,
        mandatory_rejection=row.mandatory_rejection,
        warnings=tuple(str(item) for item in (row.warnings or [])),
        calculation_version=row.calculation_version,
        inputs=dict(row.inputs or {}),
        specification_snapshot=dict(row.specification_snapshot or {}),
        calculated_at=row.calculated_at,
        calculated_by_id=row.calculated_by_id,
    )


def deduction_view(row: QualityEvaluationDeduction) -> QualityEvaluationDeductionView:
    return QualityEvaluationDeductionView(
        id=row.id,
        evaluation_id=row.evaluation_id,
        sequence_no=row.sequence_no,
        rule_key=row.rule_key,
        policy_id=row.policy_id,
        policy_code=row.policy_code,
        policy_version=row.policy_version,
        policy_type=row.policy_type,
        parameter_id=row.parameter_id,
        calculation_basis=row.calculation_basis,
        basis_quantity=Decimal(row.basis_quantity),
        unrounded_amount=row.unrounded_amount,
        deduction_amount=Decimal(row.deduction_amount),
        explanation=row.explanation,
        affects=row.affects,
    )


def evaluation_detail_view(
    session: SASession, row: QualityEvaluation
) -> QualityEvaluationDetailView:
    lines = QualityEvaluationDeductionRepository(session).list_for_evaluation(
        row.id, row.organization_id
    )
    return QualityEvaluationDetailView(
        evaluation=evaluation_view(row),
        deduction_lines=tuple(deduction_view(line) for line in lines),
    )


def decision_view(row: QualityDecision) -> QualityDecisionView:
    return QualityDecisionView(
        id=row.id,
        organization_id=row.organization_id,
        branch_id=row.branch_id,
        inspection_id=row.inspection_id,
        evaluation_id=row.evaluation_id,
        weighbridge_ticket_id=row.weighbridge_ticket_id,
        outcome=row.outcome,
        calculated_recommendation=row.calculated_recommendation,
        reason=row.reason,
        is_override=row.is_override,
        override_reason=row.override_reason,
        override_authorized_by_id=row.override_authorized_by_id,
        override_authorized_at=row.override_authorized_at,
        is_authoritative=row.is_authoritative,
        superseded_at=row.superseded_at,
        decided_at=row.decided_at,
        decided_by_id=row.decided_by_id,
    )


def get_inspection(
    session: SASession, inspection_id: uuid.UUID, org_id: uuid.UUID
) -> QualityInspectionView:
    row = QualityInspectionRepository(session).get_in_org(inspection_id, org_id)
    if row is None:
        raise QualityInspectionNotFoundError()
    return inspection_view(row)


def list_inspections(
    session: SASession,
    org_id: uuid.UUID,
    *,
    branch_id: uuid.UUID | None = None,
    supplier_party_id: uuid.UUID | None = None,
    product_id: uuid.UUID | None = None,
    contract_id: uuid.UUID | None = None,
    purchase_order_id: uuid.UUID | None = None,
    gate_entry_id: uuid.UUID | None = None,
    weighbridge_ticket_id: uuid.UUID | None = None,
    inspection_number: str | None = None,
    specification_id: uuid.UUID | None = None,
    status: str | None = None,
    statuses: tuple[str, ...] | None = None,
    decision_outcome: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[QualityInspectionView]:
    if status is not None and status not in INSPECTION_STATUSES:
        raise ProcurementInvalidError("Unknown quality inspection status filter.")
    if statuses is not None and set(statuses) - INSPECTION_STATUSES:
        raise ProcurementInvalidError("Unknown quality inspection status filter.")
    if decision_outcome is not None and decision_outcome not in RECOMMENDATIONS:
        raise ProcurementInvalidError("Unknown quality decision outcome filter.")
    rows = QualityInspectionRepository(session).list_in_org(
        org_id,
        branch_id=branch_id,
        supplier_party_id=supplier_party_id,
        product_id=product_id,
        contract_id=contract_id,
        purchase_order_id=purchase_order_id,
        gate_entry_id=gate_entry_id,
        weighbridge_ticket_id=weighbridge_ticket_id,
        inspection_number=inspection_number,
        specification_id=specification_id,
        status=status,
        statuses=statuses,
        decision_outcome=decision_outcome,
        date_from=date_from,
        date_to=date_to,
        limit=limit,
        offset=offset,
    )
    return [inspection_view(row) for row in rows]


def list_samples(
    session: SASession,
    inspection_id: uuid.UUID,
    org_id: uuid.UUID,
    *,
    limit: int = 50,
    offset: int = 0,
) -> list[QualitySampleView]:
    inspection = QualityInspectionRepository(session).get_in_org(inspection_id, org_id)
    if inspection is None:
        raise QualityInspectionNotFoundError()
    rows = QualitySampleRepository(session).list_for_inspection(
        inspection.id, org_id, limit=limit, offset=offset
    )
    return [sample_view(row) for row in rows]


def get_observation(
    session: SASession,
    inspection_id: uuid.UUID,
    observation_id: uuid.UUID,
    org_id: uuid.UUID,
) -> QualityObservationView:
    inspection = QualityInspectionRepository(session).get_in_org(inspection_id, org_id)
    if inspection is None:
        raise QualityInspectionNotFoundError()
    row = QualityObservationRepository(session).get_in_inspection(
        observation_id, inspection.id, org_id
    )
    if row is None:
        from pyrb.modules.procurement.domain.errors import QualityObservationNotFoundError

        raise QualityObservationNotFoundError()
    parameter = QualityParameterRepository(session).get_in_org(row.parameter_id, org_id)
    if parameter is None:
        raise QualityParameterNotFoundError()
    return observation_view(row, parameter)


def list_observations(
    session: SASession,
    inspection_id: uuid.UUID,
    org_id: uuid.UUID,
    *,
    parameter_id: uuid.UUID | None = None,
    sample_id: uuid.UUID | None = None,
    is_active: bool | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[QualityObservationView]:
    inspection = QualityInspectionRepository(session).get_in_org(inspection_id, org_id)
    if inspection is None:
        raise QualityInspectionNotFoundError()
    rows = QualityObservationRepository(session).list_for_inspection(
        inspection.id,
        org_id,
        parameter_id=parameter_id,
        sample_id=sample_id,
        is_active=is_active,
        limit=limit,
        offset=offset,
    )
    parameter_ids = {row.parameter_id for row in rows}
    parameters = QualityParameterRepository(session).get_by_ids(parameter_ids, org_id)
    return [observation_view(row, parameters[row.parameter_id]) for row in rows]


def get_inspection_detail(
    session: SASession,
    inspection_id: uuid.UUID,
    org_id: uuid.UUID,
    *,
    sample_limit: int = 50,
    observation_limit: int = 50,
    observation_offset: int = 0,
) -> QualityInspectionDetailView:
    inspection = QualityInspectionRepository(session).get_in_org(inspection_id, org_id)
    if inspection is None:
        raise QualityInspectionNotFoundError()
    samples = QualitySampleRepository(session).list_for_inspection(
        inspection.id, org_id, limit=sample_limit, offset=0
    )
    observations = QualityObservationRepository(session).list_for_inspection(
        inspection.id,
        org_id,
        limit=observation_limit,
        offset=observation_offset,
    )
    parameter_ids = {row.parameter_id for row in observations}
    parameters = QualityParameterRepository(session).get_by_ids(parameter_ids, org_id)
    current_evaluation = None
    if inspection.current_evaluation_id is not None:
        evaluation = QualityEvaluationRepository(session).get_in_inspection(
            inspection.current_evaluation_id, inspection.id, org_id
        )
        if evaluation is not None:
            current_evaluation = evaluation_view(evaluation)
    decision = QualityDecisionRepository(session).get_for_inspection(inspection.id, org_id)
    return QualityInspectionDetailView(
        inspection=inspection_view(inspection),
        samples=tuple(sample_view(row) for row in samples),
        observations=tuple(
            observation_view(row, parameters[row.parameter_id]) for row in observations
        ),
        current_evaluation=current_evaluation,
        decision=None if decision is None else decision_view(decision),
    )


def get_current_evaluation(
    session: SASession, inspection_id: uuid.UUID, org_id: uuid.UUID
) -> QualityEvaluationDetailView:
    inspection = QualityInspectionRepository(session).get_in_org(inspection_id, org_id)
    if inspection is None:
        raise QualityInspectionNotFoundError()
    if inspection.current_evaluation_id is None:
        raise QualityEvaluationNotFoundError()
    evaluation = QualityEvaluationRepository(session).get_in_inspection(
        inspection.current_evaluation_id, inspection.id, org_id
    )
    if evaluation is None:
        raise QualityEvaluationNotFoundError()
    return evaluation_detail_view(session, evaluation)


def list_evaluations(
    session: SASession,
    inspection_id: uuid.UUID,
    org_id: uuid.UUID,
    *,
    limit: int = 50,
    offset: int = 0,
) -> list[QualityEvaluationView]:
    inspection = QualityInspectionRepository(session).get_in_org(inspection_id, org_id)
    if inspection is None:
        raise QualityInspectionNotFoundError()
    rows = QualityEvaluationRepository(session).list_for_inspection(
        inspection.id, org_id, limit=limit, offset=offset
    )
    return [evaluation_view(row) for row in rows]


def get_evaluation(
    session: SASession,
    inspection_id: uuid.UUID,
    evaluation_id: uuid.UUID,
    org_id: uuid.UUID,
) -> QualityEvaluationDetailView:
    inspection = QualityInspectionRepository(session).get_in_org(inspection_id, org_id)
    if inspection is None:
        raise QualityInspectionNotFoundError()
    evaluation = QualityEvaluationRepository(session).get_in_inspection(
        evaluation_id, inspection.id, org_id
    )
    if evaluation is None:
        raise QualityEvaluationNotFoundError()
    return evaluation_detail_view(session, evaluation)


def get_decision(
    session: SASession, inspection_id: uuid.UUID, org_id: uuid.UUID
) -> QualityDecisionView:
    inspection = QualityInspectionRepository(session).get_in_org(inspection_id, org_id)
    if inspection is None:
        raise QualityInspectionNotFoundError()
    decision = QualityDecisionRepository(session).get_for_inspection(inspection.id, org_id)
    if decision is None:
        from pyrb.modules.procurement.domain.errors import QualityDecisionNotFoundError

        raise QualityDecisionNotFoundError()
    return decision_view(decision)


def list_operational_inspections(
    session: SASession,
    org_id: uuid.UUID,
    *,
    view: str,
    branch_id: uuid.UUID | None = None,
    supplier_party_id: uuid.UUID | None = None,
    product_id: uuid.UUID | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[QualityInspectionView]:
    if view not in OPERATIONAL_VIEWS:
        raise ProcurementInvalidError("Unknown quality operational view.")
    rows = QualityInspectionRepository(session).list_operational(
        org_id,
        view=view,
        branch_id=branch_id,
        supplier_party_id=supplier_party_id,
        product_id=product_id,
        date_from=date_from,
        date_to=date_to,
        limit=limit,
        offset=offset,
    )
    return [inspection_view(row) for row in rows]


def list_operational_decisions(
    session: SASession,
    org_id: uuid.UUID,
    *,
    branch_id: uuid.UUID | None = None,
    supplier_party_id: uuid.UUID | None = None,
    product_id: uuid.UUID | None = None,
    outcome: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[QualityDecisionView]:
    if outcome is not None and outcome not in RECOMMENDATIONS:
        raise ProcurementInvalidError("Unknown quality decision outcome filter.")
    rows = QualityDecisionRepository(session).list_in_org(
        org_id,
        branch_id=branch_id,
        supplier_party_id=supplier_party_id,
        product_id=product_id,
        outcome=outcome,
        date_from=date_from,
        date_to=date_to,
        limit=limit,
        offset=offset,
    )
    return [decision_view(row) for row in rows]
