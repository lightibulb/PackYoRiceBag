"""P3.5 procurement reconciliation and settlement ORM models.

Schema: procurement. CheckConstraint names are SUFFIXES; Base metadata expands
them to ck_<table>_<suffix>, matching migration 0044. Composite FKs bind every
child to parents in the same organization/branch. No relationships are declared.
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


class Reconciliation(Base):
    __tablename__ = "reconciliation"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_reconciliation_org_id"),
        UniqueConstraint("organization_id", "branch_id", "id", name="uq_reconciliation_branch_id"),
        UniqueConstraint(
            "organization_id", "reconciliation_number", name="uq_reconciliation_org_number"
        ),
        CheckConstraint(
            "status IN ('draft','calculated','approved','cancelled','superseded')",
            name="status_allowed",
        ),
        CheckConstraint(
            "scope_type IN ('purchase_order','contract')",
            name="scope_allowed",
        ),
        CheckConstraint(
            "(scope_type = 'purchase_order' AND purchase_order_id IS NOT NULL) OR "
            "(scope_type = 'contract' AND contract_id IS NOT NULL "
            "AND purchase_order_id IS NULL)",
            name="scope_target",
        ),
        CheckConstraint("currency ~ '^[A-Z]{3}$'", name="currency_format"),
        CheckConstraint("version >= 0", name="version_non_negative"),
        CheckConstraint(
            "(approved_at IS NULL) = (approved_by_id IS NULL)",
            name="approved_pair",
        ),
        CheckConstraint(
            "status NOT IN ('approved','superseded') OR "
            "(approved_at IS NOT NULL AND approved_by_id IS NOT NULL "
            "AND approved_calculation_id IS NOT NULL)",
            name="approved_fields",
        ),
        CheckConstraint(
            "status IN ('approved','superseded') OR "
            "(approved_at IS NULL AND approved_by_id IS NULL "
            "AND approved_calculation_id IS NULL)",
            name="approved_only_approved_states",
        ),
        CheckConstraint(
            "(cancelled_at IS NULL) = (cancelled_by_id IS NULL)",
            name="cancelled_pair",
        ),
        CheckConstraint(
            "status <> 'cancelled' OR "
            "(cancelled_at IS NOT NULL AND cancelled_by_id IS NOT NULL "
            "AND cancel_reason IS NOT NULL)",
            name="cancelled_fields",
        ),
        CheckConstraint(
            "status = 'cancelled' OR "
            "(cancelled_at IS NULL AND cancelled_by_id IS NULL "
            "AND cancel_reason IS NULL)",
            name="cancel_only_cancelled",
        ),
        CheckConstraint(
            "(superseded_at IS NULL) = (superseded_by_id IS NULL)",
            name="superseded_pair",
        ),
        CheckConstraint(
            "status <> 'superseded' OR "
            "(superseded_at IS NOT NULL AND superseded_by_id IS NOT NULL "
            "AND supersede_reason IS NOT NULL "
            "AND superseded_by_reconciliation_id IS NOT NULL)",
            name="superseded_fields",
        ),
        CheckConstraint(
            "status = 'superseded' OR "
            "(superseded_at IS NULL AND superseded_by_id IS NULL "
            "AND supersede_reason IS NULL "
            "AND superseded_by_reconciliation_id IS NULL)",
            name="supersede_only_superseded",
        ),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_reconciliation_organization",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["org.branch.organization_id", "org.branch.id"],
            name="fk_reconciliation_branch_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "supplier_party_id"],
            ["mdm.party.organization_id", "mdm.party.id"],
            name="fk_reconciliation_supplier_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "contract_id"],
            ["procurement.contract.organization_id", "procurement.contract.id"],
            name="fk_reconciliation_contract_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "purchase_order_id"],
            ["procurement.purchase_order.organization_id", "procurement.purchase_order.id"],
            name="fk_reconciliation_purchase_order_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "approved_calculation_id"],
            [
                "procurement.reconciliation_calculation.organization_id",
                "procurement.reconciliation_calculation.id",
            ],
            name="fk_reconciliation_approved_calculation_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "superseded_by_reconciliation_id"],
            ["procurement.reconciliation.organization_id", "procurement.reconciliation.id"],
            name="fk_reconciliation_superseded_by_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["created_by_id"],
            ["iam.user.id"],
            name="fk_reconciliation_created_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["updated_by_id"],
            ["iam.user.id"],
            name="fk_reconciliation_updated_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["approved_by_id"],
            ["iam.user.id"],
            name="fk_reconciliation_approved_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["cancelled_by_id"],
            ["iam.user.id"],
            name="fk_reconciliation_cancelled_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["superseded_by_id"],
            ["iam.user.id"],
            name="fk_reconciliation_superseded_by",
            ondelete="RESTRICT",
        ),
        Index("ix_reconciliation_org_status", "organization_id", "status"),
        Index("ix_reconciliation_org_supplier", "organization_id", "supplier_party_id"),
        Index(
            "ix_reconciliation_org_branch_status",
            "organization_id",
            "branch_id",
            "status",
        ),
        Index("ix_reconciliation_org_contract", "organization_id", "contract_id"),
        Index(
            "ix_reconciliation_org_purchase_order",
            "organization_id",
            "purchase_order_id",
        ),
        Index("ix_reconciliation_org_date", "organization_id", "reconciliation_date"),
        Index(
            "uq_reconciliation_live_po",
            "organization_id",
            "purchase_order_id",
            unique=True,
            postgresql_where=text(
                "scope_type = 'purchase_order' AND status IN ('draft','calculated')"
            ),
        ),
        Index(
            "uq_reconciliation_live_contract",
            "organization_id",
            "contract_id",
            unique=True,
            postgresql_where=text("scope_type = 'contract' AND status IN ('draft','calculated')"),
        ),
        Index(
            "uq_reconciliation_approved_po",
            "organization_id",
            "purchase_order_id",
            unique=True,
            postgresql_where=text("scope_type = 'purchase_order' AND status = 'approved'"),
        ),
        Index(
            "uq_reconciliation_approved_contract",
            "organization_id",
            "contract_id",
            unique=True,
            postgresql_where=text("scope_type = 'contract' AND status = 'approved'"),
        ),
        Index(
            "uq_reconciliation_superseded_by",
            "organization_id",
            "superseded_by_reconciliation_id",
            unique=True,
            postgresql_where=text("superseded_by_reconciliation_id IS NOT NULL"),
        ),
        {"schema": "procurement"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    branch_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    reconciliation_number: Mapped[str] = mapped_column(String(64), nullable=False)
    scope_type: Mapped[str] = mapped_column(String(24), nullable=False)
    supplier_party_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    contract_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    purchase_order_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="draft", server_default="draft"
    )
    reconciliation_date: Mapped[date] = mapped_column(Date, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    approved_calculation_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    cancel_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    superseded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    superseded_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    supersede_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    superseded_by_reconciliation_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    created_by_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    updated_by_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)


class ReconciliationCalculation(Base):
    __tablename__ = "reconciliation_calculation"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_reconciliation_calculation_org_id"),
        UniqueConstraint(
            "organization_id",
            "branch_id",
            "id",
            name="uq_reconciliation_calculation_branch_id",
        ),
        UniqueConstraint(
            "reconciliation_id",
            "version_no",
            name="uq_reconciliation_calculation_version",
        ),
        CheckConstraint("version_no >= 1", name="version_positive"),
        CheckConstraint("length(source_fingerprint) = 64", name="fingerprint_length"),
        CheckConstraint("currency ~ '^[A-Z]{3}$'", name="currency_format"),
        CheckConstraint("gross_commercial_amount >= 0", name="gross_non_negative"),
        CheckConstraint("approved_adjustment_amount >= 0", name="adjustment_non_negative"),
        CheckConstraint("proposed_payable_amount >= 0", name="payable_non_negative"),
        CheckConstraint(
            "approved_adjustment_amount = gross_commercial_amount - proposed_payable_amount",
            name="adjustment_consistent",
        ),
        CheckConstraint("jsonb_typeof(source_snapshot) = 'object'", name="snapshot_object"),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_reconciliation_calculation_organization",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["org.branch.organization_id", "org.branch.id"],
            name="fk_reconciliation_calculation_branch_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "reconciliation_id"],
            [
                "procurement.reconciliation.organization_id",
                "procurement.reconciliation.branch_id",
                "procurement.reconciliation.id",
            ],
            name="fk_reconciliation_calculation_reconciliation_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "supplier_party_id"],
            ["mdm.party.organization_id", "mdm.party.id"],
            name="fk_reconciliation_calculation_supplier_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "contract_id"],
            ["procurement.contract.organization_id", "procurement.contract.id"],
            name="fk_reconciliation_calculation_contract_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "purchase_order_id"],
            ["procurement.purchase_order.organization_id", "procurement.purchase_order.id"],
            name="fk_reconciliation_calculation_purchase_order_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["calculated_by_id"],
            ["iam.user.id"],
            name="fk_reconciliation_calculation_calculated_by",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_reconciliation_calculation_org_created",
            "organization_id",
            "calculated_at",
        ),
        {"schema": "procurement"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    branch_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    reconciliation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    supplier_party_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    contract_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    purchase_order_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    source_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    gross_commercial_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    approved_adjustment_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    proposed_payable_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    source_snapshot: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    calculated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    calculated_by_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ReconciliationLine(Base):
    __tablename__ = "reconciliation_line"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_reconciliation_line_org_id"),
        UniqueConstraint(
            "calculation_id",
            "line_sequence",
            name="uq_reconciliation_line_calculation_sequence",
        ),
        CheckConstraint(
            "line_type IN ('purchase_order_line','contract_line')",
            name="line_type_allowed",
        ),
        CheckConstraint("line_sequence >= 1", name="sequence_positive"),
        CheckConstraint("dimension_code = 'mass'", name="dimension_allowed"),
        CheckConstraint("currency ~ '^[A-Z]{3}$'", name="currency_format"),
        CheckConstraint("contracted_quantity > 0", name="contracted_positive"),
        CheckConstraint("unit_factor_snapshot > 0", name="unit_factor_positive"),
        CheckConstraint("price_basis_quantity > 0", name="basis_quantity_positive"),
        CheckConstraint(
            "price_basis_unit_factor_snapshot > 0",
            name="basis_factor_positive",
        ),
        CheckConstraint("unit_price > 0", name="price_positive"),
        CheckConstraint(
            "quantity_tolerance_percent IS NULL OR "
            "(quantity_tolerance_percent >= 0 AND quantity_tolerance_percent <= 100)",
            name="tolerance_allowed",
        ),
        CheckConstraint("contracted_quantity_kg > 0", name="contracted_kg_positive"),
        CheckConstraint("allowed_quantity_kg > 0", name="allowed_kg_positive"),
        CheckConstraint("weighed_quantity_kg >= 0", name="weighed_non_negative"),
        CheckConstraint("inspected_quantity_kg >= 0", name="inspected_non_negative"),
        CheckConstraint("accepted_physical_quantity_kg >= 0", name="accepted_non_negative"),
        CheckConstraint("posted_inventory_quantity_kg >= 0", name="inventory_non_negative"),
        CheckConstraint("commercial_payable_quantity_kg >= 0", name="payable_qty_non_negative"),
        CheckConstraint("quality_deduction_quantity_kg >= 0", name="deduction_qty_non_negative"),
        CheckConstraint(
            "commercial_payable_quantity_kg <= accepted_physical_quantity_kg",
            name="payable_within_accepted",
        ),
        CheckConstraint(
            "remaining_contractual_quantity_kg >= 0",
            name="remaining_non_negative",
        ),
        CheckConstraint("outstanding_quantity_kg >= 0", name="outstanding_non_negative"),
        CheckConstraint("over_received_quantity_kg >= 0", name="over_received_non_negative"),
        CheckConstraint("reversed_quantity_kg >= 0", name="reversed_non_negative"),
        CheckConstraint("gross_commercial_amount >= 0", name="gross_non_negative"),
        CheckConstraint("approved_adjustment_amount >= 0", name="adjustment_non_negative"),
        CheckConstraint("proposed_payable_amount >= 0", name="payable_non_negative"),
        CheckConstraint(
            "approved_adjustment_amount = gross_commercial_amount - proposed_payable_amount",
            name="adjustment_consistent",
        ),
        CheckConstraint(
            "jsonb_typeof(pricing_snapshot) = 'object'", name="pricing_snapshot_object"
        ),
        CheckConstraint(
            "jsonb_typeof(adjustment_snapshot) = 'array'",
            name="adjustment_snapshot_array",
        ),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_reconciliation_line_organization",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["org.branch.organization_id", "org.branch.id"],
            name="fk_reconciliation_line_branch_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "calculation_id"],
            [
                "procurement.reconciliation_calculation.organization_id",
                "procurement.reconciliation_calculation.branch_id",
                "procurement.reconciliation_calculation.id",
            ],
            name="fk_reconciliation_line_calculation_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "product_id"],
            ["mdm.product.organization_id", "mdm.product.id"],
            name="fk_reconciliation_line_product_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "product_variant_id"],
            ["mdm.product_variant.organization_id", "mdm.product_variant.id"],
            name="fk_reconciliation_line_variant_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "contract_line_id"],
            ["procurement.contract_line.organization_id", "procurement.contract_line.id"],
            name="fk_reconciliation_line_contract_line_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "purchase_order_line_id"],
            [
                "procurement.purchase_order_line.organization_id",
                "procurement.purchase_order_line.id",
            ],
            name="fk_reconciliation_line_po_line_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "unit_id"],
            ["mdm.unit_of_measure.organization_id", "mdm.unit_of_measure.id"],
            name="fk_reconciliation_line_unit_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "price_basis_unit_id"],
            ["mdm.unit_of_measure.organization_id", "mdm.unit_of_measure.id"],
            name="fk_reconciliation_line_basis_unit_org",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_reconciliation_line_org_product",
            "organization_id",
            "product_id",
        ),
        Index(
            "ix_reconciliation_line_contract_line",
            "organization_id",
            "contract_line_id",
        ),
        Index(
            "ix_reconciliation_line_po_line",
            "organization_id",
            "purchase_order_line_id",
        ),
        {"schema": "procurement"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    branch_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    calculation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    line_sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    line_type: Mapped[str] = mapped_column(String(24), nullable=False)
    line_number: Mapped[int] = mapped_column(Integer, nullable=False)
    product_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    product_variant_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    contract_line_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    purchase_order_line_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    contracted_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    unit_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    unit_code_snapshot: Mapped[str] = mapped_column(String(20), nullable=False)
    unit_factor_snapshot: Mapped[Decimal] = mapped_column(Numeric(24, 12), nullable=False)
    price_basis_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    price_basis_unit_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    price_basis_unit_code_snapshot: Mapped[str] = mapped_column(String(20), nullable=False)
    price_basis_unit_factor_snapshot: Mapped[Decimal] = mapped_column(
        Numeric(24, 12), nullable=False
    )
    dimension_code: Mapped[str] = mapped_column(String(20), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    quantity_tolerance_percent: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    contracted_quantity_kg: Mapped[Decimal] = mapped_column(Numeric(18, 12), nullable=False)
    allowed_quantity_kg: Mapped[Decimal] = mapped_column(Numeric(18, 12), nullable=False)
    weighed_quantity_kg: Mapped[Decimal] = mapped_column(Numeric(18, 12), nullable=False)
    inspected_quantity_kg: Mapped[Decimal] = mapped_column(Numeric(18, 12), nullable=False)
    accepted_physical_quantity_kg: Mapped[Decimal] = mapped_column(Numeric(18, 12), nullable=False)
    posted_inventory_quantity_kg: Mapped[Decimal] = mapped_column(Numeric(18, 12), nullable=False)
    commercial_payable_quantity_kg: Mapped[Decimal] = mapped_column(Numeric(18, 12), nullable=False)
    quality_deduction_quantity_kg: Mapped[Decimal] = mapped_column(Numeric(18, 12), nullable=False)
    remaining_contractual_quantity_kg: Mapped[Decimal] = mapped_column(
        Numeric(18, 12), nullable=False
    )
    outstanding_quantity_kg: Mapped[Decimal] = mapped_column(Numeric(18, 12), nullable=False)
    over_received_quantity_kg: Mapped[Decimal] = mapped_column(Numeric(18, 12), nullable=False)
    reversed_quantity_kg: Mapped[Decimal] = mapped_column(Numeric(18, 12), nullable=False)
    gross_commercial_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    approved_adjustment_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    proposed_payable_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    pricing_snapshot: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    adjustment_snapshot: Mapped[list[dict[str, object]]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ReconciliationReceipt(Base):
    __tablename__ = "reconciliation_receipt"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_reconciliation_receipt_org_id"),
        UniqueConstraint(
            "calculation_id",
            "receipt_id",
            name="uq_reconciliation_receipt_calculation_receipt",
        ),
        CheckConstraint("weighed_quantity_kg >= 0", name="weighed_non_negative"),
        CheckConstraint("accepted_physical_quantity_kg >= 0", name="accepted_non_negative"),
        CheckConstraint("posted_inventory_quantity_kg >= 0", name="inventory_non_negative"),
        CheckConstraint("commercial_payable_quantity_kg >= 0", name="payable_qty_non_negative"),
        CheckConstraint("quality_deduction_quantity_kg >= 0", name="deduction_qty_non_negative"),
        CheckConstraint(
            "commercial_payable_quantity_kg <= accepted_physical_quantity_kg",
            name="payable_within_accepted",
        ),
        CheckConstraint("jsonb_typeof(source_snapshot) = 'object'", name="snapshot_object"),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_reconciliation_receipt_organization",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["org.branch.organization_id", "org.branch.id"],
            name="fk_reconciliation_receipt_branch_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "calculation_id"],
            [
                "procurement.reconciliation_calculation.organization_id",
                "procurement.reconciliation_calculation.branch_id",
                "procurement.reconciliation_calculation.id",
            ],
            name="fk_reconciliation_receipt_calculation_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "receipt_id"],
            ["procurement.purchase_receipt.organization_id", "procurement.purchase_receipt.id"],
            name="fk_reconciliation_receipt_purchase_receipt_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "supplier_party_id"],
            ["mdm.party.organization_id", "mdm.party.id"],
            name="fk_reconciliation_receipt_supplier_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "product_id"],
            ["mdm.product.organization_id", "mdm.product.id"],
            name="fk_reconciliation_receipt_product_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "product_variant_id"],
            ["mdm.product_variant.organization_id", "mdm.product_variant.id"],
            name="fk_reconciliation_receipt_variant_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "contract_id"],
            ["procurement.contract.organization_id", "procurement.contract.id"],
            name="fk_reconciliation_receipt_contract_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "purchase_order_id"],
            ["procurement.purchase_order.organization_id", "procurement.purchase_order.id"],
            name="fk_reconciliation_receipt_purchase_order_org",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_reconciliation_receipt_org_receipt",
            "organization_id",
            "receipt_id",
        ),
        Index(
            "ix_reconciliation_receipt_org_po_line",
            "organization_id",
            "purchase_order_line_id",
        ),
        {"schema": "procurement"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    branch_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    calculation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    receipt_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    receipt_number: Mapped[str] = mapped_column(String(64), nullable=False)
    receipt_date: Mapped[date] = mapped_column(Date, nullable=False)
    supplier_party_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    product_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    product_variant_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    contract_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    purchase_order_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    purchase_order_line_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    contract_line_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    gate_entry_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    weighbridge_ticket_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    quality_inspection_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    quality_decision_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    quality_evaluation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    specification_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    weighed_quantity_kg: Mapped[Decimal] = mapped_column(Numeric(18, 12), nullable=False)
    accepted_physical_quantity_kg: Mapped[Decimal] = mapped_column(Numeric(18, 12), nullable=False)
    posted_inventory_quantity_kg: Mapped[Decimal] = mapped_column(Numeric(18, 12), nullable=False)
    commercial_payable_quantity_kg: Mapped[Decimal] = mapped_column(Numeric(18, 12), nullable=False)
    quality_deduction_quantity_kg: Mapped[Decimal] = mapped_column(Numeric(18, 12), nullable=False)
    source_evidence_valid: Mapped[bool] = mapped_column(Boolean, nullable=False)
    source_snapshot: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ReconciliationAdjustment(Base):
    __tablename__ = "reconciliation_adjustment"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_reconciliation_adjustment_org_id"),
        UniqueConstraint(
            "calculation_id",
            "receipt_id",
            "sequence_no",
            "rule_key",
            name="uq_reconciliation_adjustment_rule",
        ),
        CheckConstraint("sequence_no >= 1", name="sequence_positive"),
        CheckConstraint("policy_version >= 1", name="policy_version_positive"),
        CheckConstraint("basis_quantity >= 0", name="basis_non_negative"),
        CheckConstraint("deduction_quantity >= 0", name="deduction_non_negative"),
        CheckConstraint("length(rule_key) > 0", name="rule_key_not_empty"),
        CheckConstraint("affects IN ('commercial_quantity','both')", name="affects_allowed"),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_reconciliation_adjustment_organization",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["org.branch.organization_id", "org.branch.id"],
            name="fk_reconciliation_adjustment_branch_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "calculation_id"],
            [
                "procurement.reconciliation_calculation.organization_id",
                "procurement.reconciliation_calculation.branch_id",
                "procurement.reconciliation_calculation.id",
            ],
            name="fk_reconciliation_adjustment_calculation_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "calculation_line_id"],
            [
                "procurement.reconciliation_line.organization_id",
                "procurement.reconciliation_line.id",
            ],
            name="fk_reconciliation_adjustment_line_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "receipt_id"],
            ["procurement.purchase_receipt.organization_id", "procurement.purchase_receipt.id"],
            name="fk_reconciliation_adjustment_receipt_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "evaluation_id"],
            ["procurement.quality_evaluation.organization_id", "procurement.quality_evaluation.id"],
            name="fk_reconciliation_adjustment_evaluation_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "policy_id"],
            ["procurement.deduction_policy.organization_id", "procurement.deduction_policy.id"],
            name="fk_reconciliation_adjustment_policy_org",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_reconciliation_adjustment_org_receipt",
            "organization_id",
            "receipt_id",
        ),
        {"schema": "procurement"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    branch_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    calculation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    calculation_line_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    receipt_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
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
    deduction_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 12), nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    affects: Mapped[str] = mapped_column(String(24), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ReconciliationDiscrepancy(Base):
    __tablename__ = "reconciliation_discrepancy"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_reconciliation_discrepancy_org_id"),
        UniqueConstraint(
            "calculation_id",
            "discrepancy_key",
            name="uq_reconciliation_discrepancy_key",
        ),
        CheckConstraint("length(discrepancy_key) > 0", name="key_not_empty"),
        CheckConstraint("value_kind IN ('numeric','text')", name="value_kind_allowed"),
        CheckConstraint(
            "value_kind <> 'numeric' OR (value_unit IS NOT NULL AND "
            "(expected_value IS NULL OR "
            "expected_value ~ '^-?[0-9]+(\\.[0-9]+)?$') AND "
            "(actual_value IS NULL OR "
            "actual_value ~ '^-?[0-9]+(\\.[0-9]+)?$') AND "
            "(difference IS NULL OR "
            "difference ~ '^-?[0-9]+(\\.[0-9]+)?$'))",
            name="numeric_format",
        ),
        CheckConstraint(
            "discrepancy_type IN ('under_receipt','over_receipt',"
            "'over_receipt_within_tolerance','contract_price_mismatch',"
            "'quality_receipt_mismatch','source_evidence_invalid',"
            "'supplier_mismatch','product_mismatch','currency_mismatch',"
            "'receipt_inventory_mismatch','unit_conversion_invalid',"
            "'missing_source_evidence','reversed_receipt_excluded',"
            "'duplicate_deduction','calculation_inconsistency',"
            "'receipt_line_mismatch')",
            name="type_allowed",
        ),
        CheckConstraint("severity IN ('info','warning','blocking')", name="severity_allowed"),
        CheckConstraint("status IN ('open','resolved','superseded')", name="status_allowed"),
        CheckConstraint("length(description) > 0", name="description_not_empty"),
        CheckConstraint("version >= 0", name="version_non_negative"),
        CheckConstraint(
            "status <> 'resolved' OR "
            "(resolved_at IS NOT NULL AND resolved_by_id IS NOT NULL "
            "AND resolution_reason IS NOT NULL)",
            name="resolved_fields",
        ),
        CheckConstraint(
            "status = 'resolved' OR "
            "(resolved_at IS NULL AND resolved_by_id IS NULL "
            "AND resolution_reason IS NULL "
            "AND resolution_evidence_reference IS NULL)",
            name="resolved_only_resolved",
        ),
        CheckConstraint(
            "status <> 'superseded' OR "
            "(superseded_at IS NOT NULL AND superseded_by_calculation_id IS NOT NULL)",
            name="superseded_fields",
        ),
        CheckConstraint(
            "status = 'superseded' OR "
            "(superseded_at IS NULL AND superseded_by_calculation_id IS NULL)",
            name="superseded_only_superseded",
        ),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_reconciliation_discrepancy_organization",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["org.branch.organization_id", "org.branch.id"],
            name="fk_reconciliation_discrepancy_branch_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "reconciliation_id"],
            [
                "procurement.reconciliation.organization_id",
                "procurement.reconciliation.branch_id",
                "procurement.reconciliation.id",
            ],
            name="fk_reconciliation_discrepancy_reconciliation_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "calculation_id"],
            [
                "procurement.reconciliation_calculation.organization_id",
                "procurement.reconciliation_calculation.branch_id",
                "procurement.reconciliation_calculation.id",
            ],
            name="fk_reconciliation_discrepancy_calculation_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "calculation_line_id"],
            [
                "procurement.reconciliation_line.organization_id",
                "procurement.reconciliation_line.id",
            ],
            name="fk_reconciliation_discrepancy_line_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "source_receipt_id"],
            ["procurement.purchase_receipt.organization_id", "procurement.purchase_receipt.id"],
            name="fk_reconciliation_discrepancy_receipt_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "superseded_by_calculation_id"],
            [
                "procurement.reconciliation_calculation.organization_id",
                "procurement.reconciliation_calculation.id",
            ],
            name="fk_reconciliation_discrepancy_superseded_calc_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["resolved_by_id"],
            ["iam.user.id"],
            name="fk_reconciliation_discrepancy_resolved_by",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_reconciliation_discrepancy_org_reconciliation_status",
            "organization_id",
            "reconciliation_id",
            "status",
        ),
        Index(
            "ix_reconciliation_discrepancy_org_calculation_severity",
            "organization_id",
            "calculation_id",
            "severity",
        ),
        Index(
            "ix_reconciliation_discrepancy_org_receipt",
            "organization_id",
            "source_receipt_id",
        ),
        {"schema": "procurement"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    branch_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    reconciliation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    calculation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    calculation_line_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    source_receipt_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    discrepancy_key: Mapped[str] = mapped_column(String(200), nullable=False)
    discrepancy_type: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    expected_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    actual_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    difference: Mapped[str | None] = mapped_column(Text, nullable=True)
    value_unit: Mapped[str | None] = mapped_column(String(20), nullable=True)
    value_kind: Mapped[str] = mapped_column(
        String(16), nullable=False, default="text", server_default="text"
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="open", server_default="open"
    )
    resolution_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolution_evidence_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    superseded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    superseded_by_calculation_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class SettlementPreparation(Base):
    __tablename__ = "settlement_preparation"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_settlement_preparation_org_id"),
        UniqueConstraint(
            "organization_id",
            "preparation_number",
            name="uq_settlement_preparation_org_number",
        ),
        CheckConstraint("length(preparation_number) > 0", name="number_not_empty"),
        CheckConstraint("status IN ('prepared','cancelled')", name="status_allowed"),
        CheckConstraint("currency ~ '^[A-Z]{3}$'", name="currency_format"),
        CheckConstraint("gross_commercial_amount >= 0", name="gross_non_negative"),
        CheckConstraint("approved_adjustment_amount >= 0", name="adjustment_non_negative"),
        CheckConstraint("proposed_payable_amount >= 0", name="payable_non_negative"),
        CheckConstraint(
            "approved_adjustment_amount = gross_commercial_amount - proposed_payable_amount",
            name="adjustment_consistent",
        ),
        CheckConstraint("jsonb_typeof(supporting_snapshot) = 'object'", name="snapshot_object"),
        CheckConstraint("version >= 0", name="version_non_negative"),
        CheckConstraint(
            "(cancelled_at IS NULL) = (cancelled_by_id IS NULL)",
            name="cancelled_pair",
        ),
        CheckConstraint(
            "status <> 'cancelled' OR "
            "(cancelled_at IS NOT NULL AND cancelled_by_id IS NOT NULL "
            "AND cancel_reason IS NOT NULL)",
            name="cancelled_fields",
        ),
        CheckConstraint(
            "status = 'cancelled' OR "
            "(cancelled_at IS NULL AND cancelled_by_id IS NULL "
            "AND cancel_reason IS NULL)",
            name="cancel_only_cancelled",
        ),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_settlement_preparation_organization",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["org.branch.organization_id", "org.branch.id"],
            name="fk_settlement_preparation_branch_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "reconciliation_id"],
            [
                "procurement.reconciliation.organization_id",
                "procurement.reconciliation.branch_id",
                "procurement.reconciliation.id",
            ],
            name="fk_settlement_preparation_reconciliation_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "calculation_id"],
            [
                "procurement.reconciliation_calculation.organization_id",
                "procurement.reconciliation_calculation.branch_id",
                "procurement.reconciliation_calculation.id",
            ],
            name="fk_settlement_preparation_calculation_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "supplier_party_id"],
            ["mdm.party.organization_id", "mdm.party.id"],
            name="fk_settlement_preparation_supplier_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "contract_id"],
            ["procurement.contract.organization_id", "procurement.contract.id"],
            name="fk_settlement_preparation_contract_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "purchase_order_id"],
            ["procurement.purchase_order.organization_id", "procurement.purchase_order.id"],
            name="fk_settlement_preparation_purchase_order_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["approved_by_id"],
            ["iam.user.id"],
            name="fk_settlement_preparation_approved_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["prepared_by_id"],
            ["iam.user.id"],
            name="fk_settlement_preparation_prepared_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["cancelled_by_id"],
            ["iam.user.id"],
            name="fk_settlement_preparation_cancelled_by",
            ondelete="RESTRICT",
        ),
        Index("ix_settlement_preparation_org_status", "organization_id", "status"),
        Index(
            "ix_settlement_preparation_org_supplier",
            "organization_id",
            "supplier_party_id",
        ),
        Index(
            "ix_settlement_preparation_org_reconciliation",
            "organization_id",
            "reconciliation_id",
        ),
        Index(
            "ix_settlement_preparation_org_contract",
            "organization_id",
            "contract_id",
        ),
        Index(
            "ix_settlement_preparation_org_purchase_order",
            "organization_id",
            "purchase_order_id",
        ),
        Index(
            "ix_settlement_preparation_org_prepared",
            "organization_id",
            "prepared_at",
        ),
        Index(
            "uq_settlement_preparation_active_reconciliation",
            "organization_id",
            "reconciliation_id",
            unique=True,
            postgresql_where=text("status = 'prepared'"),
        ),
        Index(
            "uq_settlement_preparation_active_calculation",
            "organization_id",
            "calculation_id",
            unique=True,
            postgresql_where=text("status = 'prepared'"),
        ),
        {"schema": "procurement"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    branch_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    preparation_number: Mapped[str] = mapped_column(String(64), nullable=False)
    reconciliation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    calculation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    supplier_party_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    contract_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    purchase_order_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="prepared", server_default="prepared"
    )
    gross_commercial_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    approved_adjustment_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    proposed_payable_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    approved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    approved_by_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    supporting_snapshot: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    prepared_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    prepared_by_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    cancel_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
