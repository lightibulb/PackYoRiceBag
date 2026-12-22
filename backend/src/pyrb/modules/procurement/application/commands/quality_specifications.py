"""Quality parameter, specification, and deduction-policy command handlers (P3.3).

One handler = one transaction. Draft documents are editable; approved/active/
retired versions are immutable through ordinary operations, and changes require
a new version. Deleting a referenced specification is never available.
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
    DeductionPolicyInUseError,
    DeductionPolicyInvalidError,
    DeductionPolicyNotEligibleError,
    DeductionPolicyNotFoundError,
    DuplicateDeductionError,
    DuplicateDeductionPolicyError,
    DuplicateQualityParameterError,
    DuplicateQualitySpecificationError,
    ProcurementReferenceInvalidError,
    QualityDocumentNotDraftError,
    QualityParameterInUseError,
    QualityParameterInvalidError,
    QualityParameterNotFoundError,
    QualitySpecificationInvalidError,
    QualitySpecificationNotFoundError,
)
from pyrb.modules.procurement.domain.quality_rules import (
    AFFECTS_TYPES,
    BASIS_TYPES,
    DOCUMENT_STATUS_ACTIVE,
    DOCUMENT_STATUS_APPROVED,
    DOCUMENT_STATUS_DRAFT,
    DOCUMENT_STATUS_RETIRED,
    POLICY_PACKAGING_TARE,
    POLICY_TYPES,
    assert_document_transition,
    normalize_quality_code,
    validate_effective_dates,
    validate_percentage,
    validate_percentage_range,
    validate_policy_definition,
    validate_positive_mass,
    validate_requirement_thresholds,
)
from pyrb.modules.procurement.domain.rules import (
    normalize_optional_text,
    normalize_required_text,
)
from pyrb.modules.procurement.infrastructure.models import Contract
from pyrb.modules.procurement.infrastructure.quality_models import (
    DeductionPolicy,
    QualityParameter,
    QualitySpecification,
    QualitySpecificationRequirement,
)
from pyrb.modules.procurement.infrastructure.quality_repositories import (
    DeductionPolicyRepository,
    QualityParameterRepository,
    QualitySpecificationRepository,
    QualitySpecificationRequirementRepository,
)
from pyrb.modules.procurement.infrastructure.repositories import ContractRepository
from pyrb.platform.audit.catalogue import (
    PROCUREMENT_QUALITY_DEDUCTION_POLICY_ACTIVATED,
    PROCUREMENT_QUALITY_DEDUCTION_POLICY_APPROVED,
    PROCUREMENT_QUALITY_DEDUCTION_POLICY_CREATED,
    PROCUREMENT_QUALITY_DEDUCTION_POLICY_RETIRED,
    PROCUREMENT_QUALITY_DEDUCTION_POLICY_REVISED,
    PROCUREMENT_QUALITY_PARAMETER_CREATED,
    PROCUREMENT_QUALITY_PARAMETER_UPDATED,
    PROCUREMENT_QUALITY_SPECIFICATION_ACTIVATED,
    PROCUREMENT_QUALITY_SPECIFICATION_APPROVED,
    PROCUREMENT_QUALITY_SPECIFICATION_CREATED,
    PROCUREMENT_QUALITY_SPECIFICATION_RETIRED,
    PROCUREMENT_QUALITY_SPECIFICATION_REVISED,
)
from pyrb.platform.errors import integrity_constraint_name
from pyrb.platform.ids import uuid7

_SPEC_UQ = "uq_quality_specification_org_code_version"
_POLICY_UQ = "uq_deduction_policy_org_code_version"
_PARAMETER_UQ = "uq_quality_parameter_org_code"


def _audit(
    session: SASession,
    context: AuthorizationContext,
    *,
    action: str,
    resource_type: str,
    resource_id: uuid.UUID,
    branch_id: uuid.UUID | None,
    metadata: dict[str, Any],
) -> None:
    quality_common.audit_quality(
        session,
        context,
        action=action,
        org_id=context.org_id,
        branch_id=branch_id,
        resource_type=resource_type,
        resource_id=resource_id,
        metadata=metadata,
    )


def _optional_text(value: Any, field: str, max_length: int) -> str | None:
    return normalize_optional_text(value, field=field, max_length=max_length)


# --- Quality parameters -----------------------------------------------------


def handle_create_parameter(
    session: SASession,
    context: AuthorizationContext,
    *,
    code: str,
    name: str,
    description: str | None = None,
    min_value: Any = "0",
    max_value: Any = "100",
    decimal_places: int = 6,
    measurement_method: str | None = None,
) -> QualityParameter:
    if not context.has(perms.QUALITY_SPECIFICATIONS_MANAGE):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    cleaned_code = normalize_quality_code(code, field="code")
    cleaned_name = normalize_required_text(name, field="name", max_length=255)
    cleaned_description = _optional_text(description, "description", 2000)
    cleaned_method = _optional_text(measurement_method, "measurement_method", 64)
    minimum = validate_percentage(min_value, field="min_value")
    maximum = validate_percentage(max_value, field="max_value")
    if not isinstance(decimal_places, int) or isinstance(decimal_places, bool):
        raise QualityParameterInvalidError("decimal_places must be an integer.")
    validate_percentage_range(
        min_value=minimum,
        max_value=maximum,
        decimal_places=decimal_places,
        field_prefix="parameter",
    )
    row = QualityParameter(
        id=uuid7(),
        organization_id=org_id,
        code=cleaned_code,
        name=cleaned_name,
        description=cleaned_description,
        value_kind="percentage",
        min_value=minimum,
        max_value=maximum,
        decimal_places=decimal_places,
        measurement_method=cleaned_method,
        is_active=True,
        created_by_id=context.user_id,
        updated_by_id=context.user_id,
    )
    QualityParameterRepository(session).add(row)
    _audit(
        session,
        context,
        action=PROCUREMENT_QUALITY_PARAMETER_CREATED,
        resource_type="procurement_quality_parameter",
        resource_id=row.id,
        branch_id=None,
        metadata={"code": row.code, "name": row.name, "decimal_places": row.decimal_places},
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if integrity_constraint_name(exc) == _PARAMETER_UQ:
            raise DuplicateQualityParameterError() from exc
        raise
    return row


def handle_update_parameter(
    session: SASession,
    context: AuthorizationContext,
    *,
    parameter_id: uuid.UUID,
    changes: dict[str, Any],
) -> QualityParameter:
    if not context.has(perms.QUALITY_SPECIFICATIONS_MANAGE):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    row = QualityParameterRepository(session).get_for_update(parameter_id, org_id)
    if row is None:
        raise QualityParameterNotFoundError()
    allowed = {"name", "description", "measurement_method", "is_active"}
    if set(changes) - allowed:
        raise QualityParameterInvalidError("Only descriptive fields and is_active are editable.")
    if "name" in changes:
        row.name = normalize_required_text(changes["name"], field="name", max_length=255)
    if "description" in changes:
        row.description = _optional_text(changes["description"], "description", 2000)
    if "measurement_method" in changes:
        row.measurement_method = _optional_text(
            changes["measurement_method"], "measurement_method", 64
        )
    if "is_active" in changes:
        if not isinstance(changes["is_active"], bool):
            raise QualityParameterInvalidError("is_active must be a boolean.")
        if (
            changes["is_active"] is False
            and row.is_active
            and QualityParameterRepository(session).referenced_by_nonretired_specification(
                row.id, org_id
            )
        ):
            raise QualityParameterInUseError()
        row.is_active = changes["is_active"]
    row.updated_by_id = context.user_id
    _audit(
        session,
        context,
        action=PROCUREMENT_QUALITY_PARAMETER_UPDATED,
        resource_type="procurement_quality_parameter",
        resource_id=row.id,
        branch_id=None,
        metadata={"code": row.code, "is_active": row.is_active},
    )
    session.commit()
    return row


# --- Deduction policies -----------------------------------------------------


def _parse_reference(raw: Any) -> Decimal | None:
    if raw is None:
        return None
    return validate_percentage(raw, field="reference_value")


def _parse_optional_mass(raw: Any, field: str) -> Decimal | None:
    if raw is None:
        return None
    return validate_positive_mass(raw, field=field)


def _validate_policy_fields(
    *,
    policy_type: str,
    parameter_id: uuid.UUID | None,
    reference_value: Decimal | None,
    calculation_basis: str,
    fixed_mass_kg: Decimal | None,
    tare_per_package_kg: Decimal | None,
    rounding_scale: int,
    affects: str,
) -> None:
    if policy_type not in POLICY_TYPES:
        raise DeductionPolicyInvalidError("Unsupported policy type.")
    if calculation_basis not in BASIS_TYPES:
        raise DeductionPolicyInvalidError("Unsupported calculation basis.")
    if affects not in AFFECTS_TYPES:
        raise DeductionPolicyInvalidError("Unsupported policy effect.")
    validate_policy_definition(
        policy_type=policy_type,
        parameter_id=parameter_id,
        reference_value=reference_value,
        calculation_basis=calculation_basis,
        fixed_mass_kg=fixed_mass_kg,
        tare_per_package_kg=tare_per_package_kg,
        rounding_scale=rounding_scale,
        affects=affects,
    )


def _validate_policy_parameter(
    session: SASession,
    org_id: uuid.UUID,
    parameter_id: uuid.UUID | None,
    *,
    require_active: bool = True,
) -> QualityParameter | None:
    if parameter_id is None:
        return None
    parameter = QualityParameterRepository(session).get_in_org(parameter_id, org_id)
    if parameter is None or (require_active and not parameter.is_active):
        raise QualityParameterNotFoundError()
    return parameter


def handle_create_policy(
    session: SASession,
    context: AuthorizationContext,
    *,
    code: str,
    policy_type: str,
    calculation_basis: str,
    effective_from: date,
    effective_to: date | None = None,
    branch_id: uuid.UUID | None = None,
    parameter_id: uuid.UUID | None = None,
    reference_value: Any = None,
    fixed_mass_kg: Any = None,
    tare_per_package_kg: Any = None,
    rounding_scale: int = 12,
    affects: str = "commercial_quantity",
    description: str | None = None,
) -> DeductionPolicy:
    if not context.has(perms.QUALITY_SPECIFICATIONS_MANAGE):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    quality_common.validate_optional_branch(session, org_id, branch_id)
    cleaned_code = normalize_quality_code(code, field="code")
    _validate_policy_parameter(session, org_id, parameter_id)
    reference = _parse_reference(reference_value)
    fixed = _parse_optional_mass(fixed_mass_kg, "fixed_mass_kg")
    tare = _parse_optional_mass(tare_per_package_kg, "tare_per_package_kg")
    _validate_policy_fields(
        policy_type=policy_type,
        parameter_id=parameter_id,
        reference_value=reference,
        calculation_basis=calculation_basis,
        fixed_mass_kg=fixed,
        tare_per_package_kg=tare,
        rounding_scale=rounding_scale,
        affects=affects,
    )
    validate_effective_dates(effective_from, effective_to)
    if DeductionPolicyRepository(session).get_by_code_version(cleaned_code, 1, org_id) is not None:
        raise DuplicateDeductionPolicyError()
    row = DeductionPolicy(
        id=uuid7(),
        organization_id=org_id,
        branch_id=branch_id,
        code=cleaned_code,
        policy_version=1,
        description=_optional_text(description, "description", 2000),
        policy_type=policy_type,
        parameter_id=parameter_id,
        reference_value=reference,
        calculation_basis=calculation_basis,
        fixed_mass_kg=fixed,
        tare_per_package_kg=tare,
        rounding_scale=rounding_scale,
        rounding_mode="half_even",
        affects=affects,
        effective_from=effective_from,
        effective_to=effective_to,
        status=DOCUMENT_STATUS_DRAFT,
        version=0,
        created_by_id=context.user_id,
        updated_by_id=context.user_id,
    )
    DeductionPolicyRepository(session).add(row)
    _audit(
        session,
        context,
        action=PROCUREMENT_QUALITY_DEDUCTION_POLICY_CREATED,
        resource_type="procurement_quality_deduction_policy",
        resource_id=row.id,
        branch_id=row.branch_id,
        metadata={
            "code": row.code,
            "policy_version": row.policy_version,
            "policy_type": row.policy_type,
            "branch_id": None if row.branch_id is None else str(row.branch_id),
        },
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if integrity_constraint_name(exc) == _POLICY_UQ:
            raise DuplicateDeductionPolicyError() from exc
        raise
    return row


def handle_update_policy(
    session: SASession,
    context: AuthorizationContext,
    *,
    policy_id: uuid.UUID,
    changes: dict[str, Any],
    expected_version: int | None = None,
) -> DeductionPolicy:
    if not context.has(perms.QUALITY_SPECIFICATIONS_MANAGE):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    row = DeductionPolicyRepository(session).get_for_update(policy_id, org_id)
    if row is None:
        raise DeductionPolicyNotFoundError()
    if row.status != DOCUMENT_STATUS_DRAFT:
        raise QualityDocumentNotDraftError()
    common.check_expected_version(row.version, expected_version)
    allowed = {
        "branch_id",
        "description",
        "policy_type",
        "parameter_id",
        "reference_value",
        "calculation_basis",
        "fixed_mass_kg",
        "tare_per_package_kg",
        "rounding_scale",
        "affects",
        "effective_from",
        "effective_to",
    }
    if set(changes) - allowed:
        raise DeductionPolicyInvalidError("Only policy definition fields are editable.")
    branch_id = changes.get("branch_id", row.branch_id)
    quality_common.validate_optional_branch(session, org_id, branch_id)
    policy_type = changes.get("policy_type", row.policy_type)
    parameter_id = changes.get("parameter_id", row.parameter_id)
    _validate_policy_parameter(session, org_id, parameter_id)
    reference = _parse_reference(changes.get("reference_value", row.reference_value))
    fixed = _parse_optional_mass(changes.get("fixed_mass_kg", row.fixed_mass_kg), "fixed_mass_kg")
    tare = _parse_optional_mass(
        changes.get("tare_per_package_kg", row.tare_per_package_kg),
        "tare_per_package_kg",
    )
    rounding_scale = changes.get("rounding_scale", row.rounding_scale)
    if not isinstance(rounding_scale, int) or isinstance(rounding_scale, bool):
        raise DeductionPolicyInvalidError("rounding_scale must be an integer.")
    affects = changes.get("affects", row.affects)
    calculation_basis = changes.get("calculation_basis", row.calculation_basis)
    effective_from = changes.get("effective_from", row.effective_from)
    effective_to = changes.get("effective_to", row.effective_to)
    _validate_policy_fields(
        policy_type=policy_type,
        parameter_id=parameter_id,
        reference_value=reference,
        calculation_basis=calculation_basis,
        fixed_mass_kg=fixed,
        tare_per_package_kg=tare,
        rounding_scale=rounding_scale,
        affects=affects,
    )
    validate_effective_dates(effective_from, effective_to)
    row.branch_id = branch_id
    row.description = _optional_text(
        changes.get("description", row.description), "description", 2000
    )
    row.policy_type = policy_type
    row.parameter_id = parameter_id
    row.reference_value = reference
    row.calculation_basis = calculation_basis
    row.fixed_mass_kg = fixed
    row.tare_per_package_kg = tare
    row.rounding_scale = rounding_scale
    row.affects = affects
    row.effective_from = effective_from
    row.effective_to = effective_to
    row.updated_by_id = context.user_id
    row.version += 1
    _audit(
        session,
        context,
        action=PROCUREMENT_QUALITY_DEDUCTION_POLICY_REVISED,
        resource_type="procurement_quality_deduction_policy",
        resource_id=row.id,
        branch_id=row.branch_id,
        metadata={"code": row.code, "policy_version": row.policy_version},
    )
    session.commit()
    return row


def handle_new_policy_version(
    session: SASession,
    context: AuthorizationContext,
    *,
    policy_id: uuid.UUID,
) -> DeductionPolicy:
    if not context.has(perms.QUALITY_SPECIFICATIONS_MANAGE):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    source = DeductionPolicyRepository(session).get_in_org(policy_id, org_id)
    if source is None:
        raise DeductionPolicyNotFoundError()
    repo = DeductionPolicyRepository(session)
    next_version = repo.next_version_for_code(source.code, org_id)
    row = DeductionPolicy(
        id=uuid7(),
        organization_id=org_id,
        branch_id=source.branch_id,
        code=source.code,
        policy_version=next_version,
        description=source.description,
        policy_type=source.policy_type,
        parameter_id=source.parameter_id,
        reference_value=source.reference_value,
        calculation_basis=source.calculation_basis,
        fixed_mass_kg=source.fixed_mass_kg,
        tare_per_package_kg=source.tare_per_package_kg,
        rounding_scale=source.rounding_scale,
        rounding_mode=source.rounding_mode,
        affects=source.affects,
        effective_from=source.effective_from,
        effective_to=source.effective_to,
        status=DOCUMENT_STATUS_DRAFT,
        version=0,
        created_by_id=context.user_id,
        updated_by_id=context.user_id,
    )
    repo.add(row)
    _audit(
        session,
        context,
        action=PROCUREMENT_QUALITY_DEDUCTION_POLICY_CREATED,
        resource_type="procurement_quality_deduction_policy",
        resource_id=row.id,
        branch_id=row.branch_id,
        metadata={
            "code": row.code,
            "policy_version": row.policy_version,
            "from_policy_id": str(source.id),
        },
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if integrity_constraint_name(exc) == _POLICY_UQ:
            raise DuplicateDeductionPolicyError() from exc
        raise
    return row


def handle_transition_policy(
    session: SASession,
    context: AuthorizationContext,
    *,
    policy_id: uuid.UUID,
    target: str,
    reason: str | None = None,
    expected_version: int | None = None,
) -> DeductionPolicy:
    if not context.has(perms.QUALITY_SPECIFICATIONS_APPROVE):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    row = DeductionPolicyRepository(session).get_for_update(policy_id, org_id)
    if row is None:
        raise DeductionPolicyNotFoundError()
    assert_document_transition(row.status, target)
    common.check_expected_version(row.version, expected_version)
    now = datetime.now(UTC)
    if target == DOCUMENT_STATUS_APPROVED:
        _validate_policy_fields(
            policy_type=row.policy_type,
            parameter_id=row.parameter_id,
            reference_value=None if row.reference_value is None else Decimal(row.reference_value),
            calculation_basis=row.calculation_basis,
            fixed_mass_kg=None if row.fixed_mass_kg is None else Decimal(row.fixed_mass_kg),
            tare_per_package_kg=None
            if row.tare_per_package_kg is None
            else Decimal(row.tare_per_package_kg),
            rounding_scale=row.rounding_scale,
            affects=row.affects,
        )
        row.status = DOCUMENT_STATUS_APPROVED
        row.approved_at = now
        row.approved_by_id = context.user_id
        action = PROCUREMENT_QUALITY_DEDUCTION_POLICY_APPROVED
    elif target == DOCUMENT_STATUS_ACTIVE:
        row.status = DOCUMENT_STATUS_ACTIVE
        row.activated_at = now
        row.activated_by_id = context.user_id
        action = PROCUREMENT_QUALITY_DEDUCTION_POLICY_ACTIVATED
    elif target == DOCUMENT_STATUS_RETIRED:
        cleaned_reason = normalize_required_text(reason, field="reason", max_length=2000)
        if DeductionPolicyRepository(session).referenced_by_nonretired_specification(
            row.id, org_id
        ):
            raise DeductionPolicyInUseError()
        row.status = DOCUMENT_STATUS_RETIRED
        row.retired_at = now
        row.retired_by_id = context.user_id
        row.retire_reason = cleaned_reason
        action = PROCUREMENT_QUALITY_DEDUCTION_POLICY_RETIRED
    else:
        raise DeductionPolicyInvalidError("Unsupported policy transition.")
    row.updated_by_id = context.user_id
    row.version += 1
    metadata = {
        "code": row.code,
        "policy_version": row.policy_version,
        "status": row.status,
    }
    if target == DOCUMENT_STATUS_RETIRED:
        metadata["reason"] = cleaned_reason
    _audit(
        session,
        context,
        action=action,
        resource_type="procurement_quality_deduction_policy",
        resource_id=row.id,
        branch_id=row.branch_id,
        metadata=metadata,
    )
    session.commit()
    return row


# --- Quality specifications -------------------------------------------------


def _load_contract(
    session: SASession,
    org_id: uuid.UUID,
    contract_id: uuid.UUID | None,
) -> Contract | None:
    if contract_id is None:
        return None
    contract = ContractRepository(session).get_in_org(contract_id, org_id)
    if contract is None:
        raise ProcurementReferenceInvalidError("Contract reference is invalid.")
    return contract


def _validate_spec_product(
    session: SASession,
    org_id: uuid.UUID,
    product_id: uuid.UUID | None,
) -> None:
    if product_id is not None:
        common.validate_product(session, org_id, product_id, None)


def _validate_policy_for_spec(
    session: SASession,
    *,
    org_id: uuid.UUID,
    policy_id: uuid.UUID | None,
    parameter_id: uuid.UUID | None,
    branch_id: uuid.UUID | None,
    packaging: bool,
) -> DeductionPolicy | None:
    if policy_id is None:
        return None
    policy = DeductionPolicyRepository(session).get_in_org(policy_id, org_id)
    if policy is None:
        raise DeductionPolicyNotFoundError()
    if policy.status == DOCUMENT_STATUS_RETIRED:
        raise DeductionPolicyNotEligibleError()
    if policy.branch_id is not None and policy.branch_id != branch_id:
        raise DeductionPolicyNotEligibleError(
            "The deduction policy branch does not match the specification branch."
        )
    if packaging:
        if policy.policy_type != POLICY_PACKAGING_TARE:
            raise DeductionPolicyNotEligibleError("The packaging policy type is invalid.")
    else:
        if policy.policy_type == POLICY_PACKAGING_TARE:
            raise DeductionPolicyInvalidError(
                "A packaging policy is attached to the specification, not a requirement."
            )
        if policy.parameter_id != parameter_id:
            raise DeductionPolicyNotEligibleError(
                "The deduction policy parameter does not match the requirement."
            )
    return policy


def _parse_requirement_input(
    data: dict[str, Any],
) -> dict[str, Any]:
    parameter_id = data.get("parameter_id")
    if not isinstance(parameter_id, uuid.UUID):
        raise QualitySpecificationInvalidError("parameter_id is required.")
    reference_value = (
        None
        if data.get("reference_value") is None
        else validate_percentage(data["reference_value"], field="reference_value")
    )
    min_acceptable = (
        None
        if data.get("min_acceptable") is None
        else validate_percentage(data["min_acceptable"], field="min_acceptable")
    )
    max_acceptable = (
        None
        if data.get("max_acceptable") is None
        else validate_percentage(data["max_acceptable"], field="max_acceptable")
    )
    warning_threshold = (
        None
        if data.get("warning_threshold") is None
        else validate_percentage(data["warning_threshold"], field="warning_threshold")
    )
    rejection_threshold = (
        None
        if data.get("rejection_threshold") is None
        else validate_percentage(data["rejection_threshold"], field="rejection_threshold")
    )
    validate_requirement_thresholds(
        reference_value=reference_value,
        min_acceptable=min_acceptable,
        max_acceptable=max_acceptable,
        warning_threshold=warning_threshold,
        rejection_threshold=rejection_threshold,
    )
    required = data.get("required", True)
    if not isinstance(required, bool):
        raise QualitySpecificationInvalidError("required must be a boolean.")
    deduction_policy_id = data.get("deduction_policy_id")
    if deduction_policy_id is not None and not isinstance(deduction_policy_id, uuid.UUID):
        raise QualitySpecificationInvalidError("deduction_policy_id is invalid.")
    return {
        "parameter_id": parameter_id,
        "reference_value": reference_value,
        "min_acceptable": min_acceptable,
        "max_acceptable": max_acceptable,
        "warning_threshold": warning_threshold,
        "rejection_threshold": rejection_threshold,
        "required": required,
        "deduction_policy_id": deduction_policy_id,
    }


def _validate_requirement_set(
    session: SASession,
    *,
    org_id: uuid.UUID,
    branch_id: uuid.UUID | None,
    requirements: list[dict[str, Any]],
    packaging_policy_id: uuid.UUID | None,
) -> list[DeductionPolicy | None]:
    parameter_ids: set[uuid.UUID] = set()
    policy_ids: set[uuid.UUID] = set()
    policies: list[DeductionPolicy | None] = []
    for data in requirements:
        parameter_id = data["parameter_id"]
        if parameter_id in parameter_ids:
            raise QualitySpecificationInvalidError(
                "A specification may require a parameter only once."
            )
        parameter_ids.add(parameter_id)
        parameter = _validate_policy_parameter(session, org_id, parameter_id)
        if parameter is None:
            raise QualityParameterNotFoundError()
        policy = _validate_policy_for_spec(
            session,
            org_id=org_id,
            policy_id=data["deduction_policy_id"],
            parameter_id=parameter_id,
            branch_id=branch_id,
            packaging=False,
        )
        if policy is not None:
            if policy.id in policy_ids:
                raise DuplicateDeductionError()
            policy_ids.add(policy.id)
            if (
                policy.reference_value is not None
                and data["reference_value"] is not None
                and Decimal(policy.reference_value) != data["reference_value"]
            ):
                raise QualitySpecificationInvalidError(
                    "Requirement reference_value must match the deduction policy."
                )
        policies.append(policy)
    packaging_policy = _validate_policy_for_spec(
        session,
        org_id=org_id,
        policy_id=packaging_policy_id,
        parameter_id=None,
        branch_id=branch_id,
        packaging=True,
    )
    if packaging_policy is not None and packaging_policy.id in policy_ids:
        raise DuplicateDeductionError()
    return [*policies, packaging_policy]


def _apply_spec_header(
    session: SASession,
    org_id: uuid.UUID,
    row: QualitySpecification,
    *,
    branch_id: uuid.UUID | None,
    description: str | None,
    contract_id: uuid.UUID | None,
    product_id: uuid.UUID | None,
    effective_from: date,
    effective_to: date | None,
    packaging_policy_id: uuid.UUID | None,
) -> None:
    quality_common.validate_optional_branch(session, org_id, branch_id)
    contract = _load_contract(session, org_id, contract_id)
    if contract is not None:
        if branch_id is not None and contract.branch_id != branch_id:
            raise ProcurementReferenceInvalidError(
                "The specification branch must match the contract branch."
            )
        if branch_id is None:
            branch_id = contract.branch_id
    _validate_spec_product(session, org_id, product_id)
    validate_effective_dates(effective_from, effective_to)
    _validate_policy_for_spec(
        session,
        org_id=org_id,
        policy_id=packaging_policy_id,
        parameter_id=None,
        branch_id=branch_id,
        packaging=True,
    )
    row.branch_id = branch_id
    row.description = description
    row.contract_id = contract_id
    row.product_id = product_id
    row.effective_from = effective_from
    row.effective_to = effective_to
    row.packaging_policy_id = packaging_policy_id


def handle_create_specification(
    session: SASession,
    context: AuthorizationContext,
    *,
    code: str,
    effective_from: date,
    effective_to: date | None = None,
    branch_id: uuid.UUID | None = None,
    description: str | None = None,
    contract_id: uuid.UUID | None = None,
    product_id: uuid.UUID | None = None,
    packaging_policy_id: uuid.UUID | None = None,
    requirements: list[dict[str, Any]] | None = None,
) -> QualitySpecification:
    if not context.has(perms.QUALITY_SPECIFICATIONS_MANAGE):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    cleaned_code = normalize_quality_code(code, field="code")
    if (
        QualitySpecificationRepository(session).get_by_code_version(cleaned_code, 1, org_id)
        is not None
    ):
        raise DuplicateQualitySpecificationError()
    row = QualitySpecification(
        id=uuid7(),
        organization_id=org_id,
        branch_id=branch_id,
        code=cleaned_code,
        spec_version=1,
        description=_optional_text(description, "description", 2000),
        contract_id=contract_id,
        product_id=product_id,
        packaging_policy_id=packaging_policy_id,
        effective_from=effective_from,
        effective_to=effective_to,
        status=DOCUMENT_STATUS_DRAFT,
        version=0,
        created_by_id=context.user_id,
        updated_by_id=context.user_id,
    )
    _apply_spec_header(
        session,
        org_id,
        row,
        branch_id=branch_id,
        description=row.description,
        contract_id=contract_id,
        product_id=product_id,
        effective_from=effective_from,
        effective_to=effective_to,
        packaging_policy_id=packaging_policy_id,
    )
    parsed = [_parse_requirement_input(item) for item in (requirements or [])]
    _validate_requirement_set(
        session,
        org_id=org_id,
        branch_id=row.branch_id,
        requirements=parsed,
        packaging_policy_id=row.packaging_policy_id,
    )
    repo = QualitySpecificationRepository(session)
    repo.add(row)
    requirement_repo = QualitySpecificationRequirementRepository(session)
    for sequence, data in enumerate(parsed, start=1):
        requirement_repo.add(
            QualitySpecificationRequirement(
                id=uuid7(),
                organization_id=org_id,
                specification_id=row.id,
                sequence_no=sequence,
                parameter_id=data["parameter_id"],
                reference_value=data["reference_value"],
                min_acceptable=data["min_acceptable"],
                max_acceptable=data["max_acceptable"],
                warning_threshold=data["warning_threshold"],
                rejection_threshold=data["rejection_threshold"],
                required=data["required"],
                deduction_policy_id=data["deduction_policy_id"],
                created_by_id=context.user_id,
                updated_by_id=context.user_id,
            )
        )
    _audit(
        session,
        context,
        action=PROCUREMENT_QUALITY_SPECIFICATION_CREATED,
        resource_type="procurement_quality_specification",
        resource_id=row.id,
        branch_id=row.branch_id,
        metadata={
            "code": row.code,
            "spec_version": row.spec_version,
            "requirement_count": len(parsed),
        },
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if integrity_constraint_name(exc) == _SPEC_UQ:
            raise DuplicateQualitySpecificationError() from exc
        raise
    return row


def handle_update_specification(
    session: SASession,
    context: AuthorizationContext,
    *,
    specification_id: uuid.UUID,
    changes: dict[str, Any],
    expected_version: int | None = None,
) -> QualitySpecification:
    if not context.has(perms.QUALITY_SPECIFICATIONS_MANAGE):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    row = QualitySpecificationRepository(session).get_for_update(specification_id, org_id)
    if row is None:
        raise QualitySpecificationNotFoundError()
    if row.status != DOCUMENT_STATUS_DRAFT:
        raise QualityDocumentNotDraftError()
    common.check_expected_version(row.version, expected_version)
    allowed = {
        "branch_id",
        "description",
        "contract_id",
        "product_id",
        "effective_from",
        "effective_to",
        "packaging_policy_id",
    }
    if set(changes) - allowed:
        raise QualitySpecificationInvalidError(
            "Only draft specification header fields are editable."
        )
    _apply_spec_header(
        session,
        org_id,
        row,
        branch_id=changes.get("branch_id", row.branch_id),
        description=_optional_text(
            changes.get("description", row.description), "description", 2000
        ),
        contract_id=changes.get("contract_id", row.contract_id),
        product_id=changes.get("product_id", row.product_id),
        effective_from=changes.get("effective_from", row.effective_from),
        effective_to=changes.get("effective_to", row.effective_to),
        packaging_policy_id=changes.get("packaging_policy_id", row.packaging_policy_id),
    )
    existing = QualitySpecificationRequirementRepository(session).list_for_specification(
        row.id, org_id
    )
    _validate_requirement_set(
        session,
        org_id=org_id,
        branch_id=row.branch_id,
        requirements=[
            {
                "parameter_id": requirement.parameter_id,
                "reference_value": None
                if requirement.reference_value is None
                else Decimal(requirement.reference_value),
                "min_acceptable": None
                if requirement.min_acceptable is None
                else Decimal(requirement.min_acceptable),
                "max_acceptable": None
                if requirement.max_acceptable is None
                else Decimal(requirement.max_acceptable),
                "warning_threshold": None
                if requirement.warning_threshold is None
                else Decimal(requirement.warning_threshold),
                "rejection_threshold": None
                if requirement.rejection_threshold is None
                else Decimal(requirement.rejection_threshold),
                "required": requirement.required,
                "deduction_policy_id": requirement.deduction_policy_id,
            }
            for requirement in existing
        ],
        packaging_policy_id=row.packaging_policy_id,
    )
    row.updated_by_id = context.user_id
    row.version += 1
    _audit(
        session,
        context,
        action=PROCUREMENT_QUALITY_SPECIFICATION_REVISED,
        resource_type="procurement_quality_specification",
        resource_id=row.id,
        branch_id=row.branch_id,
        metadata={"code": row.code, "spec_version": row.spec_version},
    )
    session.commit()
    return row


def handle_add_requirement(
    session: SASession,
    context: AuthorizationContext,
    *,
    specification_id: uuid.UUID,
    data: dict[str, Any],
    expected_version: int | None = None,
) -> QualitySpecificationRequirement:
    if not context.has(perms.QUALITY_SPECIFICATIONS_MANAGE):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    spec = QualitySpecificationRepository(session).get_for_update(specification_id, org_id)
    if spec is None:
        raise QualitySpecificationNotFoundError()
    if spec.status != DOCUMENT_STATUS_DRAFT:
        raise QualityDocumentNotDraftError()
    common.check_expected_version(spec.version, expected_version)
    parsed = _parse_requirement_input(data)
    existing = QualitySpecificationRequirementRepository(session).list_for_specification(
        spec.id, org_id
    )
    payloads = [
        {
            "parameter_id": requirement.parameter_id,
            "reference_value": None
            if requirement.reference_value is None
            else Decimal(requirement.reference_value),
            "min_acceptable": None
            if requirement.min_acceptable is None
            else Decimal(requirement.min_acceptable),
            "max_acceptable": None
            if requirement.max_acceptable is None
            else Decimal(requirement.max_acceptable),
            "warning_threshold": None
            if requirement.warning_threshold is None
            else Decimal(requirement.warning_threshold),
            "rejection_threshold": None
            if requirement.rejection_threshold is None
            else Decimal(requirement.rejection_threshold),
            "required": requirement.required,
            "deduction_policy_id": requirement.deduction_policy_id,
        }
        for requirement in existing
    ]
    payloads.append(parsed)
    _validate_requirement_set(
        session,
        org_id=org_id,
        branch_id=spec.branch_id,
        requirements=payloads,
        packaging_policy_id=spec.packaging_policy_id,
    )
    repo = QualitySpecificationRequirementRepository(session)
    row = QualitySpecificationRequirement(
        id=uuid7(),
        organization_id=org_id,
        specification_id=spec.id,
        sequence_no=repo.next_sequence_no(spec.id, org_id),
        parameter_id=parsed["parameter_id"],
        reference_value=parsed["reference_value"],
        min_acceptable=parsed["min_acceptable"],
        max_acceptable=parsed["max_acceptable"],
        warning_threshold=parsed["warning_threshold"],
        rejection_threshold=parsed["rejection_threshold"],
        required=parsed["required"],
        deduction_policy_id=parsed["deduction_policy_id"],
        created_by_id=context.user_id,
        updated_by_id=context.user_id,
    )
    repo.add(row)
    spec.updated_by_id = context.user_id
    spec.version += 1
    _audit(
        session,
        context,
        action=PROCUREMENT_QUALITY_SPECIFICATION_REVISED,
        resource_type="procurement_quality_specification",
        resource_id=spec.id,
        branch_id=spec.branch_id,
        metadata={"code": spec.code, "spec_version": spec.spec_version, "added_requirement": True},
    )
    session.commit()
    return row


def handle_update_requirement(
    session: SASession,
    context: AuthorizationContext,
    *,
    specification_id: uuid.UUID,
    requirement_id: uuid.UUID,
    changes: dict[str, Any],
    expected_version: int | None = None,
) -> QualitySpecificationRequirement:
    if not context.has(perms.QUALITY_SPECIFICATIONS_MANAGE):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    spec = QualitySpecificationRepository(session).get_for_update(specification_id, org_id)
    if spec is None:
        raise QualitySpecificationNotFoundError()
    if spec.status != DOCUMENT_STATUS_DRAFT:
        raise QualityDocumentNotDraftError()
    common.check_expected_version(spec.version, expected_version)
    repo = QualitySpecificationRequirementRepository(session)
    row = repo.get_in_specification(requirement_id, spec.id, org_id)
    if row is None:
        raise QualitySpecificationInvalidError("Requirement not found on this specification.")
    payload = {
        "parameter_id": changes.get("parameter_id", row.parameter_id),
        "reference_value": changes.get("reference_value", row.reference_value),
        "min_acceptable": changes.get("min_acceptable", row.min_acceptable),
        "max_acceptable": changes.get("max_acceptable", row.max_acceptable),
        "warning_threshold": changes.get("warning_threshold", row.warning_threshold),
        "rejection_threshold": changes.get("rejection_threshold", row.rejection_threshold),
        "required": changes.get("required", row.required),
        "deduction_policy_id": changes.get("deduction_policy_id", row.deduction_policy_id),
    }
    parsed = _parse_requirement_input(payload)
    existing = repo.list_for_specification(spec.id, org_id)
    validation_payloads = [
        {
            "parameter_id": other.parameter_id,
            "reference_value": None
            if other.reference_value is None
            else Decimal(other.reference_value),
            "min_acceptable": None
            if other.min_acceptable is None
            else Decimal(other.min_acceptable),
            "max_acceptable": None
            if other.max_acceptable is None
            else Decimal(other.max_acceptable),
            "warning_threshold": None
            if other.warning_threshold is None
            else Decimal(other.warning_threshold),
            "rejection_threshold": None
            if other.rejection_threshold is None
            else Decimal(other.rejection_threshold),
            "required": other.required,
            "deduction_policy_id": other.deduction_policy_id,
        }
        for other in existing
        if other.id != row.id
    ]
    validation_payloads.append(parsed)
    _validate_requirement_set(
        session,
        org_id=org_id,
        branch_id=spec.branch_id,
        requirements=validation_payloads,
        packaging_policy_id=spec.packaging_policy_id,
    )
    row.parameter_id = parsed["parameter_id"]
    row.reference_value = parsed["reference_value"]
    row.min_acceptable = parsed["min_acceptable"]
    row.max_acceptable = parsed["max_acceptable"]
    row.warning_threshold = parsed["warning_threshold"]
    row.rejection_threshold = parsed["rejection_threshold"]
    row.required = parsed["required"]
    row.deduction_policy_id = parsed["deduction_policy_id"]
    row.updated_by_id = context.user_id
    spec.updated_by_id = context.user_id
    spec.version += 1
    _audit(
        session,
        context,
        action=PROCUREMENT_QUALITY_SPECIFICATION_REVISED,
        resource_type="procurement_quality_specification",
        resource_id=spec.id,
        branch_id=spec.branch_id,
        metadata={"code": spec.code, "spec_version": spec.spec_version},
    )
    session.commit()
    return row


def handle_delete_requirement(
    session: SASession,
    context: AuthorizationContext,
    *,
    specification_id: uuid.UUID,
    requirement_id: uuid.UUID,
    expected_version: int | None = None,
) -> None:
    if not context.has(perms.QUALITY_SPECIFICATIONS_MANAGE):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    spec = QualitySpecificationRepository(session).get_for_update(specification_id, org_id)
    if spec is None:
        raise QualitySpecificationNotFoundError()
    if spec.status != DOCUMENT_STATUS_DRAFT:
        raise QualityDocumentNotDraftError()
    common.check_expected_version(spec.version, expected_version)
    repo = QualitySpecificationRequirementRepository(session)
    row = repo.get_in_specification(requirement_id, spec.id, org_id)
    if row is None:
        raise QualitySpecificationInvalidError("Requirement not found on this specification.")
    repo.delete(row)
    spec.updated_by_id = context.user_id
    spec.version += 1
    _audit(
        session,
        context,
        action=PROCUREMENT_QUALITY_SPECIFICATION_REVISED,
        resource_type="procurement_quality_specification",
        resource_id=spec.id,
        branch_id=spec.branch_id,
        metadata={"code": spec.code, "spec_version": spec.spec_version},
    )
    session.commit()


def handle_new_specification_version(
    session: SASession,
    context: AuthorizationContext,
    *,
    specification_id: uuid.UUID,
) -> QualitySpecification:
    if not context.has(perms.QUALITY_SPECIFICATIONS_MANAGE):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    source = QualitySpecificationRepository(session).get_in_org(specification_id, org_id)
    if source is None:
        raise QualitySpecificationNotFoundError()
    repo = QualitySpecificationRepository(session)
    row = QualitySpecification(
        id=uuid7(),
        organization_id=org_id,
        branch_id=source.branch_id,
        code=source.code,
        spec_version=repo.next_version_for_code(source.code, org_id),
        description=source.description,
        contract_id=source.contract_id,
        product_id=source.product_id,
        packaging_policy_id=source.packaging_policy_id,
        effective_from=source.effective_from,
        effective_to=source.effective_to,
        status=DOCUMENT_STATUS_DRAFT,
        version=0,
        created_by_id=context.user_id,
        updated_by_id=context.user_id,
    )
    repo.add(row)
    requirement_repo = QualitySpecificationRequirementRepository(session)
    for requirement in QualitySpecificationRequirementRepository(session).list_for_specification(
        source.id, org_id
    ):
        requirement_repo.add(
            QualitySpecificationRequirement(
                id=uuid7(),
                organization_id=org_id,
                specification_id=row.id,
                sequence_no=requirement.sequence_no,
                parameter_id=requirement.parameter_id,
                reference_value=requirement.reference_value,
                min_acceptable=requirement.min_acceptable,
                max_acceptable=requirement.max_acceptable,
                warning_threshold=requirement.warning_threshold,
                rejection_threshold=requirement.rejection_threshold,
                required=requirement.required,
                deduction_policy_id=requirement.deduction_policy_id,
                created_by_id=context.user_id,
                updated_by_id=context.user_id,
            )
        )
    _audit(
        session,
        context,
        action=PROCUREMENT_QUALITY_SPECIFICATION_CREATED,
        resource_type="procurement_quality_specification",
        resource_id=row.id,
        branch_id=row.branch_id,
        metadata={
            "code": row.code,
            "spec_version": row.spec_version,
            "from_specification_id": str(source.id),
        },
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if integrity_constraint_name(exc) == _SPEC_UQ:
            raise DuplicateQualitySpecificationError() from exc
        raise
    return row


def _lock_spec_policies(
    session: SASession,
    *,
    org_id: uuid.UUID,
    requirements: list[QualitySpecificationRequirement],
    packaging_policy_id: uuid.UUID | None,
) -> None:
    ids = {
        requirement.deduction_policy_id
        for requirement in requirements
        if requirement.deduction_policy_id is not None
    }
    if packaging_policy_id is not None:
        ids.add(packaging_policy_id)
    DeductionPolicyRepository(session).get_many_for_share(ids, org_id)


def handle_transition_specification(
    session: SASession,
    context: AuthorizationContext,
    *,
    specification_id: uuid.UUID,
    target: str,
    reason: str | None = None,
    expected_version: int | None = None,
) -> QualitySpecification:
    if not context.has(perms.QUALITY_SPECIFICATIONS_APPROVE):
        raise AuthorizationDeniedError()
    org_id = common.require_org_write(session, context)
    row = QualitySpecificationRepository(session).get_for_update(specification_id, org_id)
    if row is None:
        raise QualitySpecificationNotFoundError()
    assert_document_transition(row.status, target)
    common.check_expected_version(row.version, expected_version)
    now = datetime.now(UTC)
    if target in (DOCUMENT_STATUS_APPROVED, DOCUMENT_STATUS_ACTIVE):
        requirements = QualitySpecificationRequirementRepository(session).list_for_specification(
            row.id, org_id
        )
        if not requirements:
            raise QualitySpecificationInvalidError(
                "An approved specification requires at least one requirement."
            )
        _lock_spec_policies(
            session,
            org_id=org_id,
            requirements=requirements,
            packaging_policy_id=row.packaging_policy_id,
        )
        quality_common.build_requirement_rules(
            session,
            org_id=org_id,
            requirements=requirements,
            inspection_date=row.effective_from,
            allow_retired_policies=False,
        )
        quality_common.load_packaging_policy(
            session,
            org_id=org_id,
            specification=row,
            inspection_date=row.effective_from,
            allow_retired=False,
        )
    if target == DOCUMENT_STATUS_APPROVED:
        row.status = DOCUMENT_STATUS_APPROVED
        row.approved_at = now
        row.approved_by_id = context.user_id
        action = PROCUREMENT_QUALITY_SPECIFICATION_APPROVED
    elif target == DOCUMENT_STATUS_ACTIVE:
        row.status = DOCUMENT_STATUS_ACTIVE
        row.activated_at = now
        row.activated_by_id = context.user_id
        action = PROCUREMENT_QUALITY_SPECIFICATION_ACTIVATED
    elif target == DOCUMENT_STATUS_RETIRED:
        cleaned_reason = normalize_required_text(reason, field="reason", max_length=2000)
        row.status = DOCUMENT_STATUS_RETIRED
        row.retired_at = now
        row.retired_by_id = context.user_id
        row.retire_reason = cleaned_reason
        action = PROCUREMENT_QUALITY_SPECIFICATION_RETIRED
    else:
        raise QualitySpecificationInvalidError("Unsupported specification transition.")
    row.updated_by_id = context.user_id
    row.version += 1
    metadata = {
        "code": row.code,
        "spec_version": row.spec_version,
        "status": row.status,
    }
    if target == DOCUMENT_STATUS_RETIRED:
        metadata["reason"] = cleaned_reason
    _audit(
        session,
        context,
        action=action,
        resource_type="procurement_quality_specification",
        resource_id=row.id,
        branch_id=row.branch_id,
        metadata=metadata,
    )
    session.commit()
    return row
