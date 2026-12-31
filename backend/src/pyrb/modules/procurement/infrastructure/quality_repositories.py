"""P3.3 quality repositories. Named-intent, org-scoped, NEVER committing.

Lock order shared with P3.2 and P3.3 commands:
    organization FOR SHARE -> gate entry FOR UPDATE -> weighbridge ticket
    FOR UPDATE -> quality inspection FOR UPDATE -> specification/policy locks.

Policy retirement takes a policy row FOR UPDATE and then reads (without locking)
specifications that reference it, so specification approval can take specifications
FOR UPDATE and referenced policies FOR SHARE without a lock cycle.
"""

from __future__ import annotations

import uuid
from datetime import date
from typing import Any

from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.orm import Session as SASession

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
from pyrb.modules.procurement.infrastructure.weighbridge_models import WeighbridgeTicket


class QualityParameterRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get_in_org(self, parameter_id: uuid.UUID, org_id: uuid.UUID) -> QualityParameter | None:
        stmt = select(QualityParameter).where(
            QualityParameter.id == parameter_id,
            QualityParameter.organization_id == org_id,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_by_ids(
        self, parameter_ids: list[uuid.UUID] | set[uuid.UUID], org_id: uuid.UUID
    ) -> dict[uuid.UUID, QualityParameter]:
        ordered = sorted(set(parameter_ids))
        if not ordered:
            return {}
        stmt = select(QualityParameter).where(
            QualityParameter.organization_id == org_id,
            QualityParameter.id.in_(ordered),
        )
        return {row.id: row for row in self._session.execute(stmt).scalars().all()}

    def get_by_code(self, code: str, org_id: uuid.UUID) -> QualityParameter | None:
        stmt = select(QualityParameter).where(
            QualityParameter.code == code,
            QualityParameter.organization_id == org_id,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_for_update(self, parameter_id: uuid.UUID, org_id: uuid.UUID) -> QualityParameter | None:
        stmt = (
            select(QualityParameter)
            .where(
                QualityParameter.id == parameter_id,
                QualityParameter.organization_id == org_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def add(self, row: QualityParameter) -> None:
        self._session.add(row)

    def referenced_by_nonretired_specification(
        self, parameter_id: uuid.UUID, org_id: uuid.UUID
    ) -> bool:
        exists = (
            select(QualitySpecificationRequirement.id)
            .join(
                QualitySpecification,
                and_(
                    QualitySpecification.id == QualitySpecificationRequirement.specification_id,
                    QualitySpecification.organization_id
                    == QualitySpecificationRequirement.organization_id,
                ),
            )
            .where(
                QualitySpecificationRequirement.organization_id == org_id,
                QualitySpecificationRequirement.parameter_id == parameter_id,
                QualitySpecification.status != "retired",
            )
            .exists()
        )
        return bool(self._session.execute(select(exists)).scalar_one())

    def list_in_org(
        self,
        org_id: uuid.UUID,
        *,
        is_active: bool | None = None,
        code: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[QualityParameter]:
        stmt: Select[Any] = select(QualityParameter).where(
            QualityParameter.organization_id == org_id
        )
        if is_active is not None:
            stmt = stmt.where(QualityParameter.is_active.is_(is_active))
        if code is not None:
            stmt = stmt.where(QualityParameter.code == code)
        stmt = stmt.order_by(QualityParameter.code, QualityParameter.id)
        stmt = stmt.limit(limit).offset(offset)
        return list(self._session.execute(stmt).scalars().all())


class DeductionPolicyRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get_in_org(self, policy_id: uuid.UUID, org_id: uuid.UUID) -> DeductionPolicy | None:
        stmt = select(DeductionPolicy).where(
            DeductionPolicy.id == policy_id,
            DeductionPolicy.organization_id == org_id,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_for_update(self, policy_id: uuid.UUID, org_id: uuid.UUID) -> DeductionPolicy | None:
        stmt = (
            select(DeductionPolicy)
            .where(
                DeductionPolicy.id == policy_id,
                DeductionPolicy.organization_id == org_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_many_for_share(
        self, policy_ids: list[uuid.UUID] | set[uuid.UUID], org_id: uuid.UUID
    ) -> list[DeductionPolicy]:
        ordered = sorted(set(policy_ids))
        if not ordered:
            return []
        stmt = (
            select(DeductionPolicy)
            .where(
                DeductionPolicy.organization_id == org_id,
                DeductionPolicy.id.in_(ordered),
            )
            .order_by(DeductionPolicy.id)
            .with_for_update(read=True)
            .execution_options(populate_existing=True)
        )
        return list(self._session.execute(stmt).scalars().all())

    def get_by_ids(
        self, policy_ids: list[uuid.UUID] | set[uuid.UUID], org_id: uuid.UUID
    ) -> dict[uuid.UUID, DeductionPolicy]:
        ordered = sorted(set(policy_ids))
        if not ordered:
            return {}
        stmt = select(DeductionPolicy).where(
            DeductionPolicy.organization_id == org_id,
            DeductionPolicy.id.in_(ordered),
        )
        return {row.id: row for row in self._session.execute(stmt).scalars().all()}

    def get_by_code_version(
        self, code: str, policy_version: int, org_id: uuid.UUID
    ) -> DeductionPolicy | None:
        stmt = select(DeductionPolicy).where(
            DeductionPolicy.code == code,
            DeductionPolicy.policy_version == policy_version,
            DeductionPolicy.organization_id == org_id,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def next_version_for_code(self, code: str, org_id: uuid.UUID) -> int:
        stmt = select(func.coalesce(func.max(DeductionPolicy.policy_version), 0)).where(
            DeductionPolicy.code == code,
            DeductionPolicy.organization_id == org_id,
        )
        return int(self._session.execute(stmt).scalar_one()) + 1

    def add(self, row: DeductionPolicy) -> None:
        self._session.add(row)

    def list_in_org(
        self,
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
    ) -> list[DeductionPolicy]:
        stmt: Select[Any] = select(DeductionPolicy).where(DeductionPolicy.organization_id == org_id)
        if status is not None:
            stmt = stmt.where(DeductionPolicy.status == status)
        if statuses is not None:
            stmt = stmt.where(DeductionPolicy.status.in_(statuses))
        if policy_type is not None:
            stmt = stmt.where(DeductionPolicy.policy_type == policy_type)
        if parameter_id is not None:
            stmt = stmt.where(DeductionPolicy.parameter_id == parameter_id)
        if code is not None:
            stmt = stmt.where(DeductionPolicy.code == code)
        if branch_id is not None:
            stmt = stmt.where(
                or_(
                    DeductionPolicy.branch_id.is_(None),
                    DeductionPolicy.branch_id == branch_id,
                )
            )
        stmt = stmt.order_by(DeductionPolicy.code, DeductionPolicy.policy_version.desc())
        stmt = stmt.limit(limit).offset(offset)
        return list(self._session.execute(stmt).scalars().all())

    def referenced_by_nonretired_specification(
        self, policy_id: uuid.UUID, org_id: uuid.UUID
    ) -> bool:
        requirement_exists = (
            select(QualitySpecificationRequirement.id)
            .join(
                QualitySpecification,
                and_(
                    QualitySpecification.id == QualitySpecificationRequirement.specification_id,
                    QualitySpecification.organization_id
                    == QualitySpecificationRequirement.organization_id,
                ),
            )
            .where(
                QualitySpecificationRequirement.organization_id == org_id,
                QualitySpecificationRequirement.deduction_policy_id == policy_id,
                QualitySpecification.status != "retired",
            )
            .exists()
        )
        packaging_exists = (
            select(QualitySpecification.id)
            .where(
                QualitySpecification.organization_id == org_id,
                QualitySpecification.packaging_policy_id == policy_id,
                QualitySpecification.status != "retired",
            )
            .exists()
        )
        stmt = select(requirement_exists, packaging_exists)
        requirement_ref, packaging_ref = self._session.execute(stmt).one()
        return bool(requirement_ref or packaging_ref)


class QualitySpecificationRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get_in_org(
        self, specification_id: uuid.UUID, org_id: uuid.UUID
    ) -> QualitySpecification | None:
        stmt = select(QualitySpecification).where(
            QualitySpecification.id == specification_id,
            QualitySpecification.organization_id == org_id,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_for_update(
        self, specification_id: uuid.UUID, org_id: uuid.UUID
    ) -> QualitySpecification | None:
        stmt = (
            select(QualitySpecification)
            .where(
                QualitySpecification.id == specification_id,
                QualitySpecification.organization_id == org_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_for_share(
        self, specification_id: uuid.UUID, org_id: uuid.UUID
    ) -> QualitySpecification | None:
        stmt = (
            select(QualitySpecification)
            .where(
                QualitySpecification.id == specification_id,
                QualitySpecification.organization_id == org_id,
            )
            .with_for_update(read=True)
            .execution_options(populate_existing=True)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_by_code_version(
        self, code: str, spec_version: int, org_id: uuid.UUID
    ) -> QualitySpecification | None:
        stmt = select(QualitySpecification).where(
            QualitySpecification.code == code,
            QualitySpecification.spec_version == spec_version,
            QualitySpecification.organization_id == org_id,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def next_version_for_code(self, code: str, org_id: uuid.UUID) -> int:
        stmt = select(func.coalesce(func.max(QualitySpecification.spec_version), 0)).where(
            QualitySpecification.code == code,
            QualitySpecification.organization_id == org_id,
        )
        return int(self._session.execute(stmt).scalar_one()) + 1

    def add(self, row: QualitySpecification) -> None:
        self._session.add(row)

    def list_in_org(
        self,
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
    ) -> list[QualitySpecification]:
        stmt: Select[Any] = select(QualitySpecification).where(
            QualitySpecification.organization_id == org_id
        )
        if status is not None:
            stmt = stmt.where(QualitySpecification.status == status)
        if statuses is not None:
            stmt = stmt.where(QualitySpecification.status.in_(statuses))
        if code is not None:
            stmt = stmt.where(QualitySpecification.code == code)
        if contract_id is not None:
            stmt = stmt.where(QualitySpecification.contract_id == contract_id)
        if product_id is not None:
            stmt = stmt.where(QualitySpecification.product_id == product_id)
        if branch_id is not None:
            stmt = stmt.where(
                or_(
                    QualitySpecification.branch_id.is_(None),
                    QualitySpecification.branch_id == branch_id,
                )
            )
        stmt = stmt.order_by(
            QualitySpecification.code,
            QualitySpecification.spec_version.desc(),
        )
        stmt = stmt.limit(limit).offset(offset)
        return list(self._session.execute(stmt).scalars().all())

    def _active_scope(
        self,
        org_id: uuid.UUID,
        *,
        branch_id: uuid.UUID,
        on_date: date,
    ) -> list[Any]:
        return [
            QualitySpecification.organization_id == org_id,
            QualitySpecification.status == "active",
            QualitySpecification.effective_from <= on_date,
            or_(
                QualitySpecification.effective_to.is_(None),
                QualitySpecification.effective_to >= on_date,
            ),
            or_(
                QualitySpecification.branch_id.is_(None),
                QualitySpecification.branch_id == branch_id,
            ),
        ]

    def list_active_for_contract(
        self,
        org_id: uuid.UUID,
        *,
        contract_id: uuid.UUID,
        product_id: uuid.UUID | None,
        branch_id: uuid.UUID,
        on_date: date,
    ) -> list[QualitySpecification]:
        conditions = self._active_scope(org_id, branch_id=branch_id, on_date=on_date)
        conditions.append(QualitySpecification.contract_id == contract_id)
        conditions.append(
            or_(
                QualitySpecification.product_id.is_(None),
                QualitySpecification.product_id == product_id,
            )
        )
        stmt = select(QualitySpecification).where(*conditions)
        return list(self._session.execute(stmt).scalars().all())

    def list_active_for_product(
        self,
        org_id: uuid.UUID,
        *,
        product_id: uuid.UUID,
        branch_id: uuid.UUID,
        on_date: date,
    ) -> list[QualitySpecification]:
        conditions = self._active_scope(org_id, branch_id=branch_id, on_date=on_date)
        conditions.append(QualitySpecification.contract_id.is_(None))
        conditions.append(QualitySpecification.product_id == product_id)
        stmt = select(QualitySpecification).where(*conditions)
        return list(self._session.execute(stmt).scalars().all())

    def list_active_default(
        self,
        org_id: uuid.UUID,
        *,
        branch_id: uuid.UUID,
        on_date: date,
    ) -> list[QualitySpecification]:
        conditions = self._active_scope(org_id, branch_id=branch_id, on_date=on_date)
        conditions.append(QualitySpecification.contract_id.is_(None))
        conditions.append(QualitySpecification.product_id.is_(None))
        stmt = select(QualitySpecification).where(*conditions)
        return list(self._session.execute(stmt).scalars().all())


class QualitySpecificationRequirementRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def list_for_specification(
        self, specification_id: uuid.UUID, org_id: uuid.UUID
    ) -> list[QualitySpecificationRequirement]:
        stmt = (
            select(QualitySpecificationRequirement)
            .where(
                QualitySpecificationRequirement.specification_id == specification_id,
                QualitySpecificationRequirement.organization_id == org_id,
            )
            .order_by(QualitySpecificationRequirement.sequence_no)
        )
        return list(self._session.execute(stmt).scalars().all())

    def get_in_specification(
        self,
        requirement_id: uuid.UUID,
        specification_id: uuid.UUID,
        org_id: uuid.UUID,
    ) -> QualitySpecificationRequirement | None:
        stmt = select(QualitySpecificationRequirement).where(
            QualitySpecificationRequirement.id == requirement_id,
            QualitySpecificationRequirement.specification_id == specification_id,
            QualitySpecificationRequirement.organization_id == org_id,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def next_sequence_no(self, specification_id: uuid.UUID, org_id: uuid.UUID) -> int:
        stmt = select(
            func.coalesce(func.max(QualitySpecificationRequirement.sequence_no), 0)
        ).where(
            QualitySpecificationRequirement.specification_id == specification_id,
            QualitySpecificationRequirement.organization_id == org_id,
        )
        return int(self._session.execute(stmt).scalar_one()) + 1

    def count_by_specifications(
        self, specification_ids: list[uuid.UUID] | set[uuid.UUID], org_id: uuid.UUID
    ) -> dict[uuid.UUID, int]:
        ordered = sorted(set(specification_ids))
        if not ordered:
            return {}
        stmt = (
            select(
                QualitySpecificationRequirement.specification_id,
                func.count(QualitySpecificationRequirement.id),
            )
            .where(
                QualitySpecificationRequirement.organization_id == org_id,
                QualitySpecificationRequirement.specification_id.in_(ordered),
            )
            .group_by(QualitySpecificationRequirement.specification_id)
        )
        return {
            specification_id: int(count)
            for specification_id, count in self._session.execute(stmt).all()
        }

    def add(self, row: QualitySpecificationRequirement) -> None:
        self._session.add(row)

    def delete(self, row: QualitySpecificationRequirement) -> None:
        self._session.delete(row)


class QualityInspectionRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get_in_org(self, inspection_id: uuid.UUID, org_id: uuid.UUID) -> QualityInspection | None:
        stmt = select(QualityInspection).where(
            QualityInspection.id == inspection_id,
            QualityInspection.organization_id == org_id,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_for_update(
        self, inspection_id: uuid.UUID, org_id: uuid.UUID
    ) -> QualityInspection | None:
        stmt = (
            select(QualityInspection)
            .where(
                QualityInspection.id == inspection_id,
                QualityInspection.organization_id == org_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def active_for_ticket(
        self, ticket_id: uuid.UUID, org_id: uuid.UUID
    ) -> QualityInspection | None:
        stmt = select(QualityInspection).where(
            QualityInspection.organization_id == org_id,
            QualityInspection.weighbridge_ticket_id == ticket_id,
            QualityInspection.status.notin_(("superseded", "voided")),
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def add(self, row: QualityInspection) -> None:
        self._session.add(row)

    def list_in_org(
        self,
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
    ) -> list[QualityInspection]:
        stmt: Select[Any] = select(QualityInspection).where(
            QualityInspection.organization_id == org_id
        )
        if branch_id is not None:
            stmt = stmt.where(QualityInspection.branch_id == branch_id)
        if supplier_party_id is not None:
            stmt = stmt.where(QualityInspection.supplier_party_id == supplier_party_id)
        if product_id is not None:
            stmt = stmt.where(QualityInspection.product_id == product_id)
        if contract_id is not None:
            stmt = stmt.where(QualityInspection.contract_id == contract_id)
        if purchase_order_id is not None:
            stmt = stmt.where(QualityInspection.purchase_order_id == purchase_order_id)
        if gate_entry_id is not None:
            stmt = stmt.where(QualityInspection.gate_entry_id == gate_entry_id)
        if weighbridge_ticket_id is not None:
            stmt = stmt.where(QualityInspection.weighbridge_ticket_id == weighbridge_ticket_id)
        if inspection_number is not None:
            stmt = stmt.where(QualityInspection.inspection_number == inspection_number)
        if specification_id is not None:
            stmt = stmt.where(QualityInspection.specification_id == specification_id)
        if status is not None:
            stmt = stmt.where(QualityInspection.status == status)
        if statuses is not None:
            stmt = stmt.where(QualityInspection.status.in_(statuses))
        if decision_outcome is not None:
            stmt = stmt.where(
                QualityInspection.id.in_(
                    select(QualityDecision.inspection_id).where(
                        QualityDecision.organization_id == org_id,
                        QualityDecision.outcome == decision_outcome,
                    )
                )
            )
        if date_from is not None:
            stmt = stmt.where(QualityInspection.inspection_date >= date_from)
        if date_to is not None:
            stmt = stmt.where(QualityInspection.inspection_date <= date_to)
        stmt = stmt.order_by(
            QualityInspection.inspection_date.desc(),
            QualityInspection.created_at.desc(),
            QualityInspection.id.desc(),
        )
        stmt = stmt.limit(limit).offset(offset)
        return list(self._session.execute(stmt).scalars().all())

    def list_operational(
        self,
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
    ) -> list[QualityInspection]:
        stmt: Select[Any] = select(QualityInspection).where(
            QualityInspection.organization_id == org_id
        )
        if view == "awaiting_sampling":
            stmt = stmt.where(QualityInspection.status == "draft")
        elif view == "awaiting_evaluation":
            stmt = stmt.where(QualityInspection.status == "ready_for_evaluation")
        elif view == "requires_review":
            stmt = stmt.where(
                or_(
                    QualityInspection.status == "pending_review",
                    and_(
                        QualityInspection.status == "finalized",
                        QualityInspection.id.in_(
                            select(QualityDecision.inspection_id).where(
                                QualityDecision.organization_id == org_id,
                                QualityDecision.outcome == "requires_review",
                            )
                        ),
                    ),
                )
            )
        elif view == "finalized_accepted":
            stmt = stmt.where(
                QualityInspection.status == "finalized",
                QualityInspection.id.in_(
                    select(QualityDecision.inspection_id).where(
                        QualityDecision.organization_id == org_id,
                        QualityDecision.outcome == "accepted",
                    )
                ),
            )
        elif view in ("rejected", "requires_reinspection"):
            stmt = stmt.where(
                QualityInspection.status == "finalized",
                QualityInspection.id.in_(
                    select(QualityDecision.inspection_id).where(
                        QualityDecision.organization_id == org_id,
                        QualityDecision.outcome == "rejected",
                    )
                ),
            )
        elif view == "eligible_for_receiving":
            stmt = stmt.where(
                QualityInspection.status == "finalized",
                QualityInspection.id.in_(
                    select(QualityDecision.inspection_id).where(
                        QualityDecision.organization_id == org_id,
                        QualityDecision.is_authoritative.is_(True),
                        QualityDecision.outcome.in_(("accepted", "conditionally_accepted")),
                    )
                ),
                QualityInspection.weighbridge_ticket_id.in_(
                    select(WeighbridgeTicket.id).where(
                        WeighbridgeTicket.organization_id == org_id,
                        WeighbridgeTicket.status == "finalized",
                    )
                ),
            )
        else:
            raise ValueError("Unknown quality operational view.")
        if branch_id is not None:
            stmt = stmt.where(QualityInspection.branch_id == branch_id)
        if supplier_party_id is not None:
            stmt = stmt.where(QualityInspection.supplier_party_id == supplier_party_id)
        if product_id is not None:
            stmt = stmt.where(QualityInspection.product_id == product_id)
        if date_from is not None:
            stmt = stmt.where(QualityInspection.inspection_date >= date_from)
        if date_to is not None:
            stmt = stmt.where(QualityInspection.inspection_date <= date_to)
        stmt = stmt.order_by(
            QualityInspection.inspection_date.desc(),
            QualityInspection.created_at.desc(),
            QualityInspection.id.desc(),
        )
        stmt = stmt.limit(limit).offset(offset)
        return list(self._session.execute(stmt).scalars().all())


class QualitySampleRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get_in_inspection(
        self,
        sample_id: uuid.UUID,
        inspection_id: uuid.UUID,
        org_id: uuid.UUID,
    ) -> QualitySample | None:
        stmt = select(QualitySample).where(
            QualitySample.id == sample_id,
            QualitySample.inspection_id == inspection_id,
            QualitySample.organization_id == org_id,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def list_for_inspection(
        self,
        inspection_id: uuid.UUID,
        org_id: uuid.UUID,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[QualitySample]:
        stmt = (
            select(QualitySample)
            .where(
                QualitySample.inspection_id == inspection_id,
                QualitySample.organization_id == org_id,
            )
            .order_by(QualitySample.sequence_no)
            .limit(limit)
            .offset(offset)
        )
        return list(self._session.execute(stmt).scalars().all())

    def next_sequence_no(self, inspection_id: uuid.UUID, org_id: uuid.UUID) -> int:
        stmt = select(func.coalesce(func.max(QualitySample.sequence_no), 0)).where(
            QualitySample.inspection_id == inspection_id,
            QualitySample.organization_id == org_id,
        )
        return int(self._session.execute(stmt).scalar_one()) + 1

    def add(self, row: QualitySample) -> None:
        self._session.add(row)


class QualityObservationRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get_in_inspection(
        self,
        observation_id: uuid.UUID,
        inspection_id: uuid.UUID,
        org_id: uuid.UUID,
    ) -> QualityObservation | None:
        stmt = select(QualityObservation).where(
            QualityObservation.id == observation_id,
            QualityObservation.inspection_id == inspection_id,
            QualityObservation.organization_id == org_id,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def active_for_sample_parameter(
        self,
        sample_id: uuid.UUID,
        parameter_id: uuid.UUID,
        org_id: uuid.UUID,
    ) -> QualityObservation | None:
        stmt = select(QualityObservation).where(
            QualityObservation.sample_id == sample_id,
            QualityObservation.parameter_id == parameter_id,
            QualityObservation.organization_id == org_id,
            QualityObservation.is_active.is_(True),
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def list_for_inspection(
        self,
        inspection_id: uuid.UUID,
        org_id: uuid.UUID,
        *,
        parameter_id: uuid.UUID | None = None,
        sample_id: uuid.UUID | None = None,
        is_active: bool | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[QualityObservation]:
        stmt: Select[Any] = select(QualityObservation).where(
            QualityObservation.inspection_id == inspection_id,
            QualityObservation.organization_id == org_id,
        )
        if parameter_id is not None:
            stmt = stmt.where(QualityObservation.parameter_id == parameter_id)
        if sample_id is not None:
            stmt = stmt.where(QualityObservation.sample_id == sample_id)
        if is_active is not None:
            stmt = stmt.where(QualityObservation.is_active.is_(is_active))
        stmt = stmt.order_by(QualityObservation.sequence_no).limit(limit).offset(offset)
        return list(self._session.execute(stmt).scalars().all())

    def list_active_for_inspection(
        self, inspection_id: uuid.UUID, org_id: uuid.UUID
    ) -> list[QualityObservation]:
        stmt = (
            select(QualityObservation)
            .where(
                QualityObservation.inspection_id == inspection_id,
                QualityObservation.organization_id == org_id,
                QualityObservation.is_active.is_(True),
            )
            .order_by(QualityObservation.sequence_no)
        )
        return list(self._session.execute(stmt).scalars().all())

    def next_sequence_no(self, inspection_id: uuid.UUID, org_id: uuid.UUID) -> int:
        stmt = select(func.coalesce(func.max(QualityObservation.sequence_no), 0)).where(
            QualityObservation.inspection_id == inspection_id,
            QualityObservation.organization_id == org_id,
        )
        return int(self._session.execute(stmt).scalar_one()) + 1

    def add(self, row: QualityObservation) -> None:
        self._session.add(row)


class QualityEvaluationRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get_in_org(self, evaluation_id: uuid.UUID, org_id: uuid.UUID) -> QualityEvaluation | None:
        stmt = select(QualityEvaluation).where(
            QualityEvaluation.id == evaluation_id,
            QualityEvaluation.organization_id == org_id,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_in_inspection(
        self,
        evaluation_id: uuid.UUID,
        inspection_id: uuid.UUID,
        org_id: uuid.UUID,
    ) -> QualityEvaluation | None:
        stmt = select(QualityEvaluation).where(
            QualityEvaluation.id == evaluation_id,
            QualityEvaluation.inspection_id == inspection_id,
            QualityEvaluation.organization_id == org_id,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def list_for_inspection(
        self,
        inspection_id: uuid.UUID,
        org_id: uuid.UUID,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[QualityEvaluation]:
        stmt = (
            select(QualityEvaluation)
            .where(
                QualityEvaluation.inspection_id == inspection_id,
                QualityEvaluation.organization_id == org_id,
            )
            .order_by(QualityEvaluation.sequence_no.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(self._session.execute(stmt).scalars().all())

    def next_sequence_no(self, inspection_id: uuid.UUID, org_id: uuid.UUID) -> int:
        stmt = select(func.coalesce(func.max(QualityEvaluation.sequence_no), 0)).where(
            QualityEvaluation.inspection_id == inspection_id,
            QualityEvaluation.organization_id == org_id,
        )
        return int(self._session.execute(stmt).scalar_one()) + 1

    def add(self, row: QualityEvaluation) -> None:
        self._session.add(row)


class QualityEvaluationDeductionRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def list_for_evaluation(
        self, evaluation_id: uuid.UUID, org_id: uuid.UUID
    ) -> list[QualityEvaluationDeduction]:
        stmt = (
            select(QualityEvaluationDeduction)
            .where(
                QualityEvaluationDeduction.evaluation_id == evaluation_id,
                QualityEvaluationDeduction.organization_id == org_id,
            )
            .order_by(QualityEvaluationDeduction.sequence_no)
        )
        return list(self._session.execute(stmt).scalars().all())

    def add(self, row: QualityEvaluationDeduction) -> None:
        self._session.add(row)


class QualityDecisionRepository:
    def __init__(self, session: SASession) -> None:
        self._session = session

    def get_in_org(self, decision_id: uuid.UUID, org_id: uuid.UUID) -> QualityDecision | None:
        stmt = select(QualityDecision).where(
            QualityDecision.id == decision_id,
            QualityDecision.organization_id == org_id,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_by_ids(
        self, decision_ids: list[uuid.UUID] | set[uuid.UUID], org_id: uuid.UUID
    ) -> dict[uuid.UUID, QualityDecision]:
        ordered = sorted(set(decision_ids))
        if not ordered:
            return {}
        stmt = select(QualityDecision).where(
            QualityDecision.organization_id == org_id,
            QualityDecision.id.in_(ordered),
        )
        return {row.id: row for row in self._session.execute(stmt).scalars().all()}

    def get_for_inspection(
        self, inspection_id: uuid.UUID, org_id: uuid.UUID
    ) -> QualityDecision | None:
        stmt = select(QualityDecision).where(
            QualityDecision.inspection_id == inspection_id,
            QualityDecision.organization_id == org_id,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_for_update(self, inspection_id: uuid.UUID, org_id: uuid.UUID) -> QualityDecision | None:
        stmt = (
            select(QualityDecision)
            .where(
                QualityDecision.inspection_id == inspection_id,
                QualityDecision.organization_id == org_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_authoritative_for_ticket(
        self, ticket_id: uuid.UUID, org_id: uuid.UUID
    ) -> QualityDecision | None:
        stmt = select(QualityDecision).where(
            QualityDecision.weighbridge_ticket_id == ticket_id,
            QualityDecision.organization_id == org_id,
            QualityDecision.is_authoritative.is_(True),
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_authoritative_for_ticket_for_update(
        self, ticket_id: uuid.UUID, org_id: uuid.UUID
    ) -> QualityDecision | None:
        stmt = (
            select(QualityDecision)
            .where(
                QualityDecision.weighbridge_ticket_id == ticket_id,
                QualityDecision.organization_id == org_id,
                QualityDecision.is_authoritative.is_(True),
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def add(self, row: QualityDecision) -> None:
        self._session.add(row)

    def list_in_org(
        self,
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
    ) -> list[QualityDecision]:
        stmt: Select[Any] = select(QualityDecision).where(QualityDecision.organization_id == org_id)
        if branch_id is not None:
            stmt = stmt.where(QualityDecision.branch_id == branch_id)
        if outcome is not None:
            stmt = stmt.where(QualityDecision.outcome == outcome)
        if supplier_party_id is not None or product_id is not None:
            inspection_exists = select(QualityInspection.id).where(
                QualityInspection.id == QualityDecision.inspection_id,
                QualityInspection.organization_id == org_id,
            )
            if supplier_party_id is not None:
                inspection_exists = inspection_exists.where(
                    QualityInspection.supplier_party_id == supplier_party_id
                )
            if product_id is not None:
                inspection_exists = inspection_exists.where(
                    QualityInspection.product_id == product_id
                )
            stmt = stmt.where(inspection_exists.exists())
        if date_from is not None:
            stmt = stmt.where(func.date(QualityDecision.decided_at) >= date_from)
        if date_to is not None:
            stmt = stmt.where(func.date(QualityDecision.decided_at) <= date_to)
        stmt = stmt.order_by(QualityDecision.decided_at.desc(), QualityDecision.id.desc())
        stmt = stmt.limit(limit).offset(offset)
        return list(self._session.execute(stmt).scalars().all())
