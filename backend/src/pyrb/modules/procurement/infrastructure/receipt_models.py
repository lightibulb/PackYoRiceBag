"""Purchase receipt ORM model (P3.4). Schema: procurement.

CheckConstraint names are SUFFIXES: Base metadata expands them to
ck_<table>_<suffix>, matching migration 0041. Composite FKs bind every child to
a parent in the SAME organization and branch where scoped. No relationships are
declared: explicit loading only.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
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


class PurchaseReceipt(Base):
    __tablename__ = "purchase_receipt"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_purchase_receipt_org_id"),
        UniqueConstraint(
            "organization_id",
            "branch_id",
            "id",
            name="uq_purchase_receipt_branch_id",
        ),
        UniqueConstraint(
            "organization_id",
            "receipt_number",
            name="uq_purchase_receipt_org_number",
        ),
        CheckConstraint(
            "status IN ('draft','posted','cancelled','reversed')",
            name="status_allowed",
        ),
        CheckConstraint("physical_quantity > 0", name="physical_positive"),
        CheckConstraint("inventory_quantity > 0", name="inventory_positive"),
        CheckConstraint(
            "inventory_quantity = physical_quantity",
            name="inventory_equals_physical",
        ),
        CheckConstraint("quality_adjusted_quantity >= 0", name="adjusted_non_negative"),
        CheckConstraint(
            "quality_adjusted_quantity <= physical_quantity",
            name="adjusted_within_physical",
        ),
        CheckConstraint("unit_code = 'KG'", name="unit_allowed"),
        CheckConstraint(
            "jsonb_typeof(quality_snapshot) = 'object'",
            name="snapshot_object",
        ),
        CheckConstraint("version >= 0", name="version_non_negative"),
        CheckConstraint(
            "contract_id IS NOT NULL OR purchase_order_id IS NOT NULL",
            name="commitment_present",
        ),
        CheckConstraint(
            "purchase_order_line_id IS NULL OR purchase_order_id IS NOT NULL",
            name="po_line_requires_po",
        ),
        CheckConstraint(
            "contract_line_id IS NULL OR contract_id IS NOT NULL",
            name="contract_line_requires_contract",
        ),
        CheckConstraint(
            "status <> 'posted' OR "
            "(posted_at IS NOT NULL AND posted_by_id IS NOT NULL AND lot_id IS NOT NULL "
            "AND inventory_transaction_id IS NOT NULL AND inventory_movement_id IS NOT NULL)",
            name="posted_fields",
        ),
        CheckConstraint(
            "status <> 'cancelled' OR "
            "(cancelled_at IS NOT NULL AND cancelled_by_id IS NOT NULL "
            "AND cancel_reason IS NOT NULL)",
            name="cancelled_fields",
        ),
        CheckConstraint(
            "status <> 'reversed' OR "
            "(reversed_at IS NOT NULL AND reversed_by_id IS NOT NULL "
            "AND reverse_reason IS NOT NULL AND lot_id IS NOT NULL "
            "AND inventory_transaction_id IS NOT NULL AND inventory_movement_id IS NOT NULL "
            "AND reversal_transaction_id IS NOT NULL AND reversal_movement_id IS NOT NULL)",
            name="reversed_fields",
        ),
        CheckConstraint(
            "status <> 'draft' OR "
            "(posted_at IS NULL AND posted_by_id IS NULL AND cancelled_at IS NULL "
            "AND cancelled_by_id IS NULL AND cancel_reason IS NULL AND reversed_at IS NULL "
            "AND reversed_by_id IS NULL AND reverse_reason IS NULL AND lot_id IS NULL "
            "AND inventory_transaction_id IS NULL AND inventory_movement_id IS NULL "
            "AND reversal_transaction_id IS NULL AND reversal_movement_id IS NULL)",
            name="draft_fields",
        ),
        CheckConstraint(
            "status = 'cancelled' OR "
            "(cancelled_at IS NULL AND cancelled_by_id IS NULL AND cancel_reason IS NULL)",
            name="cancel_only_cancelled",
        ),
        CheckConstraint(
            "status = 'reversed' OR "
            "(reversed_at IS NULL AND reversed_by_id IS NULL AND reverse_reason IS NULL "
            "AND reversal_transaction_id IS NULL AND reversal_movement_id IS NULL)",
            name="reverse_only_reversed",
        ),
        CheckConstraint(
            "status IN ('posted','reversed') OR "
            "(posted_at IS NULL AND posted_by_id IS NULL AND lot_id IS NULL "
            "AND inventory_transaction_id IS NULL AND inventory_movement_id IS NULL)",
            name="posted_only_posted_or_reversed",
        ),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_purchase_receipt_organization",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["org.branch.organization_id", "org.branch.id"],
            name="fk_purchase_receipt_branch_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "supplier_party_id"],
            ["mdm.party.organization_id", "mdm.party.id"],
            name="fk_purchase_receipt_supplier_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "product_id"],
            ["mdm.product.organization_id", "mdm.product.id"],
            name="fk_purchase_receipt_product_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "product_variant_id"],
            ["mdm.product_variant.organization_id", "mdm.product_variant.id"],
            name="fk_purchase_receipt_variant_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "contract_id"],
            ["procurement.contract.organization_id", "procurement.contract.id"],
            name="fk_purchase_receipt_contract_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "contract_id"],
            [
                "procurement.contract.organization_id",
                "procurement.contract.branch_id",
                "procurement.contract.id",
            ],
            name="fk_purchase_receipt_contract_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "purchase_order_id"],
            ["procurement.purchase_order.organization_id", "procurement.purchase_order.id"],
            name="fk_purchase_receipt_purchase_order_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "purchase_order_id"],
            [
                "procurement.purchase_order.organization_id",
                "procurement.purchase_order.branch_id",
                "procurement.purchase_order.id",
            ],
            name="fk_purchase_receipt_purchase_order_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "purchase_order_line_id"],
            [
                "procurement.purchase_order_line.organization_id",
                "procurement.purchase_order_line.id",
            ],
            name="fk_purchase_receipt_po_line_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "contract_line_id"],
            ["procurement.contract_line.organization_id", "procurement.contract_line.id"],
            name="fk_purchase_receipt_contract_line_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "gate_entry_id"],
            [
                "procurement.gate_entry.organization_id",
                "procurement.gate_entry.branch_id",
                "procurement.gate_entry.id",
            ],
            name="fk_purchase_receipt_gate_entry_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "weighbridge_ticket_id"],
            [
                "procurement.weighbridge_ticket.organization_id",
                "procurement.weighbridge_ticket.branch_id",
                "procurement.weighbridge_ticket.id",
            ],
            name="fk_purchase_receipt_ticket_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "quality_inspection_id"],
            [
                "procurement.quality_inspection.organization_id",
                "procurement.quality_inspection.branch_id",
                "procurement.quality_inspection.id",
            ],
            name="fk_purchase_receipt_inspection_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "quality_decision_id"],
            [
                "procurement.quality_decision.organization_id",
                "procurement.quality_decision.branch_id",
                "procurement.quality_decision.id",
            ],
            name="fk_purchase_receipt_decision_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "quality_evaluation_id"],
            [
                "procurement.quality_evaluation.organization_id",
                "procurement.quality_evaluation.id",
            ],
            name="fk_purchase_receipt_evaluation_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "specification_id"],
            [
                "procurement.quality_specification.organization_id",
                "procurement.quality_specification.id",
            ],
            name="fk_purchase_receipt_specification_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "warehouse_id"],
            ["org.warehouse.organization_id", "org.warehouse.id"],
            name="fk_purchase_receipt_warehouse_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "location_id"],
            ["org.storage_location.organization_id", "org.storage_location.id"],
            name="fk_purchase_receipt_location_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "lot_id"],
            ["inventory.lot.organization_id", "inventory.lot.id"],
            name="fk_purchase_receipt_lot_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "lot_id"],
            ["inventory.lot.organization_id", "inventory.lot.branch_id", "inventory.lot.id"],
            name="fk_purchase_receipt_lot_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "inventory_transaction_id"],
            ["inventory.stock_transaction.organization_id", "inventory.stock_transaction.id"],
            name="fk_purchase_receipt_inventory_transaction_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "inventory_transaction_id"],
            [
                "inventory.stock_transaction.organization_id",
                "inventory.stock_transaction.branch_id",
                "inventory.stock_transaction.id",
            ],
            name="fk_purchase_receipt_inventory_transaction_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "inventory_movement_id"],
            ["inventory.stock_movement.organization_id", "inventory.stock_movement.id"],
            name="fk_purchase_receipt_inventory_movement_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "inventory_movement_id"],
            [
                "inventory.stock_movement.organization_id",
                "inventory.stock_movement.branch_id",
                "inventory.stock_movement.id",
            ],
            name="fk_purchase_receipt_inventory_movement_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "reversal_transaction_id"],
            ["inventory.stock_transaction.organization_id", "inventory.stock_transaction.id"],
            name="fk_purchase_receipt_reversal_transaction_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "reversal_transaction_id"],
            [
                "inventory.stock_transaction.organization_id",
                "inventory.stock_transaction.branch_id",
                "inventory.stock_transaction.id",
            ],
            name="fk_purchase_receipt_reversal_transaction_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "reversal_movement_id"],
            ["inventory.stock_movement.organization_id", "inventory.stock_movement.id"],
            name="fk_purchase_receipt_reversal_movement_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "reversal_movement_id"],
            [
                "inventory.stock_movement.organization_id",
                "inventory.stock_movement.branch_id",
                "inventory.stock_movement.id",
            ],
            name="fk_purchase_receipt_reversal_movement_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["created_by_id"],
            ["iam.user.id"],
            name="fk_purchase_receipt_created_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["updated_by_id"],
            ["iam.user.id"],
            name="fk_purchase_receipt_updated_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["posted_by_id"],
            ["iam.user.id"],
            name="fk_purchase_receipt_posted_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["cancelled_by_id"],
            ["iam.user.id"],
            name="fk_purchase_receipt_cancelled_by",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["reversed_by_id"],
            ["iam.user.id"],
            name="fk_purchase_receipt_reversed_by",
            ondelete="RESTRICT",
        ),
        Index("ix_purchase_receipt_org_status", "organization_id", "status"),
        Index(
            "ix_purchase_receipt_org_branch_status",
            "organization_id",
            "branch_id",
            "status",
        ),
        Index("ix_purchase_receipt_org_supplier", "organization_id", "supplier_party_id"),
        Index("ix_purchase_receipt_org_product", "organization_id", "product_id"),
        Index("ix_purchase_receipt_org_contract", "organization_id", "contract_id"),
        Index(
            "ix_purchase_receipt_org_purchase_order",
            "organization_id",
            "purchase_order_id",
        ),
        Index(
            "ix_purchase_receipt_po_line",
            "organization_id",
            "purchase_order_line_id",
        ),
        Index(
            "ix_purchase_receipt_contract_line",
            "organization_id",
            "contract_line_id",
        ),
        Index("ix_purchase_receipt_gate_entry", "organization_id", "gate_entry_id"),
        Index("ix_purchase_receipt_ticket", "organization_id", "weighbridge_ticket_id"),
        Index(
            "ix_purchase_receipt_inspection",
            "organization_id",
            "quality_inspection_id",
        ),
        Index("ix_purchase_receipt_decision", "organization_id", "quality_decision_id"),
        Index("ix_purchase_receipt_org_date", "organization_id", "receipt_date"),
        Index("ix_purchase_receipt_org_warehouse", "organization_id", "warehouse_id"),
        Index("ix_purchase_receipt_org_location", "organization_id", "location_id"),
        Index(
            "uq_purchase_receipt_active_gate",
            "organization_id",
            "gate_entry_id",
            unique=True,
            postgresql_where=text("status IN ('draft','posted')"),
        ),
        Index(
            "uq_purchase_receipt_active_ticket",
            "organization_id",
            "weighbridge_ticket_id",
            unique=True,
            postgresql_where=text("status IN ('draft','posted')"),
        ),
        Index(
            "uq_purchase_receipt_active_decision",
            "organization_id",
            "quality_decision_id",
            unique=True,
            postgresql_where=text("status IN ('draft','posted')"),
        ),
        {"schema": "procurement"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    branch_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    receipt_number: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="draft", server_default="draft"
    )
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
    warehouse_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    location_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    lot_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    inventory_transaction_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    inventory_movement_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    physical_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 12), nullable=False)
    inventory_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 12), nullable=False)
    quality_adjusted_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 12), nullable=False)
    unit_code: Mapped[str] = mapped_column(
        String(20), nullable=False, default="KG", server_default="KG"
    )
    quality_snapshot: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    posted_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    cancel_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    reversed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reversed_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    reverse_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    reversal_transaction_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    reversal_movement_id: Mapped[uuid.UUID | None] = mapped_column(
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
