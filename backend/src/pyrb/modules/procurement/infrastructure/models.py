"""Procurement ORM models (P3.1). Schema: procurement.

CheckConstraint names are SUFFIXES: Base metadata expands them to
ck_<table>_<suffix>, matching the explicit names created by migration 0036.
Composite FKs bind every child to a parent in the SAME organization (ADR-014).
No relationships are declared: explicit loading only.

Historical conversion stability: contract and purchase-order lines snapshot both
the unit code and the unit factor_to_canonical used when the commitment was
created/approved. Line amounts and calculation traces are server computed.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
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


class Contract(Base):
    __tablename__ = "contract"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_contract_org_id"),
        UniqueConstraint("organization_id", "branch_id", "id", name="uq_contract_branch_id"),
        UniqueConstraint("organization_id", "contract_number", name="uq_contract_org_number"),
        CheckConstraint(
            "status IN ('draft','pending_approval','approved','closed','cancelled')",
            name="status_allowed",
        ),
        CheckConstraint("currency ~ '^[A-Z]{3}$'", name="currency_format"),
        CheckConstraint("effective_date <= expiry_date", name="dates_order"),
        CheckConstraint("total_amount >= 0", name="total_non_negative"),
        CheckConstraint("revision >= 1", name="revision_positive"),
        CheckConstraint("version >= 0", name="version_non_negative"),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_contract_organization",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["org.branch.organization_id", "org.branch.id"],
            name="fk_contract_branch_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "supplier_party_id"],
            ["mdm.party.organization_id", "mdm.party.id"],
            name="fk_contract_supplier_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["created_by_id"],
            ["iam.user.id"],
            name="fk_contract_created_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["updated_by_id"],
            ["iam.user.id"],
            name="fk_contract_updated_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["submitted_by_id"],
            ["iam.user.id"],
            name="fk_contract_submitted_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["approved_by_id"],
            ["iam.user.id"],
            name="fk_contract_approved_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["cancelled_by_id"],
            ["iam.user.id"],
            name="fk_contract_cancelled_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["closed_by_id"],
            ["iam.user.id"],
            name="fk_contract_closed_by",
            ondelete="RESTRICT",
        ),
        Index("ix_contract_org_status", "organization_id", "status"),
        Index("ix_contract_org_supplier", "organization_id", "supplier_party_id"),
        Index("ix_contract_org_branch", "organization_id", "branch_id"),
        Index("ix_contract_org_date", "organization_id", "contract_date"),
        Index(
            "uq_contract_org_external_ref",
            "organization_id",
            "external_ref",
            unique=True,
            postgresql_where=text("external_ref IS NOT NULL"),
        ),
        {"schema": "procurement"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    branch_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    contract_number: Mapped[str] = mapped_column(String(64), nullable=False)
    supplier_party_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    contract_date: Mapped[date] = mapped_column(Date, nullable=False)
    effective_date: Mapped[date] = mapped_column(Date, nullable=False)
    expiry_date: Mapped[date] = mapped_column(Date, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="draft", server_default="draft"
    )
    external_ref: Mapped[str | None] = mapped_column(String(64), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    delivery_terms: Mapped[str | None] = mapped_column(Text, nullable=True)
    payment_terms: Mapped[str | None] = mapped_column(Text, nullable=True)
    commercial_terms: Mapped[str | None] = mapped_column(Text, nullable=True)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    total_amount: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False, default=0, server_default="0"
    )
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    submitted_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    cancel_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    close_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    created_by_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    updated_by_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)


class ContractLine(Base):
    __tablename__ = "contract_line"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_contract_line_org_id"),
        UniqueConstraint("contract_id", "line_number", name="uq_contract_line_number"),
        CheckConstraint("line_number >= 1", name="line_number_positive"),
        CheckConstraint("contracted_quantity > 0", name="quantity_positive"),
        CheckConstraint("price_basis_quantity > 0", name="basis_quantity_positive"),
        CheckConstraint("unit_price > 0", name="price_positive"),
        CheckConstraint("line_amount > 0", name="amount_positive"),
        CheckConstraint("unit_factor_snapshot > 0", name="unit_factor_positive"),
        CheckConstraint("price_basis_unit_factor_snapshot > 0", name="basis_factor_positive"),
        CheckConstraint(
            "quantity_tolerance_percent IS NULL OR "
            "(quantity_tolerance_percent >= 0 AND quantity_tolerance_percent <= 100)",
            name="tolerance_allowed",
        ),
        CheckConstraint(
            "delivery_window_start_date IS NULL OR delivery_window_end_date IS NULL "
            "OR delivery_window_start_date <= delivery_window_end_date",
            name="delivery_window_order",
        ),
        ForeignKeyConstraint(
            ["organization_id", "contract_id"],
            ["procurement.contract.organization_id", "procurement.contract.id"],
            name="fk_contract_line_contract_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "product_id"],
            ["mdm.product.organization_id", "mdm.product.id"],
            name="fk_contract_line_product_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "product_variant_id"],
            ["mdm.product_variant.organization_id", "mdm.product_variant.id"],
            name="fk_contract_line_variant_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "unit_id"],
            ["mdm.unit_of_measure.organization_id", "mdm.unit_of_measure.id"],
            name="fk_contract_line_unit_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "price_basis_unit_id"],
            ["mdm.unit_of_measure.organization_id", "mdm.unit_of_measure.id"],
            name="fk_contract_line_basis_unit_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["created_by_id"],
            ["iam.user.id"],
            name="fk_contract_line_created_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["updated_by_id"],
            ["iam.user.id"],
            name="fk_contract_line_updated_by",
            ondelete="RESTRICT",
        ),
        Index("ix_contract_line_contract_id", "contract_id"),
        Index("ix_contract_line_organization_id", "organization_id"),
        Index("ix_contract_line_product_id", "product_id"),
        Index("ix_contract_line_unit_id", "unit_id"),
        Index("ix_contract_line_basis_unit_id", "price_basis_unit_id"),
        Index("ix_contract_line_variant_id", "product_variant_id"),
        {"schema": "procurement"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    contract_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    line_number: Mapped[int] = mapped_column(Integer, nullable=False)
    product_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    product_variant_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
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
    delivery_window_start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    delivery_window_end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    commercial_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    line_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    calculation_trace: Mapped[dict[str, str]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    created_by_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    updated_by_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)


class ContractRevision(Base):
    __tablename__ = "contract_revision"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_contract_revision_org_id"),
        UniqueConstraint("contract_id", "revision_no", name="uq_contract_revision_number"),
        CheckConstraint("revision_no >= 1", name="revision_positive"),
        CheckConstraint("jsonb_typeof(snapshot) = 'object'", name="snapshot_object"),
        ForeignKeyConstraint(
            ["organization_id", "contract_id"],
            ["procurement.contract.organization_id", "procurement.contract.id"],
            name="fk_contract_revision_contract_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_contract_revision_organization",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["created_by_id"],
            ["iam.user.id"],
            name="fk_contract_revision_created_by",
            ondelete="RESTRICT",
        ),
        Index("ix_contract_revision_contract_id", "contract_id"),
        Index("ix_contract_revision_organization_id", "organization_id"),
        {"schema": "procurement"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    contract_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    revision_no: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class PurchaseOrder(Base):
    __tablename__ = "purchase_order"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_purchase_order_org_id"),
        UniqueConstraint("organization_id", "branch_id", "id", name="uq_purchase_order_branch_id"),
        UniqueConstraint("organization_id", "order_number", name="uq_purchase_order_org_number"),
        CheckConstraint(
            "status IN ('draft','pending_approval','approved','issued','cancelled')",
            name="status_allowed",
        ),
        CheckConstraint("currency ~ '^[A-Z]{3}$'", name="currency_format"),
        CheckConstraint("total_amount >= 0", name="total_non_negative"),
        CheckConstraint("version >= 0", name="version_non_negative"),
        CheckConstraint(
            "delivery_window_start_date IS NULL OR delivery_window_end_date IS NULL "
            "OR delivery_window_start_date <= delivery_window_end_date",
            name="delivery_window_order",
        ),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_purchase_order_organization",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["org.branch.organization_id", "org.branch.id"],
            name="fk_purchase_order_branch_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "supplier_party_id"],
            ["mdm.party.organization_id", "mdm.party.id"],
            name="fk_purchase_order_supplier_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "contract_id"],
            ["procurement.contract.organization_id", "procurement.contract.id"],
            name="fk_purchase_order_contract_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["created_by_id"],
            ["iam.user.id"],
            name="fk_purchase_order_created_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["updated_by_id"],
            ["iam.user.id"],
            name="fk_purchase_order_updated_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["submitted_by_id"],
            ["iam.user.id"],
            name="fk_purchase_order_submitted_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["approved_by_id"],
            ["iam.user.id"],
            name="fk_purchase_order_approved_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["cancelled_by_id"],
            ["iam.user.id"],
            name="fk_purchase_order_cancelled_by",
            ondelete="RESTRICT",
        ),
        Index("ix_purchase_order_org_status", "organization_id", "status"),
        Index("ix_purchase_order_org_supplier", "organization_id", "supplier_party_id"),
        Index("ix_purchase_order_org_branch", "organization_id", "branch_id"),
        Index("ix_purchase_order_contract_id", "contract_id"),
        Index("ix_purchase_order_org_date", "organization_id", "order_date"),
        Index(
            "uq_purchase_order_org_external_ref",
            "organization_id",
            "external_ref",
            unique=True,
            postgresql_where=text("external_ref IS NOT NULL"),
        ),
        {"schema": "procurement"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    branch_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    order_number: Mapped[str] = mapped_column(String(64), nullable=False)
    supplier_party_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    contract_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    order_date: Mapped[date] = mapped_column(Date, nullable=False)
    expected_delivery_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    delivery_window_start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    delivery_window_end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="draft", server_default="draft"
    )
    external_ref: Mapped[str | None] = mapped_column(String(64), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    delivery_terms: Mapped[str | None] = mapped_column(Text, nullable=True)
    payment_terms: Mapped[str | None] = mapped_column(Text, nullable=True)
    commercial_terms: Mapped[str | None] = mapped_column(Text, nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    total_amount: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False, default=0, server_default="0"
    )
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    submitted_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    cancel_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    created_by_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    updated_by_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)


class PurchaseOrderLine(Base):
    __tablename__ = "purchase_order_line"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_purchase_order_line_org_id"),
        UniqueConstraint("purchase_order_id", "line_number", name="uq_purchase_order_line_number"),
        CheckConstraint("line_number >= 1", name="line_number_positive"),
        CheckConstraint("ordered_quantity > 0", name="quantity_positive"),
        CheckConstraint("price_basis_quantity > 0", name="basis_quantity_positive"),
        CheckConstraint("unit_price > 0", name="price_positive"),
        CheckConstraint("line_amount > 0", name="amount_positive"),
        CheckConstraint("unit_factor_snapshot > 0", name="unit_factor_positive"),
        CheckConstraint("price_basis_unit_factor_snapshot > 0", name="basis_factor_positive"),
        ForeignKeyConstraint(
            ["organization_id", "purchase_order_id"],
            ["procurement.purchase_order.organization_id", "procurement.purchase_order.id"],
            name="fk_po_line_order_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "contract_line_id"],
            ["procurement.contract_line.organization_id", "procurement.contract_line.id"],
            name="fk_po_line_contract_line_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "product_id"],
            ["mdm.product.organization_id", "mdm.product.id"],
            name="fk_po_line_product_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "product_variant_id"],
            ["mdm.product_variant.organization_id", "mdm.product_variant.id"],
            name="fk_po_line_variant_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "unit_id"],
            ["mdm.unit_of_measure.organization_id", "mdm.unit_of_measure.id"],
            name="fk_po_line_unit_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "price_basis_unit_id"],
            ["mdm.unit_of_measure.organization_id", "mdm.unit_of_measure.id"],
            name="fk_po_line_basis_unit_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["created_by_id"],
            ["iam.user.id"],
            name="fk_po_line_created_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["updated_by_id"],
            ["iam.user.id"],
            name="fk_po_line_updated_by",
            ondelete="RESTRICT",
        ),
        Index("ix_purchase_order_line_order_id", "purchase_order_id"),
        Index("ix_purchase_order_line_organization_id", "organization_id"),
        Index("ix_purchase_order_line_product_id", "product_id"),
        Index("ix_purchase_order_line_contract_line_id", "contract_line_id"),
        Index("ix_purchase_order_line_unit_id", "unit_id"),
        Index("ix_purchase_order_line_basis_unit_id", "price_basis_unit_id"),
        Index("ix_purchase_order_line_variant_id", "product_variant_id"),
        {"schema": "procurement"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    purchase_order_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    line_number: Mapped[int] = mapped_column(Integer, nullable=False)
    product_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    product_variant_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    contract_line_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    ordered_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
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
    line_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    calculation_trace: Mapped[dict[str, str]] = mapped_column(JSONB, nullable=False)
    expected_delivery_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    commercial_terms: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    created_by_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    updated_by_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)


class DocumentSequence(Base):
    __tablename__ = "document_sequence"
    __table_args__ = (
        CheckConstraint(
            "document_type IN ('contract','purchase_order','gate_entry',"
            "'weighbridge_ticket','quality_inspection','purchase_receipt',"
            "'reconciliation','settlement_preparation')",
            name="document_type_allowed",
        ),
        CheckConstraint("next_value >= 1", name="next_value_positive"),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_document_sequence_organization",
            ondelete="RESTRICT",
        ),
        {"schema": "procurement"},
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, nullable=False
    )
    document_type: Mapped[str] = mapped_column(String(24), primary_key=True, nullable=False)
    period_key: Mapped[str] = mapped_column(String(10), primary_key=True, nullable=False)
    next_value: Mapped[int] = mapped_column(BigInteger, nullable=False)


class IdempotencyRecord(Base):
    __tablename__ = "idempotency_record"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "operation",
            "idempotency_key",
            name="uq_procurement_idempotency_key",
        ),
        CheckConstraint("length(idempotency_key) > 0", name="key_not_empty"),
        CheckConstraint("length(request_hash) = 64", name="hash_length"),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_procurement_idempotency_organization",
            ondelete="RESTRICT",
        ),
        Index("ix_procurement_idempotency_org_op", "organization_id", "operation"),
        {"schema": "procurement"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    operation: Mapped[str] = mapped_column(String(64), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
