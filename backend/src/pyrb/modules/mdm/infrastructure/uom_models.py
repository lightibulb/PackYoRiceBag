"""P2.3 ORM models. Schema mdm. CHECK names are SUFFIXES (Base expands to
ck_<table>_<suffix>) matching migration 0027 raw SQL exactly. Composite FKs
bind every child to same-organization parents (ADR-014). No relationships;
explicit loading only. Factors NUMERIC(24,12) (P23-01)."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from pyrb.platform.db import Base


class UnitOfMeasure(Base):
    __tablename__ = "unit_of_measure"
    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_unit_org_code"),
        UniqueConstraint("organization_id", "id", name="uq_unit_org_id"),
        CheckConstraint(
            "dimension_code IN ('mass','length','area','volume','count','time')",
            name="dimension_allowed",
        ),
        CheckConstraint("code ~ '^[A-Z0-9][A-Z0-9._/-]*$'", name="code_format"),
        CheckConstraint("length(name) > 0", name="name_not_empty"),
        CheckConstraint(
            "factor_to_canonical > 0 AND factor_to_canonical < 1000000000000",
            name="factor_positive",
        ),
        CheckConstraint("NOT is_canonical OR factor_to_canonical = 1", name="canonical_factor"),
        CheckConstraint("NOT is_canonical OR is_system_defined", name="canonical_system"),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_unit_organization",
            ondelete="RESTRICT",
        ),
        Index("ix_unit_org_dimension", "organization_id", "dimension_code"),
        Index(
            "uq_unit_canonical_per_dimension",
            "organization_id",
            "dimension_code",
            unique=True,
            postgresql_where=text("is_canonical"),
        ),
        {"schema": "mdm"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    code: Mapped[str] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    symbol: Mapped[str | None] = mapped_column(String(12), nullable=True)
    dimension_code: Mapped[str] = mapped_column(String(20), nullable=False)
    factor_to_canonical: Mapped[Decimal] = mapped_column(Numeric(24, 12), nullable=False)
    is_canonical: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    is_system_defined: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    deactivated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("iam.user.id", name="fk_unit_created_by", ondelete="RESTRICT"),
        nullable=False,
    )
    updated_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("iam.user.id", name="fk_unit_updated_by", ondelete="RESTRICT"),
        nullable=False,
    )


class ProductUnit(Base):
    __tablename__ = "product_unit"
    __table_args__ = (
        UniqueConstraint("product_id", "unit_id", name="uq_product_unit_pair"),
        CheckConstraint("NOT is_base OR is_active", name="base_active"),
        ForeignKeyConstraint(
            ["organization_id", "product_id"],
            ["mdm.product.organization_id", "mdm.product.id"],
            name="fk_product_unit_product_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "unit_id"],
            ["mdm.unit_of_measure.organization_id", "mdm.unit_of_measure.id"],
            name="fk_product_unit_unit_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_product_unit_organization",
            ondelete="RESTRICT",
        ),
        Index("ix_product_unit_organization_id", "organization_id"),
        Index("ix_product_unit_product_id", "product_id"),
        Index("ix_product_unit_unit_id", "unit_id"),
        Index(
            "uq_product_unit_active_base",
            "product_id",
            unique=True,
            postgresql_where=text("is_base AND is_active"),
        ),
        {"schema": "mdm"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    product_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    unit_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    is_base: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    deactivated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("iam.user.id", name="fk_product_unit_created_by", ondelete="RESTRICT"),
        nullable=False,
    )
    updated_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("iam.user.id", name="fk_product_unit_updated_by", ondelete="RESTRICT"),
        nullable=False,
    )


class ProductUnitConversion(Base):
    __tablename__ = "product_unit_conversion"
    __table_args__ = (
        CheckConstraint("from_unit_id <> to_unit_id", name="distinct"),
        CheckConstraint("factor > 0 AND factor < 1000000000000", name="factor_positive"),
        ForeignKeyConstraint(
            ["organization_id", "product_id"],
            ["mdm.product.organization_id", "mdm.product.id"],
            name="fk_product_unit_conversion_product_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "from_unit_id"],
            ["mdm.unit_of_measure.organization_id", "mdm.unit_of_measure.id"],
            name="fk_product_unit_conversion_from_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "to_unit_id"],
            ["mdm.unit_of_measure.organization_id", "mdm.unit_of_measure.id"],
            name="fk_product_unit_conversion_to_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_product_unit_conversion_organization",
            ondelete="RESTRICT",
        ),
        Index("ix_product_unit_conversion_organization_id", "organization_id"),
        Index("ix_product_unit_conversion_product_id", "product_id"),
        Index("ix_product_unit_conversion_from_unit_id", "from_unit_id"),
        Index("ix_product_unit_conversion_to_unit_id", "to_unit_id"),
        Index(
            "uq_product_unit_conversion_active_pair",
            "product_id",
            "from_unit_id",
            "to_unit_id",
            unique=True,
            postgresql_where=text("is_active"),
        ),
        {"schema": "mdm"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    product_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    from_unit_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    to_unit_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    factor: Mapped[Decimal] = mapped_column(Numeric(24, 12), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    deactivated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "iam.user.id", name="fk_product_unit_conversion_created_by", ondelete="RESTRICT"
        ),
        nullable=False,
    )
    updated_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "iam.user.id", name="fk_product_unit_conversion_updated_by", ondelete="RESTRICT"
        ),
        nullable=False,
    )
