"""P2.2 product ORM models. Schema: mdm.

CheckConstraint names are SUFFIXES (Base expands to ck_<table>_<suffix>), matching
migration 0026 raw SQL exactly. Composite FKs bind every child to a parent in the
SAME organization (ADR-014). No relationships declared: explicit loading only.
No unit-of-measurement column: P2.3 owns UoM (P22-01).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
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
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from pyrb.platform.db import Base


class ProductCategory(Base):
    __tablename__ = "product_category"
    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_product_category_org_code"),
        UniqueConstraint("organization_id", "id", name="uq_product_category_org_id"),
        CheckConstraint("status IN ('active','inactive')", name="status_allowed"),
        CheckConstraint("code ~ '^[A-Z0-9][A-Z0-9._/-]*$'", name="code_format"),
        CheckConstraint("length(name) > 0", name="name_not_empty"),
        CheckConstraint("parent_id IS NULL OR parent_id <> id", name="not_self_parent"),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_product_category_organization",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "parent_id"],
            ["mdm.product_category.organization_id", "mdm.product_category.id"],
            name="fk_product_category_parent_org",
            ondelete="RESTRICT",
        ),
        Index("ix_product_category_organization_id", "organization_id"),
        Index("ix_product_category_parent_id", "parent_id"),
        {"schema": "mdm"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="active", server_default="active"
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
        ForeignKey("iam.user.id", name="fk_product_category_created_by", ondelete="RESTRICT"),
        nullable=False,
    )
    updated_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("iam.user.id", name="fk_product_category_updated_by", ondelete="RESTRICT"),
        nullable=False,
    )


class Product(Base):
    __tablename__ = "product"
    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_product_org_code"),
        UniqueConstraint("organization_id", "id", name="uq_product_org_id"),
        CheckConstraint("product_type IN ('goods','service')", name="type_allowed"),
        CheckConstraint("status IN ('active','inactive')", name="status_allowed"),
        CheckConstraint("code ~ '^[A-Z0-9][A-Z0-9._/-]*$'", name="code_format"),
        CheckConstraint("length(name) > 0", name="name_not_empty"),
        CheckConstraint("length(name_normalized) > 0", name="normalized_name_not_empty"),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_product_organization",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "category_id"],
            ["mdm.product_category.organization_id", "mdm.product_category.id"],
            name="fk_product_category_org",
            ondelete="RESTRICT",
        ),
        Index("ix_product_org_name", "organization_id", "name"),
        Index("ix_product_org_normalized_name", "organization_id", "name_normalized"),
        Index("ix_product_category_id", "category_id"),
        Index(
            "uq_product_org_external_ref",
            "organization_id",
            "external_ref",
            unique=True,
            postgresql_where=text("external_ref IS NOT NULL"),
        ),
        Index(
            "ix_product_org_barcode",
            "organization_id",
            "barcode",
            postgresql_where=text("barcode IS NOT NULL"),
        ),
        {"schema": "mdm"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    name_normalized: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    product_type: Mapped[str] = mapped_column(String(20), nullable=False)
    category_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    brand_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    barcode: Mapped[str | None] = mapped_column(String(64), nullable=True)
    external_ref: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="active", server_default="active"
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
        ForeignKey("iam.user.id", name="fk_product_created_by", ondelete="RESTRICT"),
        nullable=False,
    )
    updated_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("iam.user.id", name="fk_product_updated_by", ondelete="RESTRICT"),
        nullable=False,
    )


class ProductAttribute(Base):
    """Typed attribute definition. code / value_type / is_variant_defining are
    IMMUTABLE (trigger) because variant combination keys and values depend on them.
    Enum options are APPEND-ONLY (trigger)."""

    __tablename__ = "product_attribute"
    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_product_attribute_org_code"),
        UniqueConstraint("organization_id", "id", name="uq_product_attribute_org_id"),
        CheckConstraint(
            "value_type IN ('text','decimal','integer','boolean','enum')",
            name="value_type_allowed",
        ),
        CheckConstraint("code ~ '^[a-z][a-z0-9_]*$'", name="code_format"),
        CheckConstraint("length(name) > 0", name="name_not_empty"),
        CheckConstraint(
            "(value_type = 'enum' AND options IS NOT NULL)"
            " OR (value_type <> 'enum' AND options IS NULL)",
            name="options_shape",
        ),
        CheckConstraint(
            "value_type IN ('decimal','integer') OR (min_value IS NULL AND max_value IS NULL)",
            name="range_shape",
        ),
        CheckConstraint(
            "min_value IS NULL OR max_value IS NULL OR min_value <= max_value",
            name="range_order",
        ),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_product_attribute_organization",
            ondelete="RESTRICT",
        ),
        Index("ix_product_attribute_organization_id", "organization_id"),
        {"schema": "mdm"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    value_type: Mapped[str] = mapped_column(String(20), nullable=False)
    is_variant_defining: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    options: Mapped[list[dict[str, str]] | None] = mapped_column(
        JSONB(none_as_null=True), nullable=True
    )
    min_value: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    max_value: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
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
        ForeignKey("iam.user.id", name="fk_product_attribute_created_by", ondelete="RESTRICT"),
        nullable=False,
    )
    updated_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("iam.user.id", name="fk_product_attribute_updated_by", ondelete="RESTRICT"),
        nullable=False,
    )


class ProductVariant(Base):
    __tablename__ = "product_variant"
    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_product_variant_org_code"),
        UniqueConstraint("organization_id", "id", name="uq_product_variant_org_id"),
        UniqueConstraint("product_id", "combination_key", name="uq_product_variant_combination"),
        CheckConstraint("code ~ '^[A-Z0-9][A-Z0-9._/-]*$'", name="code_format"),
        CheckConstraint("length(combination_key) > 0", name="combination_not_empty"),
        ForeignKeyConstraint(
            ["organization_id", "product_id"],
            ["mdm.product.organization_id", "mdm.product.id"],
            name="fk_product_variant_product_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_product_variant_organization",
            ondelete="RESTRICT",
        ),
        Index("ix_product_variant_product_id", "product_id"),
        Index("ix_product_variant_organization_id", "organization_id"),
        {"schema": "mdm"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    product_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    combination_key: Mapped[str] = mapped_column(String(1000), nullable=False)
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
        ForeignKey("iam.user.id", name="fk_product_variant_created_by", ondelete="RESTRICT"),
        nullable=False,
    )
    updated_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("iam.user.id", name="fk_product_variant_updated_by", ondelete="RESTRICT"),
        nullable=False,
    )


class ProductVariantAttribute(Base):
    __tablename__ = "product_variant_attribute"
    __table_args__ = (
        UniqueConstraint("variant_id", "attribute_id", name="uq_product_variant_attribute"),
        CheckConstraint(
            "(CASE WHEN value_text IS NOT NULL THEN 1 ELSE 0 END"
            " + CASE WHEN value_decimal IS NOT NULL THEN 1 ELSE 0 END"
            " + CASE WHEN value_integer IS NOT NULL THEN 1 ELSE 0 END"
            " + CASE WHEN value_boolean IS NOT NULL THEN 1 ELSE 0 END"
            " + CASE WHEN value_enum IS NOT NULL THEN 1 ELSE 0 END) = 1",
            name="single_value",
        ),
        ForeignKeyConstraint(
            ["organization_id", "variant_id"],
            ["mdm.product_variant.organization_id", "mdm.product_variant.id"],
            name="fk_product_variant_attribute_variant_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "attribute_id"],
            ["mdm.product_attribute.organization_id", "mdm.product_attribute.id"],
            name="fk_product_variant_attribute_attribute_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_product_variant_attribute_organization",
            ondelete="RESTRICT",
        ),
        Index("ix_product_variant_attribute_variant_id", "variant_id"),
        Index("ix_product_variant_attribute_attribute_id", "attribute_id"),
        {"schema": "mdm"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    variant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    attribute_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    value_text: Mapped[str | None] = mapped_column(String(255), nullable=True)
    value_decimal: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    value_integer: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    value_boolean: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    value_enum: Mapped[str | None] = mapped_column(String(40), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "iam.user.id", name="fk_product_variant_attribute_created_by", ondelete="RESTRICT"
        ),
        nullable=False,
    )
    updated_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "iam.user.id", name="fk_product_variant_attribute_updated_by", ondelete="RESTRICT"
        ),
        nullable=False,
    )
