"""Quality inspection, observation, evaluation, and decision handlers (P3.3).

Every handler owns one transaction and never commits a partial aggregate. Ticket
eligibility is revalidated under the shared gate -> ticket lock order; the
inspection aggregate is then locked before observation/decision changes.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam import AuthorizationContext, AuthorizationDeniedError
from pyrb.modules.procurement.application import permissions as perms
from pyrb.modules.procurement.application.commands import common, quality_common
from pyrb.modules.procurement.domain.errors import (
    ActiveInspectionConflictError,
    ActiveObservationConflictError,
    ConflictingQualityDecisionError,
    IdempotencyConflictError,
    InvalidTransitionError,
    MissingRequiredObservationError,
    OverrideNotAuthorizedError,
    ProcurementInvalidError,
    ProcurementReferenceInvalidError,
    QualityEvaluationMissingError,
    QualityEvaluationStaleError,
    QualityInspectionFinalizedError,
    QualityInspectionNotFoundError,
    QualityInspectionSupersededError,
    QualityInspectionVoidedError,
    QualityObservationNotFoundError,
    QualitySampleNotFoundError,
    QualitySpecificationNotEligibleError,
)
from pyrb.modules.procurement.domain.quality_rules import (
    INSPECTION_EDITABLE_STATUSES,
    INSPECTION_STATUS_DRAFT,
    INSPECTION_STATUS_EVALUATED,
    INSPECTION_STATUS_FINALIZED,
    INSPECTION_STATUS_PENDING_REVIEW,
    INSPECTION_STATUS_READY,
    INSPECTION_STATUS_SAMPLING,
    INSPECTION_STATUS_SUPERSEDED,
    INSPECTION_STATUS_VOIDED,
    RECOMMENDATION_REVIEW,
    RECOMMENDATIONS,
    assert_inspection_transition,
    validate_percentage,
)
from pyrb.modules.procurement.domain.rules import (
    normalize_optional_text,
    normalize_required_text,
)
from pyrb.modules.procurement.infrastructure.quality_models import (
    QualityDecision,
    QualityEvaluation,
    QualityEvaluationDeduction,
    QualityInspection,
    QualityObservation,
    QualitySample,
)
from pyrb.modules.procurement.infrastructure.quality_repositories import (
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
from pyrb.modules.procurement.infrastructure.repositories import (
    DocumentSequenceRepository,
    IdempotencyRepository,
)
from pyrb.platform.audit.catalogue import (
    PROCUREMENT_QUALITY_DECISION_FINALIZED,
    PROCUREMENT_QUALITY_DECISION_REJECTED,
    PROCUREMENT_QUALITY_EVALUATION_GENERATED,
    PROCUREMENT_QUALITY_INSPECTION_CREATED,
    PROCUREMENT_QUALITY_INSPECTION_SUBMITTED_REVIEW,
    PROCUREMENT_QUALITY_INSPECTION_SUPERSEDED,
    PROCUREMENT_QUALITY_INSPECTION_VOIDED,
    PROCUREMENT_QUALITY_OBSERVATION_CORRECTED,
    PROCUREMENT_QUALITY_OBSERVATION_RECORDED,
    PROCUREMENT_QUALITY_OVERRIDE_AUTHORIZED,
    PROCUREMENT_QUALITY_REINSPECTION_REQUESTED,
    PROCUREMENT_QUALITY_SAMPLE_DESIGNATED,
    PROCUREMENT_QUALITY_SAMPLE_RECORDED,
)
from pyrb.platform.errors import integrity_constraint_name
from pyrb.platform.ids import uuid7

_IDEMPOTENCY_UQ = "uq_procurement_idempotency_key"
_ACTIVE_INSPECTION_INDEX = "uq_quality_inspection_one_active_ticket"
_REINSPECTION_INDEX = "uq_quality_inspection_one_reinspection"
_ACTIVE_OBSERVATION_INDEX = "uq_quality_observation_active_sample_parameter"
_DECISION_INSPECTION_UQ = "uq_quality_decision_inspection"
_DECISION_TICKET_INDEX = "uq_quality_decision_authoritative_ticket"


def _normalized_percentage_text(value: Any) -> str:
    parsed = validate_percentage(value, field="value")
    return format(parsed.normalize(), "f")


def _audit(
    session: SASession,
    context: AuthorizationContext,
    *,
    action: str,
    inspection: QualityInspection,
    metadata: dict[str, Any] | None = None,
) -> None:
    payload: dict[str, Any] = {
        "inspection_number": inspection.inspection_number,
        "status": inspection.status,
        "weighbridge_ticket_id": str(inspection.weighbridge_ticket_id),
        "specification_id": str(inspection.specification_id),
        "branch_id": str(inspection.branch_id),
    }
    if metadata:
        payload.update(metadata)
    quality_common.audit_quality(
        session,
        context,
        action=action,
        org_id=inspection.organization_id,
        branch_id=inspection.branch_id,
        resource_type="procurement_quality_inspection",
        resource_id=inspection.id,
        metadata=payload,
    )


def _load_inspection(
    session: SASession, inspection_id: uuid.UUID, org_id: uuid.UUID
) -> QualityInspection:
    row = QualityInspectionRepository(session).get_in_org(inspection_id, org_id)
    if row is None:
        raise QualityInspectionNotFoundError()
    return row


def _lock_inspection(
    session: SASession, inspection_id: uuid.UUID, org_id: uuid.UUID
) -> QualityInspection:
    row = QualityInspectionRepository(session).get_for_update(inspection_id, org_id)
    if row is None:
        raise QualityInspectionNotFoundError()
    return row


def _assert_editable(inspection: QualityInspection) -> None:
    if inspection.status == INSPECTION_STATUS_FINALIZED:
        raise QualityInspectionFinalizedError()
    if inspection.status == INSPECTION_STATUS_VOIDED:
        raise QualityInspectionVoidedError()
    if inspection.status == INSPECTION_STATUS_SUPERSEDED:
        raise QualityInspectionSupersededError()
    if inspection.status not in INSPECTION_EDITABLE_STATUSES:
        raise InvalidTransitionError("The inspection cannot be modified in its current status.")


def _flush_translated(
    session: SASession,
    *,
    errors: dict[str, Exception],
) -> None:
    """Flush with constraint-name translation so flush failures stay domain errors."""
    try:
        session.flush()
    except IntegrityError as exc:
        session.rollback()
        error = errors.get(integrity_constraint_name(exc))
        if error is not None:
            raise error from exc
        raise


def _refresh_state(session: SASession, inspection: QualityInspection) -> None:
    """Recompute draft/sampling/ready state and invalidate a stale evaluation."""
    if inspection.status in (
        INSPECTION_STATUS_FINALIZED,
        INSPECTION_STATUS_VOIDED,
        INSPECTION_STATUS_SUPERSEDED,
    ):
        return
    if inspection.current_evaluation_id is not None:
        inspection.current_evaluation_id = None
    requirement_repo = QualitySpecificationRequirementRepository(session)
    requirements = requirement_repo.list_for_specification(
        inspection.specification_id, inspection.organization_id
    )
    observations = QualityObservationRepository(session).list_active_for_inspection(
        inspection.id, inspection.organization_id
    )
    if inspection.designated_sample_id is not None:
        observations = [
            row for row in observations if row.sample_id == inspection.designated_sample_id
        ]
    grouped: dict[uuid.UUID, list[QualityObservation]] = {}
    for row in observations:
        grouped.setdefault(row.parameter_id, []).append(row)
    missing: list[str] = []
    conflicts: list[str] = []
    for requirement in requirements:
        rows = grouped.get(requirement.parameter_id, [])
        if not rows and (requirement.required or requirement.deduction_policy_id is not None):
            missing.append(str(requirement.parameter_id))
        elif len(rows) > 1:
            conflicts.append(str(requirement.parameter_id))
    samples = QualitySampleRepository(session).list_for_inspection(
        inspection.id, inspection.organization_id, limit=1
    )
    any_observation = QualityObservationRepository(session).list_for_inspection(
        inspection.id, inspection.organization_id, limit=1
    )
    has_activity = bool(samples or any_observation)
    if missing or conflicts:
        target = INSPECTION_STATUS_SAMPLING if has_activity else INSPECTION_STATUS_DRAFT
    else:
        target = INSPECTION_STATUS_READY
    assert_inspection_transition(inspection.status, target)
    inspection.status = target


def handle_create_inspection(
    session: SASession,
    context: AuthorizationContext,
    *,
    weighbridge_ticket_id: uuid.UUID,
    specification_id: uuid.UUID | None = None,
    inspection_date: date | None = None,
    inspected_at: datetime | None = None,
    inspection_method: str | None = None,
    supplier_party_id: uuid.UUID | None = None,
    product_id: uuid.UUID | None = None,
    product_variant_id: uuid.UUID | None = None,
    idempotency_key: str | None = None,
) -> QualityInspection:
    if not context.has(perms.QUALITY_INSPECTIONS_CREATE):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    key = common.normalize_idempotency_key(idempotency_key)
    inspected = quality_common.validate_inspected_at(inspected_at)
    business_date = quality_common.validate_inspection_date(inspection_date, inspected)
    cleaned_method = quality_common.normalize_optional_method(
        inspection_method, field="inspection_method"
    )
    payload = {
        "weighbridge_ticket_id": str(weighbridge_ticket_id),
        "specification_id": None if specification_id is None else str(specification_id),
        "inspection_date": None if inspection_date is None else business_date.isoformat(),
        "inspected_at": None if inspected_at is None else inspected.isoformat(),
        "inspection_method": cleaned_method,
        "supplier_party_id": None if supplier_party_id is None else str(supplier_party_id),
        "product_id": None if product_id is None else str(product_id),
        "product_variant_id": None if product_variant_id is None else str(product_variant_id),
    }
    digest = common.request_hash(payload)
    existing = common.idempotency_lookup(session, org_id, "quality_inspection.create", key, digest)
    if existing is not None:
        row = QualityInspectionRepository(session).get_in_org(existing.resource_id, org_id)
        if row is not None:
            return row
        raise IdempotencyConflictError()

    ticket, gate = quality_common.lock_quality_ticket(session, context, weighbridge_ticket_id)
    existing = common.idempotency_lookup(session, org_id, "quality_inspection.create", key, digest)
    if existing is not None:
        row = QualityInspectionRepository(session).get_in_org(existing.resource_id, org_id)
        if row is not None:
            return row
        raise IdempotencyConflictError()
    quality_common.assert_ticket_eligible(session, org_id=org_id, ticket=ticket, gate=gate)
    resolved_product, resolved_variant = quality_common.resolve_ticket_product(
        session, org_id=org_id, gate=gate
    )
    if resolved_product is None:
        if product_id is None:
            raise ProcurementReferenceInvalidError(
                "A visit without a product reference requires an explicit product_id."
            )
        common.validate_product(session, org_id, product_id, product_variant_id)
        resolved_product, resolved_variant = product_id, product_variant_id
    else:
        if product_id is not None and product_id != resolved_product:
            raise ProcurementReferenceInvalidError(
                "The supplied product contradicts the visit's commercial references."
            )
        if product_variant_id is not None and product_variant_id != resolved_variant:
            raise ProcurementReferenceInvalidError(
                "The supplied product variant contradicts the visit's references."
            )
    resolved_supplier, resolved_contract, _resolved_po = (
        quality_common.validate_commercial_references(
            session,
            org_id=org_id,
            gate=gate,
            product_id=resolved_product,
            product_variant_id=resolved_variant,
        )
    )
    if supplier_party_id is not None and supplier_party_id != resolved_supplier:
        raise ProcurementReferenceInvalidError(
            "The supplied supplier contradicts the visit's commercial references."
        )
    if supplier_party_id is not None and resolved_supplier is None:
        raise ProcurementReferenceInvalidError(
            "A supplier cannot be invented when the gate entry has none."
        )
    specification = quality_common.resolve_specification(
        session,
        org_id=org_id,
        branch_id=ticket.branch_id,
        product_id=resolved_product,
        contract_id=resolved_contract,
        inspection_date=business_date,
        specification_id=specification_id,
    )
    if QualityInspectionRepository(session).active_for_ticket(ticket.id, org_id) is not None:
        raise ActiveInspectionConflictError()

    period_key = str(datetime.now(UTC).year)
    sequence = DocumentSequenceRepository(session).next_number(
        org_id, "quality_inspection", period_key
    )
    row = QualityInspection(
        id=uuid7(),
        organization_id=org_id,
        branch_id=ticket.branch_id,
        inspection_number=common.document_number("quality_inspection", period_key, sequence),
        gate_entry_id=gate.id,
        weighbridge_ticket_id=ticket.id,
        supplier_party_id=resolved_supplier,
        product_id=resolved_product,
        product_variant_id=resolved_variant,
        contract_id=resolved_contract,
        purchase_order_id=gate.purchase_order_id,
        purchase_order_line_id=gate.purchase_order_line_id,
        specification_id=specification.id,
        status=INSPECTION_STATUS_DRAFT,
        inspection_date=business_date,
        inspected_at=inspected,
        inspection_method=cleaned_method,
        version=0,
        created_by_id=context.user_id,
        updated_by_id=context.user_id,
    )
    QualityInspectionRepository(session).add(row)
    common.idempotency_stage(session, org_id, "quality_inspection.create", key, digest, row.id)
    _audit(
        session,
        context,
        action=PROCUREMENT_QUALITY_INSPECTION_CREATED,
        inspection=row,
        metadata={
            "specification_code": specification.code,
            "specification_version": specification.spec_version,
        },
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        name = integrity_constraint_name(exc)
        if key is not None:
            existing = IdempotencyRepository(session).find(org_id, "quality_inspection.create", key)
            if existing is not None:
                if existing.request_hash != digest:
                    raise IdempotencyConflictError() from exc
                found = QualityInspectionRepository(session).get_in_org(
                    existing.resource_id, org_id
                )
                if found is not None:
                    return found
            if name == _IDEMPOTENCY_UQ:
                raise IdempotencyConflictError() from exc
        if name == _ACTIVE_INSPECTION_INDEX:
            raise ActiveInspectionConflictError() from exc
        raise
    return row


def handle_record_sample(
    session: SASession,
    context: AuthorizationContext,
    *,
    inspection_id: uuid.UUID,
    collected_at: datetime | None = None,
    notes: str | None = None,
    idempotency_key: str | None = None,
) -> QualitySample:
    if not context.has(perms.QUALITY_INSPECTIONS_RECORD):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    key = common.normalize_idempotency_key(idempotency_key)
    collected = quality_common.validate_collected_at(collected_at)
    cleaned_notes = normalize_optional_text(notes, field="notes", max_length=2000)
    payload = {
        "inspection_id": str(inspection_id),
        "collected_at": None if collected_at is None else collected.isoformat(),
        "notes": cleaned_notes,
    }
    digest = common.request_hash(payload)
    existing = common.idempotency_lookup(session, org_id, "quality_sample.record", key, digest)
    if existing is not None:
        found = QualitySampleRepository(session).get_in_inspection(
            existing.resource_id, inspection_id, org_id
        )
        if found is not None:
            return found
        raise IdempotencyConflictError()
    inspection = _lock_inspection(session, inspection_id, org_id)
    _assert_editable(inspection)
    existing = common.idempotency_lookup(session, org_id, "quality_sample.record", key, digest)
    if existing is not None:
        found = QualitySampleRepository(session).get_in_inspection(
            existing.resource_id, inspection_id, org_id
        )
        if found is not None:
            return found
        raise IdempotencyConflictError()
    repo = QualitySampleRepository(session)
    row = QualitySample(
        id=uuid7(),
        organization_id=org_id,
        branch_id=inspection.branch_id,
        inspection_id=inspection.id,
        sequence_no=repo.next_sequence_no(inspection.id, org_id),
        collected_at=collected,
        collected_by_id=context.user_id,
        notes=cleaned_notes,
    )
    repo.add(row)
    _flush_translated(
        session,
        errors={
            "uq_quality_sample_inspection_sequence": ProcurementInvalidError(
                "Sample sequence conflict; reload and retry."
            )
        },
    )
    _refresh_state(session, inspection)
    inspection.updated_by_id = context.user_id
    inspection.version += 1
    _audit(
        session,
        context,
        action=PROCUREMENT_QUALITY_SAMPLE_RECORDED,
        inspection=inspection,
        metadata={"sample_id": str(row.id), "sequence_no": row.sequence_no},
    )
    common.idempotency_stage(session, org_id, "quality_sample.record", key, digest, row.id)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if key is not None and integrity_constraint_name(exc) == _IDEMPOTENCY_UQ:
            existing = IdempotencyRepository(session).find(org_id, "quality_sample.record", key)
            if existing is not None:
                if existing.request_hash != digest:
                    raise IdempotencyConflictError() from exc
                found = QualitySampleRepository(session).get_in_inspection(
                    existing.resource_id, inspection_id, org_id
                )
                if found is not None:
                    return found
            raise IdempotencyConflictError() from exc
        raise
    return row


def handle_designate_sample(
    session: SASession,
    context: AuthorizationContext,
    *,
    inspection_id: uuid.UUID,
    sample_id: uuid.UUID,
    reason: str,
    expected_version: int | None = None,
) -> QualityInspection:
    if not context.has(perms.QUALITY_INSPECTIONS_RECORD):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    inspection = _lock_inspection(session, inspection_id, org_id)
    _assert_editable(inspection)
    common.check_expected_version(inspection.version, expected_version)
    sample = QualitySampleRepository(session).get_in_inspection(sample_id, inspection.id, org_id)
    if sample is None:
        raise QualitySampleNotFoundError()
    cleaned_reason = normalize_required_text(reason, field="reason", max_length=2000)
    inspection.designated_sample_id = sample.id
    inspection.designated_sample_reason = cleaned_reason
    _refresh_state(session, inspection)
    inspection.updated_by_id = context.user_id
    inspection.version += 1
    _audit(
        session,
        context,
        action=PROCUREMENT_QUALITY_SAMPLE_DESIGNATED,
        inspection=inspection,
        metadata={"sample_id": str(sample.id), "reason": cleaned_reason},
    )
    session.commit()
    return inspection


def handle_record_observation(
    session: SASession,
    context: AuthorizationContext,
    *,
    inspection_id: uuid.UUID,
    sample_id: uuid.UUID,
    parameter_id: uuid.UUID,
    value: Any,
    measured_at: datetime | None = None,
    measurement_method: str | None = None,
    idempotency_key: str | None = None,
) -> QualityObservation:
    if not context.has(perms.QUALITY_INSPECTIONS_RECORD):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    key = common.normalize_idempotency_key(idempotency_key)
    measured = quality_common.validate_measured_at(measured_at)
    cleaned_method = quality_common.normalize_optional_method(
        measurement_method, field="measurement_method"
    )
    payload = {
        "inspection_id": str(inspection_id),
        "sample_id": str(sample_id),
        "parameter_id": str(parameter_id),
        "value": _normalized_percentage_text(value),
        "measured_at": None if measured_at is None else measured.isoformat(),
        "measurement_method": cleaned_method,
    }
    digest = common.request_hash(payload)
    existing = common.idempotency_lookup(session, org_id, "quality_observation.record", key, digest)
    if existing is not None:
        found = QualityObservationRepository(session).get_in_inspection(
            existing.resource_id, inspection_id, org_id
        )
        if found is not None:
            return found
        raise IdempotencyConflictError()
    inspection = _lock_inspection(session, inspection_id, org_id)
    _assert_editable(inspection)
    existing = common.idempotency_lookup(session, org_id, "quality_observation.record", key, digest)
    if existing is not None:
        found = QualityObservationRepository(session).get_in_inspection(
            existing.resource_id, inspection_id, org_id
        )
        if found is not None:
            return found
        raise IdempotencyConflictError()
    sample = QualitySampleRepository(session).get_in_inspection(sample_id, inspection.id, org_id)
    if sample is None:
        raise QualitySampleNotFoundError()
    parameter = QualityParameterRepository(session).get_in_org(parameter_id, org_id)
    if parameter is None or not parameter.is_active:
        from pyrb.modules.procurement.domain.errors import QualityParameterNotFoundError

        raise QualityParameterNotFoundError()
    observed = validate_percentage(
        value,
        field="value",
        decimal_places=parameter.decimal_places,
        min_value=Decimal(parameter.min_value),
        max_value=Decimal(parameter.max_value),
    )
    observation_repo = QualityObservationRepository(session)
    if observation_repo.active_for_sample_parameter(sample.id, parameter.id, org_id) is not None:
        raise ActiveObservationConflictError()
    row = QualityObservation(
        id=uuid7(),
        organization_id=org_id,
        branch_id=inspection.branch_id,
        inspection_id=inspection.id,
        sample_id=sample.id,
        parameter_id=parameter.id,
        sequence_no=observation_repo.next_sequence_no(inspection.id, org_id),
        observed_value=observed,
        measurement_method=cleaned_method,
        is_active=True,
        supersedes_observation_id=None,
        correction_reason=None,
        measured_at=measured,
        recorded_by_id=context.user_id,
    )
    observation_repo.add(row)
    _flush_translated(
        session,
        errors={
            _ACTIVE_OBSERVATION_INDEX: ActiveObservationConflictError(),
            "uq_quality_observation_inspection_sequence": ProcurementInvalidError(
                "Observation sequence conflict; reload and retry."
            ),
        },
    )
    _refresh_state(session, inspection)
    inspection.updated_by_id = context.user_id
    inspection.version += 1
    _audit(
        session,
        context,
        action=PROCUREMENT_QUALITY_OBSERVATION_RECORDED,
        inspection=inspection,
        metadata={
            "observation_id": str(row.id),
            "sample_id": str(sample.id),
            "parameter_code": parameter.code,
            "observed_value": format(observed, "f"),
            "sequence_no": row.sequence_no,
        },
    )
    common.idempotency_stage(session, org_id, "quality_observation.record", key, digest, row.id)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        name = integrity_constraint_name(exc)
        if name == _ACTIVE_OBSERVATION_INDEX:
            raise ActiveObservationConflictError() from exc
        if key is not None and name == _IDEMPOTENCY_UQ:
            existing = IdempotencyRepository(session).find(
                org_id, "quality_observation.record", key
            )
            if existing is not None:
                if existing.request_hash != digest:
                    raise IdempotencyConflictError() from exc
                found = QualityObservationRepository(session).get_in_inspection(
                    existing.resource_id, inspection_id, org_id
                )
                if found is not None:
                    return found
            raise IdempotencyConflictError() from exc
        raise
    return row


def handle_correct_observation(
    session: SASession,
    context: AuthorizationContext,
    *,
    inspection_id: uuid.UUID,
    observation_id: uuid.UUID,
    value: Any,
    reason: str,
    measured_at: datetime | None = None,
    measurement_method: str | None = None,
    idempotency_key: str | None = None,
) -> QualityObservation:
    if not context.has(perms.QUALITY_INSPECTIONS_RECORD):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    key = common.normalize_idempotency_key(idempotency_key)
    cleaned_reason = normalize_required_text(reason, field="reason", max_length=2000)
    measured = quality_common.validate_measured_at(measured_at)
    cleaned_method = quality_common.normalize_optional_method(
        measurement_method, field="measurement_method"
    )
    payload = {
        "inspection_id": str(inspection_id),
        "observation_id": str(observation_id),
        "value": _normalized_percentage_text(value),
        "reason": cleaned_reason,
        "measured_at": None if measured_at is None else measured.isoformat(),
        "measurement_method": cleaned_method,
    }
    digest = common.request_hash(payload)
    existing = common.idempotency_lookup(
        session, org_id, "quality_observation.correct", key, digest
    )
    if existing is not None:
        found = QualityObservationRepository(session).get_in_inspection(
            existing.resource_id, inspection_id, org_id
        )
        if found is not None:
            return found
        raise IdempotencyConflictError()
    inspection = _lock_inspection(session, inspection_id, org_id)
    _assert_editable(inspection)
    existing = common.idempotency_lookup(
        session, org_id, "quality_observation.correct", key, digest
    )
    if existing is not None:
        found = QualityObservationRepository(session).get_in_inspection(
            existing.resource_id, inspection_id, org_id
        )
        if found is not None:
            return found
        raise IdempotencyConflictError()
    repo = QualityObservationRepository(session)
    previous = repo.get_in_inspection(observation_id, inspection.id, org_id)
    if previous is None or not previous.is_active:
        raise QualityObservationNotFoundError()
    parameter = QualityParameterRepository(session).get_in_org(previous.parameter_id, org_id)
    if parameter is None:
        from pyrb.modules.procurement.domain.errors import QualityParameterNotFoundError

        raise QualityParameterNotFoundError()
    observed = validate_percentage(
        value,
        field="value",
        decimal_places=parameter.decimal_places,
        min_value=Decimal(parameter.min_value),
        max_value=Decimal(parameter.max_value),
    )
    previous.is_active = False
    _flush_translated(session, errors={})
    row = QualityObservation(
        id=uuid7(),
        organization_id=org_id,
        branch_id=inspection.branch_id,
        inspection_id=inspection.id,
        sample_id=previous.sample_id,
        parameter_id=previous.parameter_id,
        sequence_no=repo.next_sequence_no(inspection.id, org_id),
        observed_value=observed,
        measurement_method=cleaned_method or previous.measurement_method,
        is_active=True,
        supersedes_observation_id=previous.id,
        correction_reason=cleaned_reason,
        measured_at=measured,
        recorded_by_id=context.user_id,
    )
    repo.add(row)
    _flush_translated(
        session,
        errors={
            _ACTIVE_OBSERVATION_INDEX: ActiveObservationConflictError(),
            "uq_quality_observation_inspection_sequence": ProcurementInvalidError(
                "Observation sequence conflict; reload and retry."
            ),
        },
    )
    _refresh_state(session, inspection)
    inspection.updated_by_id = context.user_id
    inspection.version += 1
    _audit(
        session,
        context,
        action=PROCUREMENT_QUALITY_OBSERVATION_CORRECTED,
        inspection=inspection,
        metadata={
            "observation_id": str(row.id),
            "superseded_observation_id": str(previous.id),
            "parameter_code": parameter.code,
            "observed_value": format(observed, "f"),
            "reason": cleaned_reason,
        },
    )
    common.idempotency_stage(session, org_id, "quality_observation.correct", key, digest, row.id)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        name = integrity_constraint_name(exc)
        if name == _ACTIVE_OBSERVATION_INDEX:
            raise ActiveObservationConflictError() from exc
        if key is not None and name == _IDEMPOTENCY_UQ:
            existing = IdempotencyRepository(session).find(
                org_id, "quality_observation.correct", key
            )
            if existing is not None:
                if existing.request_hash != digest:
                    raise IdempotencyConflictError() from exc
                found = QualityObservationRepository(session).get_in_inspection(
                    existing.resource_id, inspection_id, org_id
                )
                if found is not None:
                    return found
            raise IdempotencyConflictError() from exc
        raise
    return row


def _validate_spec_for_evaluation(
    session: SASession,
    inspection: QualityInspection,
    *,
    require_active: bool = True,
) -> Any:
    repo = QualitySpecificationRepository(session)
    specification = (
        repo.get_for_share(inspection.specification_id, inspection.organization_id)
        if require_active
        else repo.get_in_org(inspection.specification_id, inspection.organization_id)
    )
    allowed_statuses = {"active"} if require_active else {"active", "retired"}
    if specification is None or specification.status not in allowed_statuses:
        raise QualitySpecificationNotEligibleError()
    if inspection.product_id is None:
        raise ProcurementReferenceInvalidError(
            "A quality evaluation requires a resolved product reference."
        )
    quality_common.validate_specification_scope(
        specification,
        branch_id=inspection.branch_id,
        product_id=inspection.product_id,
        contract_id=inspection.contract_id,
        inspection_date=inspection.inspection_date,
        require_active=False,
    )
    return specification


def handle_evaluate(
    session: SASession,
    context: AuthorizationContext,
    *,
    inspection_id: uuid.UUID,
    packaging_quantity: int | None = None,
    expected_version: int | None = None,
    idempotency_key: str | None = None,
) -> QualityEvaluation:
    if not context.has(perms.QUALITY_INSPECTIONS_EVALUATE):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    key = common.normalize_idempotency_key(idempotency_key)
    digest = common.request_hash(
        {
            "inspection_id": str(inspection_id),
            "packaging_quantity": packaging_quantity,
            "expected_version": expected_version,
        }
    )
    existing = common.idempotency_lookup(
        session, org_id, "quality_evaluation.generate", key, digest
    )
    if existing is not None:
        found = QualityEvaluationRepository(session).get_in_org(existing.resource_id, org_id)
        if found is not None:
            return found
        raise IdempotencyConflictError()
    inspection = _load_inspection(session, inspection_id, org_id)
    ticket, gate = quality_common.lock_quality_ticket(
        session, context, inspection.weighbridge_ticket_id
    )
    inspection = _lock_inspection(session, inspection_id, org_id)
    existing = common.idempotency_lookup(
        session, org_id, "quality_evaluation.generate", key, digest
    )
    if existing is not None:
        found = QualityEvaluationRepository(session).get_in_org(existing.resource_id, org_id)
        if found is not None:
            return found
        raise IdempotencyConflictError()
    common.check_expected_version(inspection.version, expected_version)
    if inspection.status == INSPECTION_STATUS_VOIDED:
        raise QualityInspectionVoidedError()
    if inspection.status == INSPECTION_STATUS_SUPERSEDED:
        raise QualityInspectionSupersededError()
    if inspection.status == INSPECTION_STATUS_FINALIZED:
        raise QualityInspectionFinalizedError()
    if inspection.status != INSPECTION_STATUS_READY:
        requirement_repo = QualitySpecificationRequirementRepository(session)
        requirements = requirement_repo.list_for_specification(inspection.specification_id, org_id)
        rules, parameters, _policies = quality_common.build_requirement_rules(
            session,
            org_id=org_id,
            requirements=requirements,
            inspection_date=inspection.inspection_date,
        )
        _selected, missing, conflicts = quality_common.collect_observations(
            session,
            inspection=inspection,
            requirements=rules,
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
        raise InvalidTransitionError("The inspection is not ready for evaluation.")
    quality_common.assert_ticket_eligible(session, org_id=org_id, ticket=ticket, gate=gate)
    specification = _validate_spec_for_evaluation(session, inspection)
    result, spec_snapshot, inputs, _policy_snapshot, _extras = quality_common.prepare_evaluation(
        session,
        inspection=inspection,
        ticket=ticket,
        specification=specification,
        packaging_quantity=packaging_quantity,
    )
    evaluation = QualityEvaluation(
        id=uuid7(),
        organization_id=org_id,
        branch_id=inspection.branch_id,
        inspection_id=inspection.id,
        sequence_no=QualityEvaluationRepository(session).next_sequence_no(inspection.id, org_id),
        specification_id=specification.id,
        physical_net_load=result.physical_net_load,
        physical_net_load_unit_code="KG",
        total_deduction=result.total_deduction,
        quality_adjusted_quantity=result.quality_adjusted_quantity,
        recommendation=result.recommendation,
        mandatory_rejection=result.mandatory_rejection,
        warnings=list(result.warnings),
        calculation_version=result.calculation_version,
        inputs=inputs,
        specification_snapshot=spec_snapshot,
        calculated_by_id=context.user_id,
    )
    evaluation_repo = QualityEvaluationRepository(session)
    evaluation_repo.add(evaluation)
    line_repo = QualityEvaluationDeductionRepository(session)
    for line in result.deduction_lines:
        line_repo.add(
            QualityEvaluationDeduction(
                id=uuid7(),
                organization_id=org_id,
                evaluation_id=evaluation.id,
                sequence_no=line.sequence_no,
                rule_key=line.rule_key,
                policy_id=uuid.UUID(line.policy.id),
                policy_code=line.policy.code,
                policy_version=line.policy.version,
                policy_type=line.policy.policy_type,
                parameter_id=None if line.parameter_id is None else uuid.UUID(line.parameter_id),
                calculation_basis=line.calculation_basis,
                basis_quantity=line.basis_quantity,
                unrounded_amount=format(line.unrounded_amount, "f"),
                deduction_amount=line.deduction_amount,
                explanation=line.explanation,
                affects=line.affects,
            )
        )
    _flush_translated(
        session,
        errors={
            "uq_quality_evaluation_inspection_sequence": QualityEvaluationStaleError(),
            "uq_quality_evaluation_deduction_sequence": QualityEvaluationStaleError(),
            "uq_quality_evaluation_deduction_rule": QualityEvaluationStaleError(),
        },
    )
    inspection.current_evaluation_id = evaluation.id
    inspection.status = (
        INSPECTION_STATUS_PENDING_REVIEW
        if result.recommendation == RECOMMENDATION_REVIEW
        else INSPECTION_STATUS_EVALUATED
    )
    inspection.updated_by_id = context.user_id
    inspection.version += 1
    _audit(
        session,
        context,
        action=PROCUREMENT_QUALITY_EVALUATION_GENERATED,
        inspection=inspection,
        metadata={
            "evaluation_id": str(evaluation.id),
            "recommendation": result.recommendation,
            "physical_net_load": format(result.physical_net_load, "f"),
            "total_deduction": format(result.total_deduction, "f"),
            "quality_adjusted_quantity": format(result.quality_adjusted_quantity, "f"),
            "mandatory_rejection": result.mandatory_rejection,
            "warning_count": len(result.warnings),
        },
    )
    common.idempotency_stage(
        session, org_id, "quality_evaluation.generate", key, digest, evaluation.id
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if key is not None and integrity_constraint_name(exc) == _IDEMPOTENCY_UQ:
            existing = IdempotencyRepository(session).find(
                org_id, "quality_evaluation.generate", key
            )
            if existing is not None:
                if existing.request_hash != digest:
                    raise IdempotencyConflictError() from exc
                found = QualityEvaluationRepository(session).get_in_org(
                    existing.resource_id, org_id
                )
                if found is not None:
                    return found
            raise IdempotencyConflictError() from exc
        raise
    return evaluation


def handle_submit_review(
    session: SASession,
    context: AuthorizationContext,
    *,
    inspection_id: uuid.UUID,
    expected_version: int | None = None,
    idempotency_key: str | None = None,
) -> QualityInspection:
    if not context.has(perms.QUALITY_INSPECTIONS_EVALUATE):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    key = common.normalize_idempotency_key(idempotency_key)
    digest = common.request_hash(
        {"inspection_id": str(inspection_id), "expected_version": expected_version}
    )
    existing = common.idempotency_lookup(
        session, org_id, "quality_inspection.submit_review", key, digest
    )
    if existing is not None:
        found = QualityInspectionRepository(session).get_in_org(existing.resource_id, org_id)
        if found is not None:
            return found
        raise IdempotencyConflictError()
    inspection = _lock_inspection(session, inspection_id, org_id)
    common.check_expected_version(inspection.version, expected_version)
    if inspection.status == INSPECTION_STATUS_PENDING_REVIEW:
        return inspection
    if inspection.status in (
        INSPECTION_STATUS_FINALIZED,
        INSPECTION_STATUS_VOIDED,
        INSPECTION_STATUS_SUPERSEDED,
    ):
        _assert_editable(inspection)
    if inspection.status != INSPECTION_STATUS_EVALUATED:
        raise InvalidTransitionError("Submit for review requires an evaluated inspection.")
    assert_inspection_transition(inspection.status, INSPECTION_STATUS_PENDING_REVIEW)
    inspection.status = INSPECTION_STATUS_PENDING_REVIEW
    inspection.updated_by_id = context.user_id
    inspection.version += 1
    _audit(
        session,
        context,
        action=PROCUREMENT_QUALITY_INSPECTION_SUBMITTED_REVIEW,
        inspection=inspection,
    )
    common.idempotency_stage(
        session, org_id, "quality_inspection.submit_review", key, digest, inspection.id
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if key is not None and integrity_constraint_name(exc) == _IDEMPOTENCY_UQ:
            existing = IdempotencyRepository(session).find(
                org_id, "quality_inspection.submit_review", key
            )
            if existing is not None:
                if existing.request_hash != digest:
                    raise IdempotencyConflictError() from exc
                found = QualityInspectionRepository(session).get_in_org(
                    existing.resource_id, org_id
                )
                if found is not None:
                    return found
            raise IdempotencyConflictError() from exc
        raise
    return inspection


def _verify_current_evaluation(
    session: SASession,
    *,
    inspection: QualityInspection,
    ticket: Any,
    specification: Any,
) -> tuple[QualityEvaluation, Any]:
    if inspection.current_evaluation_id is None:
        raise QualityEvaluationMissingError()
    evaluation = QualityEvaluationRepository(session).get_in_inspection(
        inspection.current_evaluation_id, inspection.id, inspection.organization_id
    )
    if evaluation is None:
        raise QualityEvaluationMissingError()
    packaging_quantity = None
    inputs = evaluation.inputs if isinstance(evaluation.inputs, dict) else {}
    raw_packaging = inputs.get("packaging_quantity")
    if raw_packaging is not None:
        if not isinstance(raw_packaging, int) or isinstance(raw_packaging, bool):
            raise QualityEvaluationStaleError()
        packaging_quantity = raw_packaging
    result, _snapshot, current_inputs, _policy, _extras = quality_common.prepare_evaluation(
        session,
        inspection=inspection,
        ticket=ticket,
        specification=specification,
        packaging_quantity=packaging_quantity,
        require_active_documents=False,
    )
    stored_lines = QualityEvaluationDeductionRepository(session).list_for_evaluation(
        evaluation.id, inspection.organization_id
    )
    if (
        Decimal(evaluation.physical_net_load) != result.physical_net_load
        or Decimal(evaluation.total_deduction) != result.total_deduction
        or Decimal(evaluation.quality_adjusted_quantity) != result.quality_adjusted_quantity
        or evaluation.recommendation != result.recommendation
        or bool(evaluation.mandatory_rejection) != result.mandatory_rejection
        or len(stored_lines) != len(result.deduction_lines)
    ):
        raise QualityEvaluationStaleError()
    for stored, current in zip(stored_lines, result.deduction_lines, strict=True):
        if (
            stored.rule_key != current.rule_key
            or Decimal(stored.deduction_amount) != current.deduction_amount
            or stored.sequence_no != current.sequence_no
        ):
            raise QualityEvaluationStaleError()
    if current_inputs != inputs:
        raise QualityEvaluationStaleError()
    return evaluation, result


def handle_finalize_decision(
    session: SASession,
    context: AuthorizationContext,
    *,
    inspection_id: uuid.UUID,
    outcome: str,
    reason: str | None = None,
    override_reason: str | None = None,
    expected_version: int | None = None,
    idempotency_key: str | None = None,
) -> QualityDecision:
    if not context.has(perms.QUALITY_INSPECTIONS_FINALIZE):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    key = common.normalize_idempotency_key(idempotency_key)
    cleaned_reason = (
        normalize_required_text(reason, field="reason", max_length=2000) if reason else None
    )
    cleaned_override = (
        normalize_required_text(override_reason, field="override_reason", max_length=2000)
        if override_reason
        else None
    )
    digest = common.request_hash(
        {
            "inspection_id": str(inspection_id),
            "outcome": outcome,
            "reason": cleaned_reason,
            "override_reason": cleaned_override,
            "expected_version": expected_version,
        }
    )
    existing = common.idempotency_lookup(session, org_id, "quality_decision.finalize", key, digest)
    if existing is not None:
        found = QualityDecisionRepository(session).get_in_org(existing.resource_id, org_id)
        if found is not None:
            return found
        raise IdempotencyConflictError()
    inspection = _load_inspection(session, inspection_id, org_id)
    ticket, gate = quality_common.lock_quality_ticket(
        session, context, inspection.weighbridge_ticket_id
    )
    inspection = _lock_inspection(session, inspection_id, org_id)
    existing = common.idempotency_lookup(session, org_id, "quality_decision.finalize", key, digest)
    if existing is not None:
        found = QualityDecisionRepository(session).get_in_org(existing.resource_id, org_id)
        if found is not None:
            return found
        raise IdempotencyConflictError()
    common.check_expected_version(inspection.version, expected_version)
    if inspection.status == INSPECTION_STATUS_FINALIZED:
        raise QualityInspectionFinalizedError()
    if inspection.status == INSPECTION_STATUS_VOIDED:
        raise QualityInspectionVoidedError()
    if inspection.status == INSPECTION_STATUS_SUPERSEDED:
        raise QualityInspectionSupersededError()
    if inspection.status not in (
        INSPECTION_STATUS_EVALUATED,
        INSPECTION_STATUS_PENDING_REVIEW,
    ):
        raise InvalidTransitionError("The inspection has no decision-ready evaluation.")
    quality_common.assert_ticket_eligible(session, org_id=org_id, ticket=ticket, gate=gate)
    specification = _validate_spec_for_evaluation(session, inspection, require_active=False)
    evaluation, result = _verify_current_evaluation(
        session, inspection=inspection, ticket=ticket, specification=specification
    )
    if outcome not in RECOMMENDATIONS:
        raise ProcurementInvalidError("Unsupported quality decision outcome.")
    recommendation = result.recommendation
    need_override = outcome != recommendation or (
        outcome in ("accepted", "conditionally_accepted") and result.mandatory_rejection
    )
    conditional = outcome == "conditionally_accepted"
    approval_required = need_override or conditional
    if approval_required:
        if not context.has(perms.QUALITY_INSPECTIONS_OVERRIDE):
            raise AuthorizationDeniedError()
        if cleaned_reason is None and cleaned_override is None:
            raise OverrideNotAuthorizedError()
    if outcome in ("rejected", "requires_review") and cleaned_reason is None:
        raise ProcurementInvalidError(
            "A rejection or review decision requires a documented reason."
        )
    is_override = need_override
    effective_override_reason = cleaned_override or (cleaned_reason if is_override else None)
    now = datetime.now(UTC)
    decision = QualityDecision(
        id=uuid7(),
        organization_id=org_id,
        branch_id=inspection.branch_id,
        inspection_id=inspection.id,
        evaluation_id=evaluation.id,
        weighbridge_ticket_id=ticket.id,
        outcome=outcome,
        calculated_recommendation=recommendation,
        reason=cleaned_reason,
        is_override=is_override,
        override_reason=effective_override_reason,
        override_authorized_by_id=context.user_id if approval_required else None,
        override_authorized_at=now if approval_required else None,
        is_authoritative=True,
        superseded_at=None,
        decided_at=now,
        decided_by_id=context.user_id,
    )
    QualityDecisionRepository(session).add(decision)
    inspection.status = INSPECTION_STATUS_FINALIZED
    inspection.finalized_at = now
    inspection.finalized_by_id = context.user_id
    inspection.updated_by_id = context.user_id
    inspection.version += 1
    _audit(
        session,
        context,
        action=PROCUREMENT_QUALITY_DECISION_FINALIZED,
        inspection=inspection,
        metadata={
            "decision_id": str(decision.id),
            "evaluation_id": str(evaluation.id),
            "outcome": outcome,
            "calculated_recommendation": recommendation,
            "is_override": is_override,
        },
    )
    if outcome == "rejected":
        _audit(
            session,
            context,
            action=PROCUREMENT_QUALITY_DECISION_REJECTED,
            inspection=inspection,
            metadata={"decision_id": str(decision.id), "reason": cleaned_reason},
        )
    if approval_required:
        _audit(
            session,
            context,
            action=PROCUREMENT_QUALITY_OVERRIDE_AUTHORIZED,
            inspection=inspection,
            metadata={
                "decision_id": str(decision.id),
                "outcome": outcome,
                "calculated_recommendation": recommendation,
                "conditional_acceptance": conditional,
                "override_reason": effective_override_reason,
            },
        )
    common.idempotency_stage(session, org_id, "quality_decision.finalize", key, digest, decision.id)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        name = integrity_constraint_name(exc)
        if key is not None:
            existing = IdempotencyRepository(session).find(org_id, "quality_decision.finalize", key)
            if existing is not None:
                if existing.request_hash != digest:
                    raise IdempotencyConflictError() from exc
                found = QualityDecisionRepository(session).get_in_org(existing.resource_id, org_id)
                if found is not None:
                    return found
            if name == _IDEMPOTENCY_UQ:
                raise IdempotencyConflictError() from exc
        if name in (_DECISION_INSPECTION_UQ, _DECISION_TICKET_INDEX):
            raise ConflictingQualityDecisionError() from exc
        raise
    return decision


def handle_reinspect(
    session: SASession,
    context: AuthorizationContext,
    *,
    inspection_id: uuid.UUID,
    reason: str,
    specification_id: uuid.UUID | None = None,
    idempotency_key: str | None = None,
) -> QualityInspection:
    if not context.has(perms.QUALITY_INSPECTIONS_REINSPECT):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    key = common.normalize_idempotency_key(idempotency_key)
    cleaned_reason = normalize_required_text(reason, field="reason", max_length=2000)
    digest = common.request_hash(
        {
            "inspection_id": str(inspection_id),
            "reason": cleaned_reason,
            "specification_id": None if specification_id is None else str(specification_id),
        }
    )
    existing = common.idempotency_lookup(
        session, org_id, "quality_reinspection.create", key, digest
    )
    if existing is not None:
        found = QualityInspectionRepository(session).get_in_org(existing.resource_id, org_id)
        if found is not None:
            return found
        raise IdempotencyConflictError()
    original = _load_inspection(session, inspection_id, org_id)
    ticket, gate = quality_common.lock_quality_ticket(
        session, context, original.weighbridge_ticket_id
    )
    original = _lock_inspection(session, inspection_id, org_id)
    existing = common.idempotency_lookup(
        session, org_id, "quality_reinspection.create", key, digest
    )
    if existing is not None:
        found = QualityInspectionRepository(session).get_in_org(existing.resource_id, org_id)
        if found is not None:
            return found
        raise IdempotencyConflictError()
    if original.status == INSPECTION_STATUS_VOIDED:
        raise QualityInspectionVoidedError()
    if original.status == INSPECTION_STATUS_SUPERSEDED:
        raise QualityInspectionSupersededError()
    if original.status not in (
        INSPECTION_STATUS_EVALUATED,
        INSPECTION_STATUS_PENDING_REVIEW,
        INSPECTION_STATUS_FINALIZED,
    ):
        raise InvalidTransitionError(
            "A reinspection can only be requested for an evaluated, pending-review, "
            "or finalized inspection."
        )
    quality_common.assert_ticket_eligible(session, org_id=org_id, ticket=ticket, gate=gate)
    replacement_specification_id = original.specification_id
    replacement_inspection_date = original.inspection_date
    if specification_id is not None:
        if original.product_id is None:
            raise ProcurementReferenceInvalidError(
                "A quality evaluation requires a resolved product reference."
            )
        replacement_inspection_date = quality_common.validate_inspection_date(
            None, datetime.now(UTC)
        )
        specification = quality_common.resolve_specification(
            session,
            org_id=org_id,
            branch_id=original.branch_id,
            product_id=original.product_id,
            contract_id=original.contract_id,
            inspection_date=replacement_inspection_date,
            specification_id=specification_id,
        )
        replacement_specification_id = specification.id
    period_key = str(datetime.now(UTC).year)
    sequence = DocumentSequenceRepository(session).next_number(
        org_id, "quality_inspection", period_key
    )
    replacement = QualityInspection(
        id=uuid7(),
        organization_id=org_id,
        branch_id=original.branch_id,
        inspection_number=common.document_number("quality_inspection", period_key, sequence),
        gate_entry_id=original.gate_entry_id,
        weighbridge_ticket_id=original.weighbridge_ticket_id,
        supplier_party_id=original.supplier_party_id,
        product_id=original.product_id,
        product_variant_id=original.product_variant_id,
        contract_id=original.contract_id,
        purchase_order_id=original.purchase_order_id,
        purchase_order_line_id=original.purchase_order_line_id,
        specification_id=replacement_specification_id,
        status=INSPECTION_STATUS_DRAFT,
        inspection_date=replacement_inspection_date,
        inspected_at=datetime.now(UTC),
        inspection_method=original.inspection_method,
        reinspects_inspection_id=original.id,
        reinspection_reason=cleaned_reason,
        version=0,
        created_by_id=context.user_id,
        updated_by_id=context.user_id,
    )
    QualityInspectionRepository(session).add(replacement)
    _flush_translated(
        session,
        errors={
            _ACTIVE_INSPECTION_INDEX: ActiveInspectionConflictError(),
            _REINSPECTION_INDEX: ActiveInspectionConflictError(),
        },
    )
    original.status = INSPECTION_STATUS_SUPERSEDED
    original.superseded_by_inspection_id = replacement.id
    original.superseded_at = datetime.now(UTC)
    original.updated_by_id = context.user_id
    original.version += 1
    previous_decision = QualityDecisionRepository(session).get_for_update(original.id, org_id)
    if previous_decision is not None and previous_decision.is_authoritative:
        previous_decision.is_authoritative = False
        previous_decision.superseded_at = datetime.now(UTC)
    _audit(
        session,
        context,
        action=PROCUREMENT_QUALITY_REINSPECTION_REQUESTED,
        inspection=replacement,
        metadata={
            "original_inspection_id": str(original.id),
            "reason": cleaned_reason,
        },
    )
    _audit(
        session,
        context,
        action=PROCUREMENT_QUALITY_INSPECTION_SUPERSEDED,
        inspection=original,
        metadata={"superseded_by_inspection_id": str(replacement.id)},
    )
    common.idempotency_stage(
        session, org_id, "quality_reinspection.create", key, digest, replacement.id
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        name = integrity_constraint_name(exc)
        if key is not None and name == _IDEMPOTENCY_UQ:
            existing = IdempotencyRepository(session).find(
                org_id, "quality_reinspection.create", key
            )
            if existing is not None:
                if existing.request_hash != digest:
                    raise IdempotencyConflictError() from exc
                found = QualityInspectionRepository(session).get_in_org(
                    existing.resource_id, org_id
                )
                if found is not None:
                    return found
            raise IdempotencyConflictError() from exc
        if name in (_ACTIVE_INSPECTION_INDEX, _REINSPECTION_INDEX):
            raise ActiveInspectionConflictError() from exc
        raise
    return replacement


def handle_void_inspection(
    session: SASession,
    context: AuthorizationContext,
    *,
    inspection_id: uuid.UUID,
    reason: str,
    idempotency_key: str | None = None,
) -> QualityInspection:
    if not context.has(perms.QUALITY_INSPECTIONS_VOID):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    key = common.normalize_idempotency_key(idempotency_key)
    cleaned_reason = normalize_required_text(reason, field="reason", max_length=2000)
    digest = common.request_hash({"inspection_id": str(inspection_id), "reason": cleaned_reason})
    existing = common.idempotency_lookup(session, org_id, "quality_inspection.void", key, digest)
    if existing is not None:
        found = QualityInspectionRepository(session).get_in_org(existing.resource_id, org_id)
        if found is not None:
            return found
        raise IdempotencyConflictError()
    inspection = _lock_inspection(session, inspection_id, org_id)
    existing = common.idempotency_lookup(session, org_id, "quality_inspection.void", key, digest)
    if existing is not None:
        found = QualityInspectionRepository(session).get_in_org(existing.resource_id, org_id)
        if found is not None:
            return found
        raise IdempotencyConflictError()
    if inspection.status == INSPECTION_STATUS_VOIDED:
        return inspection
    if inspection.status == INSPECTION_STATUS_SUPERSEDED:
        raise QualityInspectionSupersededError()
    now = datetime.now(UTC)
    inspection.status = INSPECTION_STATUS_VOIDED
    inspection.voided_at = now
    inspection.voided_by_id = context.user_id
    inspection.void_reason = cleaned_reason
    inspection.updated_by_id = context.user_id
    inspection.version += 1
    decision = QualityDecisionRepository(session).get_for_update(inspection.id, org_id)
    if decision is not None and decision.is_authoritative:
        decision.is_authoritative = False
        decision.superseded_at = now
    _audit(
        session,
        context,
        action=PROCUREMENT_QUALITY_INSPECTION_VOIDED,
        inspection=inspection,
        metadata={"reason": cleaned_reason},
    )
    common.idempotency_stage(session, org_id, "quality_inspection.void", key, digest, inspection.id)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if key is not None and integrity_constraint_name(exc) == _IDEMPOTENCY_UQ:
            existing = IdempotencyRepository(session).find(org_id, "quality_inspection.void", key)
            if existing is not None:
                if existing.request_hash != digest:
                    raise IdempotencyConflictError() from exc
                found = QualityInspectionRepository(session).get_in_org(
                    existing.resource_id, org_id
                )
                if found is not None:
                    return found
            raise IdempotencyConflictError() from exc
        raise
    return inspection
