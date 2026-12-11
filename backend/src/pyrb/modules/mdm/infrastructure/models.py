"""mdm ORM models (P2.1). Schema: mdm.

CheckConstraint names are SUFFIXES: Base metadata expands them to
ck_<table>_<suffix>, matching the exact names created by migration 0025
(raw SQL, 0022/0023 lesson). Unique constraints, FKs and indexes carry full
explicit names. Composite FKs bind every child to a party in the SAME
organization (ADR-014). No relationships are declared: explicit loading only.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from pyrb.platform.db import Base


class Party(Base):
    __tablename__ = "party"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_party_org_id"),
        CheckConstraint("party_type IN ('individual','organization')", name="type_allowed"),
        CheckConstraint("status IN ('active','inactive')", name="status_allowed"),
        CheckConstraint("length(display_name) > 0", name="display_name_not_empty"),
        CheckConstraint("length(display_name_normalized) > 0", name="normalized_name_not_empty"),
        CheckConstraint(
            "party_type = 'organization' OR registration_number IS NULL",
            name="registration_org_only",
        ),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_party_organization",
            ondelete="RESTRICT",
        ),
        Index("ix_party_org_name", "organization_id", "display_name"),
        Index("ix_party_org_normalized_name", "organization_id", "display_name_normalized"),
        Index(
            "uq_party_org_external_ref",
            "organization_id",
            "external_ref",
            unique=True,
            postgresql_where=text("external_ref IS NOT NULL"),
        ),
        {"schema": "mdm"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    party_type: Mapped[str] = mapped_column(String(20), nullable=False)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name_normalized: Mapped[str] = mapped_column(String(255), nullable=False)
    legal_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    trading_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    registration_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    external_ref: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="active", server_default="active"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
    deactivated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("iam.user.id", name="fk_party_created_by", ondelete="RESTRICT"),
        nullable=False,
    )
    updated_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("iam.user.id", name="fk_party_updated_by", ondelete="RESTRICT"),
        nullable=False,
    )


class PartyRole(Base):
    """Business relationship, NOT an authorization role (ADR-019/020).

    One row per (party, role_code) ever; is_active toggles; full transition
    history lives in the append-only audit trail.
    """

    __tablename__ = "party_role"
    __table_args__ = (
        UniqueConstraint("party_id", "role_code", name="uq_party_role_party_code"),
        CheckConstraint(
            "role_code IN "
            "('customer','supplier','farmer','broker','transporter','service_provider')",
            name="role_code_allowed",
        ),
        ForeignKeyConstraint(
            ["organization_id", "party_id"],
            ["mdm.party.organization_id", "mdm.party.id"],
            name="fk_party_role_party_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_party_role_organization",
            ondelete="RESTRICT",
        ),
        Index("ix_party_role_party_id", "party_id"),
        Index("ix_party_role_organization_id", "organization_id"),
        {"schema": "mdm"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    party_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    role_code: Mapped[str] = mapped_column(String(32), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
    deactivated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reactivated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    assigned_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("iam.user.id", name="fk_party_role_assigned_by", ondelete="RESTRICT"),
        nullable=False,
    )
    deactivated_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("iam.user.id", name="fk_party_role_deactivated_by", ondelete="RESTRICT"),
        nullable=True,
    )
    reactivated_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("iam.user.id", name="fk_party_role_reactivated_by", ondelete="RESTRICT"),
        nullable=True,
    )


class PartyContact(Base):
    __tablename__ = "party_contact"
    __table_args__ = (
        CheckConstraint(
            "purpose IN ('general','billing','sales','procurement','logistics')",
            name="purpose_allowed",
        ),
        CheckConstraint("phone IS NOT NULL OR email IS NOT NULL", name="channel_present"),
        CheckConstraint("NOT is_primary OR is_active", name="primary_active"),
        ForeignKeyConstraint(
            ["organization_id", "party_id"],
            ["mdm.party.organization_id", "mdm.party.id"],
            name="fk_party_contact_party_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_party_contact_organization",
            ondelete="RESTRICT",
        ),
        Index("ix_party_contact_party_id", "party_id"),
        Index("ix_party_contact_organization_id", "organization_id"),
        Index(
            "uq_party_contact_primary",
            "party_id",
            unique=True,
            postgresql_where=text("is_primary AND is_active"),
        ),
        Index(
            "ix_party_contact_org_phone",
            "organization_id",
            "phone_normalized",
            postgresql_where=text("phone_normalized IS NOT NULL"),
        ),
        Index(
            "ix_party_contact_org_email",
            "organization_id",
            "email",
            postgresql_where=text("email IS NOT NULL"),
        ),
        {"schema": "mdm"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    party_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    purpose: Mapped[str] = mapped_column(String(20), nullable=False)
    contact_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    phone_normalized: Mapped[str | None] = mapped_column(String(32), nullable=True)
    email: Mapped[str | None] = mapped_column(String(254), nullable=True)
    is_primary: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("iam.user.id", name="fk_party_contact_created_by", ondelete="RESTRICT"),
        nullable=False,
    )
    updated_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("iam.user.id", name="fk_party_contact_updated_by", ondelete="RESTRICT"),
        nullable=False,
    )


class PartyAddress(Base):
    __tablename__ = "party_address"
    __table_args__ = (
        CheckConstraint(
            "purpose IN ('registered','residential','mailing','delivery')",
            name="purpose_allowed",
        ),
        CheckConstraint("NOT is_primary OR is_active", name="primary_active"),
        CheckConstraint("country_code ~ '^[A-Z]{2}$'", name="country_format"),
        CheckConstraint("length(address_line1) > 0", name="line1_not_empty"),
        ForeignKeyConstraint(
            ["organization_id", "party_id"],
            ["mdm.party.organization_id", "mdm.party.id"],
            name="fk_party_address_party_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_party_address_organization",
            ondelete="RESTRICT",
        ),
        Index("ix_party_address_party_id", "party_id"),
        Index("ix_party_address_organization_id", "organization_id"),
        Index(
            "uq_party_address_primary",
            "party_id",
            unique=True,
            postgresql_where=text("is_primary AND is_active"),
        ),
        {"schema": "mdm"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    party_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    purpose: Mapped[str] = mapped_column(String(20), nullable=False)
    address_line1: Mapped[str] = mapped_column(String(255), nullable=False)
    address_line2: Mapped[str | None] = mapped_column(String(255), nullable=True)
    locality: Mapped[str | None] = mapped_column(String(120), nullable=True)
    district: Mapped[str | None] = mapped_column(String(120), nullable=True)
    region: Mapped[str | None] = mapped_column(String(120), nullable=True)
    postal_code: Mapped[str | None] = mapped_column(String(16), nullable=True)
    country_code: Mapped[str] = mapped_column(String(2), nullable=False)
    is_primary: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("iam.user.id", name="fk_party_address_created_by", ondelete="RESTRICT"),
        nullable=False,
    )
    updated_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("iam.user.id", name="fk_party_address_updated_by", ondelete="RESTRICT"),
        nullable=False,
    )
