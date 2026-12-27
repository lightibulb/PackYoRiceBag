"""Quality-inspection ORM models (P3.3). Schema: procurement.

CheckConstraint names are SUFFIXES: Base metadata expands them to
ck_<table>_<suffix>. Composite FKs bind every child to a parent in the same
organization and branch where scoped (ADR-014). No relationships are declared.

Historical integrity:
- approved/active/retired specifications and policies are immutable through the
  application (new versions are created instead of edited in place);
- samples and observations are append-only; correction supersedes the prior row;
- evaluations are immutable calculation evidence with JSONB snapshots;
- exactly one authoritative decision per weighbridge ticket is enforced by a
  partial unique index.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from pyrb.platform.db import Base


class QualityParameter(Base):
    __tablename__ = "quality_parameter"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_quality_parameter_org_id"),
        UniqueConstraint("organization_id", "code", name="uq_quality_parameter_org_code"),
        CheckConstraint("value_kind = 'percentage'", name="value_kind_allowed"),
        CheckConstraint("length(code) > 0", name="code_not_empty"),
        CheckConstraint("length(name) > 0", name="name_not_empty"),
        CheckConstraint(
            "min_value >= 0 AND max_value <= 100 AND min_value <= max_value",
            name="range_allowed",
        ),
        CheckConstraint(
            "decimal_places >= 0 AND decimal_places <= 6",
            name="decimal_places_allowed",
        ),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_quality_parameter_organization",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["created_by_id"],
            ["iam.user.id"],
            name="fk_quality_parameter_created_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["updated_by_id"],
            ["iam.user.id"],
            name="fk_quality_parameter_updated_by",
            ondelete="RESTRICT",
        ),
        Index("ix_quality_parameter_org_active", "organization_id", "is_active"),
        {"schema": "procurement"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    value_kind: Mapped[str] = mapped_column(
        String(20), nullable=False, default="percentage", server_default="percentage"
    )
    min_value: Mapped[Decimal] = mapped_column(
        Numeric(9, 6), nullable=False, default=0, server_default="0"
    )
    max_value: Mapped[Decimal] = mapped_column(
        Numeric(9, 6), nullable=False, default=100, server_default="100"
    )
    decimal_places: Mapped[int] = mapped_column(
        Integer, nullable=False, default=6, server_default="6"
    )
    measurement_method: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    created_by_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    updated_by_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)


class DeductionPolicy(Base):
    __tablename__ = "deduction_policy"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_deduction_policy_org_id"),
        UniqueConstraint(
            "organization_id",
            "code",
            "policy_version",
            name="uq_deduction_policy_org_code_version",
        ),
        CheckConstraint("length(code) > 0", name="code_not_empty"),
        CheckConstraint("policy_version >= 1", name="policy_version_positive"),
        CheckConstraint(
            "policy_type IN ('no_deduction','moisture_direct_percentage_point',"
            "'dry_matter_equivalent','impurity_percentage','fixed_mass_deduction',"
            "'packaging_tare')",
            name="policy_type_allowed",
        ),
        CheckConstraint(
            "calculation_basis IN ('original_net_load','remaining_after_previous')",
            name="basis_allowed",
        ),
        CheckConstraint(
            "status IN ('draft','approved','active','retired')",
            name="status_allowed",
        ),
        CheckConstraint(
            "affects IN ('commercial_quantity','both')",
            name="affects_allowed",
        ),
        CheckConstraint(
            "rounding_scale >= 0 AND rounding_scale <= 12",
            name="rounding_scale_allowed",
        ),
        CheckConstraint("rounding_mode = 'half_even'", name="rounding_mode_allowed"),
        CheckConstraint(
            "reference_value IS NULL OR (reference_value >= 0 AND reference_value <= 100)",
            name="reference_allowed",
        ),
        CheckConstraint(
            "fixed_mass_kg IS NULL OR fixed_mass_kg > 0",
            name="fixed_mass_positive",
        ),
        CheckConstraint(
            "tare_per_package_kg IS NULL OR tare_per_package_kg > 0",
            name="tare_positive",
        ),
        CheckConstraint(
            "effective_to IS NULL OR effective_from <= effective_to",
            name="effective_order",
        ),
        CheckConstraint("version >= 0", name="version_non_negative"),
        CheckConstraint(
            "(approved_at IS NULL) = (approved_by_id IS NULL)",
            name="approved_pair",
        ),
        CheckConstraint(
            "(activated_at IS NULL) = (activated_by_id IS NULL)",
            name="activated_pair",
        ),
        CheckConstraint(
            "(retired_at IS NULL) = (retired_by_id IS NULL)",
            name="retired_pair",
        ),
        CheckConstraint(
            "status <> 'retired' OR (retired_at IS NOT NULL AND retired_by_id IS NOT NULL)",
            name="retired_fields",
        ),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_deduction_policy_organization",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["org.branch.organization_id", "org.branch.id"],
            name="fk_deduction_policy_branch_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "parameter_id"],
            ["procurement.quality_parameter.organization_id", "procurement.quality_parameter.id"],
            name="fk_deduction_policy_parameter_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["created_by_id"],
            ["iam.user.id"],
            name="fk_deduction_policy_created_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["updated_by_id"],
            ["iam.user.id"],
            name="fk_deduction_policy_updated_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["approved_by_id"],
            ["iam.user.id"],
            name="fk_deduction_policy_approved_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["activated_by_id"],
            ["iam.user.id"],
            name="fk_deduction_policy_activated_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["retired_by_id"],
            ["iam.user.id"],
            name="fk_deduction_policy_retired_by",
            ondelete="RESTRICT",
        ),
        Index("ix_deduction_policy_org_status", "organization_id", "status"),
        Index("ix_deduction_policy_org_code", "organization_id", "code"),
        Index("ix_deduction_policy_org_parameter", "organization_id", "parameter_id"),
        Index("ix_deduction_policy_org_branch", "organization_id", "branch_id"),
        {"schema": "procurement"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    branch_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    policy_version: Mapped[int] = mapped_column(Integer, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    policy_type: Mapped[str] = mapped_column(String(40), nullable=False)
    parameter_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    reference_value: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    calculation_basis: Mapped[str] = mapped_column(String(32), nullable=False)
    fixed_mass_kg: Mapped[Decimal | None] = mapped_column(Numeric(18, 12), nullable=True)
    tare_per_package_kg: Mapped[Decimal | None] = mapped_column(Numeric(18, 12), nullable=True)
    rounding_scale: Mapped[int] = mapped_column(
        Integer, nullable=False, default=12, server_default="12"
    )
    rounding_mode: Mapped[str] = mapped_column(
        String(16), nullable=False, default="half_even", server_default="half_even"
    )
    affects: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="commercial_quantity",
        server_default="commercial_quantity",
    )
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="draft", server_default="draft"
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    activated_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    retired_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    retire_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    created_by_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    updated_by_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)


class QualitySpecification(Base):
    __tablename__ = "quality_specification"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_quality_specification_org_id"),
        UniqueConstraint(
            "organization_id",
            "code",
            "spec_version",
            name="uq_quality_specification_org_code_version",
        ),
        CheckConstraint("length(code) > 0", name="code_not_empty"),
        CheckConstraint("spec_version >= 1", name="spec_version_positive"),
        CheckConstraint(
            "status IN ('draft','approved','active','retired')",
            name="status_allowed",
        ),
        CheckConstraint(
            "effective_to IS NULL OR effective_from <= effective_to",
            name="effective_order",
        ),
        CheckConstraint("version >= 0", name="version_non_negative"),
        CheckConstraint(
            "(approved_at IS NULL) = (approved_by_id IS NULL)",
            name="approved_pair",
        ),
        CheckConstraint(
            "(activated_at IS NULL) = (activated_by_id IS NULL)",
            name="activated_pair",
        ),
        CheckConstraint(
            "(retired_at IS NULL) = (retired_by_id IS NULL)",
            name="retired_pair",
        ),
        CheckConstraint(
            "status <> 'retired' OR (retired_at IS NOT NULL AND retired_by_id IS NOT NULL)",
            name="retired_fields",
        ),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_quality_specification_organization",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["org.branch.organization_id", "org.branch.id"],
            name="fk_quality_specification_branch_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "contract_id"],
            ["procurement.contract.organization_id", "procurement.contract.id"],
            name="fk_quality_specification_contract_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "product_id"],
            ["mdm.product.organization_id", "mdm.product.id"],
            name="fk_quality_specification_product_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "packaging_policy_id"],
            ["procurement.deduction_policy.organization_id", "procurement.deduction_policy.id"],
            name="fk_quality_specification_packaging_policy_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["created_by_id"],
            ["iam.user.id"],
            name="fk_quality_specification_created_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["updated_by_id"],
            ["iam.user.id"],
            name="fk_quality_specification_updated_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["approved_by_id"],
            ["iam.user.id"],
            name="fk_quality_specification_approved_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["activated_by_id"],
            ["iam.user.id"],
            name="fk_quality_specification_activated_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["retired_by_id"],
            ["iam.user.id"],
            name="fk_quality_specification_retired_by",
            ondelete="RESTRICT",
        ),
        Index("ix_quality_specification_org_status", "organization_id", "status"),
        Index("ix_quality_specification_org_code", "organization_id", "code"),
        Index("ix_quality_specification_org_branch", "organization_id", "branch_id"),
        Index("ix_quality_specification_org_contract", "organization_id", "contract_id"),
        Index("ix_quality_specification_org_product", "organization_id", "product_id"),
        Index("ix_quality_specification_org_effective", "organization_id", "effective_from"),
        {"schema": "procurement"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    branch_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    spec_version: Mapped[int] = mapped_column(Integer, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    contract_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    product_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    packaging_policy_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="draft", server_default="draft"
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    activated_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    retired_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    retire_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    created_by_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    updated_by_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)


class QualitySpecificationRequirement(Base):
    __tablename__ = "quality_specification_requirement"
    __table_args__ = (
        UniqueConstraint(
            "organization_id", "id", name="uq_quality_specification_requirement_org_id"
        ),
        UniqueConstraint(
            "specification_id",
            "sequence_no",
            name="uq_quality_specification_requirement_sequence",
        ),
        UniqueConstraint(
            "specification_id",
            "parameter_id",
            name="uq_quality_specification_requirement_parameter",
        ),
        CheckConstraint("sequence_no >= 1", name="sequence_positive"),
        CheckConstraint(
            "reference_value IS NULL OR (reference_value >= 0 AND reference_value <= 100)",
            name="reference_allowed",
        ),
        CheckConstraint(
            "min_acceptable IS NULL OR (min_acceptable >= 0 AND min_acceptable <= 100)",
            name="min_allowed",
        ),
        CheckConstraint(
            "max_acceptable IS NULL OR (max_acceptable >= 0 AND max_acceptable <= 100)",
            name="max_allowed",
        ),
        CheckConstraint(
            "warning_threshold IS NULL OR (warning_threshold >= 0 AND warning_threshold <= 100)",
            name="warning_allowed",
        ),
        CheckConstraint(
            "rejection_threshold IS NULL OR "
            "(rejection_threshold >= 0 AND rejection_threshold <= 100)",
            name="rejection_allowed",
        ),
        CheckConstraint(
            "min_acceptable IS NULL OR max_acceptable IS NULL OR min_acceptable <= max_acceptable",
            name="range_order",
        ),
        CheckConstraint(
            "max_acceptable IS NULL OR rejection_threshold IS NULL "
            "OR rejection_threshold >= max_acceptable",
            name="rejection_order",
        ),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_quality_requirement_organization",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "specification_id"],
            [
                "procurement.quality_specification.organization_id",
                "procurement.quality_specification.id",
            ],
            name="fk_quality_requirement_specification_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "parameter_id"],
            ["procurement.quality_parameter.organization_id", "procurement.quality_parameter.id"],
            name="fk_quality_requirement_parameter_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "deduction_policy_id"],
            ["procurement.deduction_policy.organization_id", "procurement.deduction_policy.id"],
            name="fk_quality_requirement_policy_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["created_by_id"],
            ["iam.user.id"],
            name="fk_quality_requirement_created_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["updated_by_id"],
            ["iam.user.id"],
            name="fk_quality_requirement_updated_by",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_quality_requirement_specification",
            "organization_id",
            "specification_id",
        ),
        Index("ix_quality_requirement_parameter", "organization_id", "parameter_id"),
        Index("ix_quality_requirement_policy", "organization_id", "deduction_policy_id"),
        {"schema": "procurement"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    specification_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    sequence_no: Mapped[int] = mapped_column(Integer, nullable=False)
    parameter_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    reference_value: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    min_acceptable: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    max_acceptable: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    warning_threshold: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    rejection_threshold: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    required: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    deduction_policy_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    created_by_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    updated_by_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)


class QualityInspection(Base):
    __tablename__ = "quality_inspection"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_quality_inspection_org_id"),
        UniqueConstraint(
            "organization_id", "branch_id", "id", name="uq_quality_inspection_branch_id"
        ),
        UniqueConstraint(
            "organization_id", "inspection_number", name="uq_quality_inspection_org_number"
        ),
        CheckConstraint(
            "status IN ('draft','sampling','ready_for_evaluation','evaluated',"
            "'pending_review','finalized','superseded','voided')",
            name="status_allowed",
        ),
        CheckConstraint("version >= 0", name="version_non_negative"),
        CheckConstraint(
            "reinspects_inspection_id IS NULL OR "
            "(reinspection_reason IS NOT NULL AND length(reinspection_reason) > 0)",
            name="reinspection_reason_required",
        ),
        CheckConstraint(
            "status <> 'superseded' OR "
            "(superseded_by_inspection_id IS NOT NULL AND superseded_at IS NOT NULL)",
            name="superseded_fields",
        ),
        CheckConstraint(
            "status <> 'voided' OR "
            "(voided_at IS NOT NULL AND voided_by_id IS NOT NULL AND void_reason IS NOT NULL)",
            name="void_fields",
        ),
        CheckConstraint(
            "status <> 'finalized' OR (finalized_at IS NOT NULL AND finalized_by_id IS NOT NULL)",
            name="finalized_fields",
        ),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_quality_inspection_organization",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["org.branch.organization_id", "org.branch.id"],
            name="fk_quality_inspection_branch_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "gate_entry_id"],
            [
                "procurement.gate_entry.organization_id",
                "procurement.gate_entry.branch_id",
                "procurement.gate_entry.id",
            ],
            name="fk_quality_inspection_gate_entry_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "weighbridge_ticket_id"],
            [
                "procurement.weighbridge_ticket.organization_id",
                "procurement.weighbridge_ticket.branch_id",
                "procurement.weighbridge_ticket.id",
            ],
            name="fk_quality_inspection_ticket_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "supplier_party_id"],
            ["mdm.party.organization_id", "mdm.party.id"],
            name="fk_quality_inspection_supplier_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "product_id"],
            ["mdm.product.organization_id", "mdm.product.id"],
            name="fk_quality_inspection_product_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "product_variant_id"],
            ["mdm.product_variant.organization_id", "mdm.product_variant.id"],
            name="fk_quality_inspection_variant_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "contract_id"],
            ["procurement.contract.organization_id", "procurement.contract.id"],
            name="fk_quality_inspection_contract_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "contract_id"],
            [
                "procurement.contract.organization_id",
                "procurement.contract.branch_id",
                "procurement.contract.id",
            ],
            name="fk_quality_inspection_contract_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "purchase_order_id"],
            ["procurement.purchase_order.organization_id", "procurement.purchase_order.id"],
            name="fk_quality_inspection_purchase_order_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "purchase_order_id"],
            [
                "procurement.purchase_order.organization_id",
                "procurement.purchase_order.branch_id",
                "procurement.purchase_order.id",
            ],
            name="fk_quality_inspection_purchase_order_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "purchase_order_line_id"],
            [
                "procurement.purchase_order_line.organization_id",
                "procurement.purchase_order_line.id",
            ],
            name="fk_quality_inspection_po_line_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "specification_id"],
            [
                "procurement.quality_specification.organization_id",
                "procurement.quality_specification.id",
            ],
            name="fk_quality_inspection_specification_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "reinspects_inspection_id"],
            ["procurement.quality_inspection.organization_id", "procurement.quality_inspection.id"],
            name="fk_quality_inspection_reinspects_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "superseded_by_inspection_id"],
            ["procurement.quality_inspection.organization_id", "procurement.quality_inspection.id"],
            name="fk_quality_inspection_superseded_by_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "designated_sample_id"],
            [
                "procurement.quality_sample.organization_id",
                "procurement.quality_sample.branch_id",
                "procurement.quality_sample.id",
            ],
            name="fk_quality_inspection_designated_sample_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "current_evaluation_id"],
            [
                "procurement.quality_evaluation.organization_id",
                "procurement.quality_evaluation.id",
            ],
            name="fk_quality_inspection_current_evaluation_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["created_by_id"],
            ["iam.user.id"],
            name="fk_quality_inspection_created_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["updated_by_id"],
            ["iam.user.id"],
            name="fk_quality_inspection_updated_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["voided_by_id"],
            ["iam.user.id"],
            name="fk_quality_inspection_voided_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["finalized_by_id"],
            ["iam.user.id"],
            name="fk_quality_inspection_finalized_by",
            ondelete="RESTRICT",
        ),
        Index("ix_quality_inspection_org_status", "organization_id", "status"),
        Index(
            "ix_quality_inspection_org_branch_status",
            "organization_id",
            "branch_id",
            "status",
        ),
        Index("ix_quality_inspection_ticket", "organization_id", "weighbridge_ticket_id"),
        Index("ix_quality_inspection_gate_entry", "organization_id", "gate_entry_id"),
        Index("ix_quality_inspection_supplier", "organization_id", "supplier_party_id"),
        Index("ix_quality_inspection_product", "organization_id", "product_id"),
        Index("ix_quality_inspection_contract", "organization_id", "contract_id"),
        Index("ix_quality_inspection_purchase_order", "organization_id", "purchase_order_id"),
        Index("ix_quality_inspection_specification", "organization_id", "specification_id"),
        Index("ix_quality_inspection_date", "organization_id", "inspection_date"),
        Index(
            "ix_quality_inspection_reinspects",
            "organization_id",
            "reinspects_inspection_id",
        ),
        Index(
            "uq_quality_inspection_one_active_ticket",
            "organization_id",
            "weighbridge_ticket_id",
            unique=True,
            postgresql_where=text("status IN ('draft','sampling','ready_for_evaluation')"),
        ),
        Index(
            "uq_quality_inspection_one_reinspection",
            "organization_id",
            "reinspects_inspection_id",
            unique=True,
            postgresql_where=text("reinspects_inspection_id IS NOT NULL AND status <> 'voided'"),
        ),
        {"schema": "procurement"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    branch_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    inspection_number: Mapped[str] = mapped_column(String(64), nullable=False)
    gate_entry_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    weighbridge_ticket_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    supplier_party_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    product_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    product_variant_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    contract_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    purchase_order_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    purchase_order_line_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    specification_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="draft", server_default="draft"
    )
    inspection_date: Mapped[date] = mapped_column(Date, nullable=False)
    inspected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    inspection_method: Mapped[str | None] = mapped_column(String(64), nullable=True)
    designated_sample_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    designated_sample_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    current_evaluation_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    reinspects_inspection_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    reinspection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    superseded_by_inspection_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    superseded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    voided_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    void_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    finalized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finalized_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    created_by_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    updated_by_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)


class QualitySample(Base):
    __tablename__ = "quality_sample"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_quality_sample_org_id"),
        UniqueConstraint("organization_id", "branch_id", "id", name="uq_quality_sample_branch_id"),
        UniqueConstraint(
            "inspection_id", "sequence_no", name="uq_quality_sample_inspection_sequence"
        ),
        CheckConstraint("sequence_no >= 1", name="sequence_positive"),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_quality_sample_organization",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["org.branch.organization_id", "org.branch.id"],
            name="fk_quality_sample_branch_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "inspection_id"],
            [
                "procurement.quality_inspection.organization_id",
                "procurement.quality_inspection.branch_id",
                "procurement.quality_inspection.id",
            ],
            name="fk_quality_sample_inspection_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["collected_by_id"],
            ["iam.user.id"],
            name="fk_quality_sample_collected_by",
            ondelete="RESTRICT",
        ),
        Index("ix_quality_sample_inspection", "organization_id", "inspection_id"),
        Index(
            "ix_quality_sample_org_branch_collected", "organization_id", "branch_id", "collected_at"
        ),
        {"schema": "procurement"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    branch_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    inspection_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    sequence_no: Mapped[int] = mapped_column(Integer, nullable=False)
    collected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    collected_by_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class QualityObservation(Base):
    __tablename__ = "quality_observation"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_quality_observation_org_id"),
        UniqueConstraint(
            "organization_id", "branch_id", "id", name="uq_quality_observation_branch_id"
        ),
        UniqueConstraint(
            "inspection_id", "sequence_no", name="uq_quality_observation_inspection_sequence"
        ),
        CheckConstraint("sequence_no >= 1", name="sequence_positive"),
        CheckConstraint(
            "observed_value >= 0 AND observed_value <= 100",
            name="observed_allowed",
        ),
        CheckConstraint(
            "supersedes_observation_id IS NULL OR "
            "(correction_reason IS NOT NULL AND length(correction_reason) > 0)",
            name="correction_reason_required",
        ),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_quality_observation_organization",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["org.branch.organization_id", "org.branch.id"],
            name="fk_quality_observation_branch_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "inspection_id"],
            [
                "procurement.quality_inspection.organization_id",
                "procurement.quality_inspection.branch_id",
                "procurement.quality_inspection.id",
            ],
            name="fk_quality_observation_inspection_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "sample_id"],
            [
                "procurement.quality_sample.organization_id",
                "procurement.quality_sample.branch_id",
                "procurement.quality_sample.id",
            ],
            name="fk_quality_observation_sample_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "parameter_id"],
            ["procurement.quality_parameter.organization_id", "procurement.quality_parameter.id"],
            name="fk_quality_observation_parameter_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "supersedes_observation_id"],
            [
                "procurement.quality_observation.organization_id",
                "procurement.quality_observation.id",
            ],
            name="fk_quality_observation_supersedes_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["recorded_by_id"],
            ["iam.user.id"],
            name="fk_quality_observation_recorded_by",
            ondelete="RESTRICT",
        ),
        Index("ix_quality_observation_inspection", "organization_id", "inspection_id"),
        Index("ix_quality_observation_sample", "organization_id", "sample_id"),
        Index("ix_quality_observation_parameter", "organization_id", "parameter_id"),
        Index(
            "uq_quality_observation_active_sample_parameter",
            "sample_id",
            "parameter_id",
            unique=True,
            postgresql_where=text("is_active"),
        ),
        {"schema": "procurement"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    branch_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    inspection_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    sample_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    parameter_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    sequence_no: Mapped[int] = mapped_column(Integer, nullable=False)
    observed_value: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    measurement_method: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    supersedes_observation_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    correction_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    measured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    recorded_by_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)


class QualityEvaluation(Base):
    __tablename__ = "quality_evaluation"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_quality_evaluation_org_id"),
        UniqueConstraint(
            "organization_id", "branch_id", "id", name="uq_quality_evaluation_branch_id"
        ),
        UniqueConstraint(
            "inspection_id", "sequence_no", name="uq_quality_evaluation_inspection_sequence"
        ),
        CheckConstraint("sequence_no >= 1", name="sequence_positive"),
        CheckConstraint("physical_net_load > 0", name="net_load_positive"),
        CheckConstraint(
            "physical_net_load_unit_code = 'KG'",
            name="net_load_unit_allowed",
        ),
        CheckConstraint("total_deduction >= 0", name="deduction_non_negative"),
        CheckConstraint("quality_adjusted_quantity >= 0", name="adjusted_non_negative"),
        CheckConstraint(
            "total_deduction <= physical_net_load",
            name="deduction_within_net_load",
        ),
        CheckConstraint(
            "quality_adjusted_quantity = physical_net_load - total_deduction",
            name="adjusted_consistent",
        ),
        CheckConstraint(
            "recommendation IN ('accepted','conditionally_accepted','rejected','requires_review')",
            name="recommendation_allowed",
        ),
        CheckConstraint("jsonb_typeof(warnings) = 'array'", name="warnings_array"),
        CheckConstraint("jsonb_typeof(inputs) = 'object'", name="inputs_object"),
        CheckConstraint(
            "jsonb_typeof(specification_snapshot) = 'object'",
            name="snapshot_object",
        ),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_quality_evaluation_organization",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["org.branch.organization_id", "org.branch.id"],
            name="fk_quality_evaluation_branch_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "inspection_id"],
            [
                "procurement.quality_inspection.organization_id",
                "procurement.quality_inspection.branch_id",
                "procurement.quality_inspection.id",
            ],
            name="fk_quality_evaluation_inspection_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "specification_id"],
            [
                "procurement.quality_specification.organization_id",
                "procurement.quality_specification.id",
            ],
            name="fk_quality_evaluation_specification_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["calculated_by_id"],
            ["iam.user.id"],
            name="fk_quality_evaluation_calculated_by",
            ondelete="RESTRICT",
        ),
        Index("ix_quality_evaluation_inspection", "organization_id", "inspection_id"),
        Index(
            "ix_quality_evaluation_org_branch_calculated",
            "organization_id",
            "branch_id",
            "calculated_at",
        ),
        Index("ix_quality_evaluation_specification", "organization_id", "specification_id"),
        {"schema": "procurement"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    branch_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    inspection_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    sequence_no: Mapped[int] = mapped_column(Integer, nullable=False)
    specification_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    physical_net_load: Mapped[Decimal] = mapped_column(Numeric(18, 12), nullable=False)
    physical_net_load_unit_code: Mapped[str] = mapped_column(
        String(20), nullable=False, default="KG", server_default="KG"
    )
    total_deduction: Mapped[Decimal] = mapped_column(Numeric(18, 12), nullable=False)
    quality_adjusted_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 12), nullable=False)
    recommendation: Mapped[str] = mapped_column(String(32), nullable=False)
    mandatory_rejection: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    warnings: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    calculation_version: Mapped[str] = mapped_column(String(32), nullable=False)
    inputs: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    specification_snapshot: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    calculated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    calculated_by_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)


class QualityEvaluationDeduction(Base):
    __tablename__ = "quality_evaluation_deduction"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_quality_evaluation_deduction_org_id"),
        UniqueConstraint(
            "evaluation_id",
            "sequence_no",
            name="uq_quality_evaluation_deduction_sequence",
        ),
        UniqueConstraint(
            "evaluation_id",
            "rule_key",
            name="uq_quality_evaluation_deduction_rule",
        ),
        CheckConstraint("sequence_no >= 1", name="sequence_positive"),
        CheckConstraint("policy_version >= 1", name="policy_version_positive"),
        CheckConstraint("basis_quantity >= 0", name="basis_non_negative"),
        CheckConstraint("deduction_amount >= 0", name="deduction_non_negative"),
        CheckConstraint(
            "unrounded_amount ~ '^[0-9]+(\\.[0-9]+)?$'",
            name="unrounded_format",
        ),
        CheckConstraint(
            "affects IN ('commercial_quantity','both')",
            name="affects_allowed",
        ),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_quality_evaluation_deduction_organization",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "evaluation_id"],
            [
                "procurement.quality_evaluation.organization_id",
                "procurement.quality_evaluation.id",
            ],
            name="fk_quality_evaluation_deduction_evaluation_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "policy_id"],
            ["procurement.deduction_policy.organization_id", "procurement.deduction_policy.id"],
            name="fk_quality_evaluation_deduction_policy_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "parameter_id"],
            ["procurement.quality_parameter.organization_id", "procurement.quality_parameter.id"],
            name="fk_quality_evaluation_deduction_parameter_org",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_quality_evaluation_deduction_evaluation",
            "organization_id",
            "evaluation_id",
        ),
        Index(
            "ix_quality_evaluation_deduction_policy",
            "organization_id",
            "policy_id",
        ),
        {"schema": "procurement"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    evaluation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    sequence_no: Mapped[int] = mapped_column(Integer, nullable=False)
    rule_key: Mapped[str] = mapped_column(String(128), nullable=False)
    policy_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    policy_code: Mapped[str] = mapped_column(String(40), nullable=False)
    policy_version: Mapped[int] = mapped_column(Integer, nullable=False)
    policy_type: Mapped[str] = mapped_column(String(40), nullable=False)
    parameter_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    calculation_basis: Mapped[str] = mapped_column(String(32), nullable=False)
    basis_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 12), nullable=False)
    unrounded_amount: Mapped[str] = mapped_column(Text, nullable=False)
    deduction_amount: Mapped[Decimal] = mapped_column(Numeric(18, 12), nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    affects: Mapped[str] = mapped_column(String(24), nullable=False)


class QualityDecision(Base):
    __tablename__ = "quality_decision"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_quality_decision_org_id"),
        UniqueConstraint(
            "organization_id", "branch_id", "id", name="uq_quality_decision_branch_id"
        ),
        UniqueConstraint("inspection_id", name="uq_quality_decision_inspection"),
        CheckConstraint(
            "outcome IN ('accepted','conditionally_accepted','rejected','requires_review')",
            name="outcome_allowed",
        ),
        CheckConstraint(
            "calculated_recommendation IN ('accepted','conditionally_accepted',"
            "'rejected','requires_review')",
            name="recommendation_allowed",
        ),
        CheckConstraint(
            "NOT is_override OR "
            "(override_reason IS NOT NULL AND override_authorized_by_id IS NOT NULL "
            "AND override_authorized_at IS NOT NULL)",
            name="override_fields",
        ),
        CheckConstraint(
            "is_authoritative OR superseded_at IS NOT NULL",
            name="superseded_fields",
        ),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_quality_decision_organization",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["org.branch.organization_id", "org.branch.id"],
            name="fk_quality_decision_branch_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "inspection_id"],
            [
                "procurement.quality_inspection.organization_id",
                "procurement.quality_inspection.branch_id",
                "procurement.quality_inspection.id",
            ],
            name="fk_quality_decision_inspection_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "evaluation_id"],
            [
                "procurement.quality_evaluation.organization_id",
                "procurement.quality_evaluation.id",
            ],
            name="fk_quality_decision_evaluation_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "weighbridge_ticket_id"],
            [
                "procurement.weighbridge_ticket.organization_id",
                "procurement.weighbridge_ticket.branch_id",
                "procurement.weighbridge_ticket.id",
            ],
            name="fk_quality_decision_ticket_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["decided_by_id"],
            ["iam.user.id"],
            name="fk_quality_decision_decided_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["override_authorized_by_id"],
            ["iam.user.id"],
            name="fk_quality_decision_override_by",
            ondelete="RESTRICT",
        ),
        Index("ix_quality_decision_org_outcome", "organization_id", "outcome"),
        Index("ix_quality_decision_ticket", "organization_id", "weighbridge_ticket_id"),
        Index("ix_quality_decision_inspection", "organization_id", "inspection_id"),
        Index("ix_quality_decision_org_decided", "organization_id", "decided_at"),
        Index(
            "uq_quality_decision_authoritative_ticket",
            "organization_id",
            "weighbridge_ticket_id",
            unique=True,
            postgresql_where=text("is_authoritative"),
        ),
        {"schema": "procurement"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    branch_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    inspection_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    evaluation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    weighbridge_ticket_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    outcome: Mapped[str] = mapped_column(String(32), nullable=False)
    calculated_recommendation: Mapped[str] = mapped_column(String(32), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_override: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    override_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    override_authorized_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    override_authorized_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    is_authoritative: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    superseded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decided_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    decided_by_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
