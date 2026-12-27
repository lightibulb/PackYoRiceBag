"""Inventory ORM models (P3.4 receiving subset). Schema: inventory.

Approved architecture: ADR-007 and P0.3 D6 (hybrid append-only stock movement
ledger plus transactional balance rows). CheckConstraint names are SUFFIXES:
Base metadata expands them to ck_<table>_<suffix>, matching migration 0041.
Composite FKs bind every child to a parent in the SAME organization. No
relationships are declared: explicit loading only.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from pyrb.platform.db import Base

_CUSTODY_SQL = "('owned','toll_in','amanat_in','consignment_in','customer_owned')"
_CONDITION_SQL = "('unrestricted','quarantine','damaged','blocked')"


class InventoryLot(Base):
    __tablename__ = "lot"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_lot_org_id"),
        UniqueConstraint("organization_id", "branch_id", "id", name="uq_lot_branch_id"),
        UniqueConstraint("organization_id", "lot_code", name="uq_lot_org_code"),
        UniqueConstraint(
            "organization_id",
            "origin_module",
            "origin_document_id",
            name="uq_lot_origin",
        ),
        CheckConstraint("length(lot_code) > 0", name="code_not_empty"),
        CheckConstraint("length(stage_code) > 0", name="stage_not_empty"),
        CheckConstraint(f"custody_class IN {_CUSTODY_SQL}", name="custody_allowed"),
        CheckConstraint(f"condition_code IN {_CONDITION_SQL}", name="condition_allowed"),
        CheckConstraint(
            "(custody_class = 'owned' AND owner_party_id IS NULL) OR "
            "(custody_class <> 'owned' AND owner_party_id IS NOT NULL)",
            name="owner_consistency",
        ),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_lot_organization",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["org.branch.organization_id", "org.branch.id"],
            name="fk_lot_branch_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "product_id"],
            ["mdm.product.organization_id", "mdm.product.id"],
            name="fk_lot_product_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "product_variant_id"],
            ["mdm.product_variant.organization_id", "mdm.product_variant.id"],
            name="fk_lot_variant_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "supplier_party_id"],
            ["mdm.party.organization_id", "mdm.party.id"],
            name="fk_lot_supplier_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "owner_party_id"],
            ["mdm.party.organization_id", "mdm.party.id"],
            name="fk_lot_owner_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["created_by_id"],
            ["iam.user.id"],
            name="fk_lot_created_by",
            ondelete="RESTRICT",
        ),
        Index("ix_lot_org_product", "organization_id", "product_id"),
        Index("ix_lot_org_branch", "organization_id", "branch_id"),
        Index("ix_lot_org_supplier", "organization_id", "supplier_party_id"),
        {"schema": "inventory"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    branch_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    lot_code: Mapped[str] = mapped_column(String(64), nullable=False)
    product_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    product_variant_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    supplier_party_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    owner_party_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    custody_class: Mapped[str] = mapped_column(
        String(20), nullable=False, default="owned", server_default="owned"
    )
    stage_code: Mapped[str] = mapped_column(
        String(32), nullable=False, default="paddy", server_default="paddy"
    )
    condition_code: Mapped[str] = mapped_column(
        String(24), nullable=False, default="unrestricted", server_default="unrestricted"
    )
    origin_module: Mapped[str] = mapped_column(String(32), nullable=False)
    origin_document_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    origin_document_number: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    created_by_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)


class StockTransaction(Base):
    __tablename__ = "stock_transaction"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_stock_transaction_org_id"),
        UniqueConstraint(
            "organization_id", "branch_id", "id", name="uq_stock_transaction_branch_id"
        ),
        UniqueConstraint(
            "organization_id",
            "source_module",
            "source_document_id",
            "transaction_type",
            name="uq_stock_transaction_source",
        ),
        CheckConstraint(
            "transaction_type IN ('purchase_receipt','purchase_receipt_reversal')",
            name="type_allowed",
        ),
        CheckConstraint("length(source_module) > 0", name="source_not_empty"),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_stock_transaction_organization",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["org.branch.organization_id", "org.branch.id"],
            name="fk_stock_transaction_branch_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "reversal_of_transaction_id"],
            ["inventory.stock_transaction.organization_id", "inventory.stock_transaction.id"],
            name="fk_stock_transaction_reversal_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "reversal_of_transaction_id"],
            [
                "inventory.stock_transaction.organization_id",
                "inventory.stock_transaction.branch_id",
                "inventory.stock_transaction.id",
            ],
            name="fk_stock_transaction_reversal_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["posted_by_id"],
            ["iam.user.id"],
            name="fk_stock_transaction_posted_by",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_stock_transaction_source",
            "organization_id",
            "source_module",
            "source_document_id",
        ),
        Index("ix_stock_transaction_org_posted", "organization_id", "posted_at"),
        {"schema": "inventory"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    branch_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    transaction_type: Mapped[str] = mapped_column(String(40), nullable=False)
    source_module: Mapped[str] = mapped_column(String(32), nullable=False)
    source_document_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    source_document_number: Mapped[str] = mapped_column(String(64), nullable=False)
    reversal_of_transaction_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    posted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    posted_by_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class StockMovement(Base):
    __tablename__ = "stock_movement"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_stock_movement_org_id"),
        UniqueConstraint("organization_id", "branch_id", "id", name="uq_stock_movement_branch_id"),
        UniqueConstraint(
            "transaction_id",
            "sequence_no",
            name="uq_stock_movement_transaction_sequence",
        ),
        UniqueConstraint(
            "organization_id",
            "source_module",
            "source_document_id",
            "source_line_no",
            "movement_kind",
            name="uq_stock_movement_source_kind",
        ),
        CheckConstraint("sequence_no >= 1", name="sequence_positive"),
        CheckConstraint("source_line_no >= 1", name="source_line_positive"),
        CheckConstraint("movement_kind IN ('receipt','reversal')", name="kind_allowed"),
        CheckConstraint(
            "(movement_kind = 'receipt' AND quantity_delta > 0) OR "
            "(movement_kind = 'reversal' AND quantity_delta < 0)",
            name="quantity_sign",
        ),
        CheckConstraint("unit_code = 'KG'", name="unit_allowed"),
        CheckConstraint("length(stage_code) > 0", name="stage_not_empty"),
        CheckConstraint(f"custody_class IN {_CUSTODY_SQL}", name="custody_allowed"),
        CheckConstraint(f"condition_code IN {_CONDITION_SQL}", name="condition_allowed"),
        CheckConstraint(
            "(custody_class = 'owned' AND owner_party_id IS NULL) OR "
            "(custody_class <> 'owned' AND owner_party_id IS NOT NULL)",
            name="owner_consistency",
        ),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_stock_movement_organization",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["org.branch.organization_id", "org.branch.id"],
            name="fk_stock_movement_branch_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "transaction_id"],
            ["inventory.stock_transaction.organization_id", "inventory.stock_transaction.id"],
            name="fk_stock_movement_transaction_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "transaction_id"],
            [
                "inventory.stock_transaction.organization_id",
                "inventory.stock_transaction.branch_id",
                "inventory.stock_transaction.id",
            ],
            name="fk_stock_movement_transaction_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "location_id"],
            ["org.storage_location.organization_id", "org.storage_location.id"],
            name="fk_stock_movement_location_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "product_id"],
            ["mdm.product.organization_id", "mdm.product.id"],
            name="fk_stock_movement_product_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "product_variant_id"],
            ["mdm.product_variant.organization_id", "mdm.product_variant.id"],
            name="fk_stock_movement_variant_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "lot_id"],
            ["inventory.lot.organization_id", "inventory.lot.id"],
            name="fk_stock_movement_lot_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "lot_id"],
            ["inventory.lot.organization_id", "inventory.lot.branch_id", "inventory.lot.id"],
            name="fk_stock_movement_lot_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "owner_party_id"],
            ["mdm.party.organization_id", "mdm.party.id"],
            name="fk_stock_movement_owner_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["posted_by_id"],
            ["iam.user.id"],
            name="fk_stock_movement_posted_by",
            ondelete="RESTRICT",
        ),
        Index("ix_stock_movement_org_lot", "organization_id", "lot_id"),
        Index("ix_stock_movement_org_location", "organization_id", "location_id"),
        Index(
            "ix_stock_movement_org_source",
            "organization_id",
            "source_module",
            "source_document_id",
        ),
        Index("ix_stock_movement_transaction", "organization_id", "transaction_id"),
        Index("ix_stock_movement_product", "organization_id", "product_id"),
        {"schema": "inventory"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    branch_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    transaction_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    sequence_no: Mapped[int] = mapped_column(Integer, nullable=False)
    movement_kind: Mapped[str] = mapped_column(String(16), nullable=False)
    location_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    product_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    product_variant_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    lot_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    owner_party_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    custody_class: Mapped[str] = mapped_column(String(20), nullable=False)
    stage_code: Mapped[str] = mapped_column(String(32), nullable=False)
    condition_code: Mapped[str] = mapped_column(String(24), nullable=False)
    quantity_delta: Mapped[Decimal] = mapped_column(Numeric(18, 12), nullable=False)
    unit_code: Mapped[str] = mapped_column(
        String(20), nullable=False, default="KG", server_default="KG"
    )
    source_module: Mapped[str] = mapped_column(String(32), nullable=False)
    source_document_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    source_line_no: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default="1"
    )
    source_document_number: Mapped[str] = mapped_column(String(64), nullable=False)
    posted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    posted_by_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class StockBalance(Base):
    __tablename__ = "stock_balance"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_stock_balance_org_id"),
        CheckConstraint("on_hand_qty >= 0", name="on_hand_non_negative"),
        CheckConstraint("reserved_qty >= 0", name="reserved_non_negative"),
        CheckConstraint("reserved_qty <= on_hand_qty", name="reserved_within_on_hand"),
        CheckConstraint("length(stage_code) > 0", name="stage_not_empty"),
        CheckConstraint(f"custody_class IN {_CUSTODY_SQL}", name="custody_allowed"),
        CheckConstraint(f"condition_code IN {_CONDITION_SQL}", name="condition_allowed"),
        CheckConstraint(
            "(custody_class = 'owned' AND owner_party_id IS NULL) OR "
            "(custody_class <> 'owned' AND owner_party_id IS NOT NULL)",
            name="owner_consistency",
        ),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_stock_balance_organization",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["org.branch.organization_id", "org.branch.id"],
            name="fk_stock_balance_branch_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "location_id"],
            ["org.storage_location.organization_id", "org.storage_location.id"],
            name="fk_stock_balance_location_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "product_id"],
            ["mdm.product.organization_id", "mdm.product.id"],
            name="fk_stock_balance_product_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "product_variant_id"],
            ["mdm.product_variant.organization_id", "mdm.product_variant.id"],
            name="fk_stock_balance_variant_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "lot_id"],
            ["inventory.lot.organization_id", "inventory.lot.id"],
            name="fk_stock_balance_lot_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "lot_id"],
            ["inventory.lot.organization_id", "inventory.lot.branch_id", "inventory.lot.id"],
            name="fk_stock_balance_lot_branch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "owner_party_id"],
            ["mdm.party.organization_id", "mdm.party.id"],
            name="fk_stock_balance_owner_org",
            ondelete="RESTRICT",
        ),
        Index("ix_stock_balance_org_lot", "organization_id", "lot_id"),
        Index("ix_stock_balance_org_location", "organization_id", "location_id"),
        Index("ix_stock_balance_org_product", "organization_id", "product_id"),
        Index(
            "uq_stock_balance_key",
            "organization_id",
            "branch_id",
            "location_id",
            "product_id",
            "product_variant_id",
            "lot_id",
            "owner_party_id",
            "custody_class",
            "stage_code",
            "condition_code",
            unique=True,
            postgresql_nulls_not_distinct=True,
        ),
        {"schema": "inventory"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    branch_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    location_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    product_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    product_variant_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    lot_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    owner_party_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    custody_class: Mapped[str] = mapped_column(String(20), nullable=False)
    stage_code: Mapped[str] = mapped_column(String(32), nullable=False)
    condition_code: Mapped[str] = mapped_column(String(24), nullable=False)
    on_hand_qty: Mapped[Decimal] = mapped_column(
        Numeric(18, 12), nullable=False, default=0, server_default="0"
    )
    reserved_qty: Mapped[Decimal] = mapped_column(
        Numeric(18, 12), nullable=False, default=0, server_default="0"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
