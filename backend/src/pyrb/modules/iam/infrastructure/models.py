"""IAM ORM models.

Metadata is reconciled with migrations 0001-0004 for P1.2-R7.
CheckConstraint names below are suffixes because Base metadata adds ck_<table_name>_
automatically, producing the same full names used by the migrations. PostgreSQL triggers
created by migration 0005 cannot be represented in SQLAlchemy metadata; they must be
verified through direct schema inspection tests.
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
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from pyrb.platform.db import Base


class User(Base):
    __tablename__ = "user"
    __table_args__ = (
        UniqueConstraint("login_identity", name="uq_user_login_identity"),
        {"schema": "iam"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    login_identity: Mapped[str] = mapped_column(String(255), nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    failed_login_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )
    locked_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
    deactivated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )


class LoginThrottle(Base):
    """Per-source failed-login counter for one account (P11C-10).

    State is keyed by (user_id, source_hash) so a single source cannot lock the
    account for every other source. source_hash is a SHA-256 digest of the
    normalized client IP (or the literal missing-source marker), matching the
    no-plaintext-credential handling used for session tokens.
    """

    __tablename__ = "login_throttle"
    __table_args__ = (
        CheckConstraint("failed_login_count >= 0", name="failed_login_count"),
        CheckConstraint("source_hash ~ '^[0-9a-f]{64}$'", name="source_hash_format"),
        ForeignKeyConstraint(
            ["user_id"],
            ["iam.user.id"],
            name="fk_login_throttle_user",
            ondelete="CASCADE",
        ),
        {"schema": "iam"},
    )

    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    source_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    failed_login_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )
    locked_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class Session(Base):
    __tablename__ = "session"
    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_session_token_hash"),
        Index("ix_session_user_id", "user_id"),
        {"schema": "iam"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("iam.user.id", name="fk_session_user", ondelete="CASCADE"),
        nullable=False,
    )
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    csrf_token_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    user_agent: Mapped[str | None] = mapped_column(Text, nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    absolute_expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    idle_expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )


class Permission(Base):
    __tablename__ = "permission"
    __table_args__ = (
        UniqueConstraint("code", name="uq_permission_code"),
        CheckConstraint(
            "code ~ '^[a-z][a-z0-9_]*:[a-z][a-z0-9_.]*$'",
            name="code_format",
        ),
        {"schema": "iam"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    code: Mapped[str] = mapped_column(Text, nullable=False)
    module: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class Role(Base):
    __tablename__ = "role"
    __table_args__ = (
        CheckConstraint("length(name) > 0", name="name_not_empty"),
        CheckConstraint(
            "(is_system AND org_id IS NULL) OR (NOT is_system AND org_id IS NOT NULL)",
            name="system_scope",
        ),
        ForeignKeyConstraint(
            ["org_id"],
            ["org.organization.id"],
            name="fk_role_organization",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "NOT is_platform OR org_id IS NULL",
            name="platform_scope",
        ),
        CheckConstraint(
            "NOT is_platform OR is_system",
            name="platform_system",
        ),
        Index(
            "uq_role_system_name",
            "name",
            unique=True,
            postgresql_where=text("org_id IS NULL"),
        ),
        Index(
            "uq_role_org_name",
            "org_id",
            "name",
            unique=True,
            postgresql_where=text("org_id IS NOT NULL"),
        ),
        Index("ix_role_org_id", "org_id"),
        {"schema": "iam"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    org_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default="",
    )
    is_system: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )
    is_platform: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
    deactivated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )


class RolePermission(Base):
    __tablename__ = "role_permission"
    __table_args__ = (
        UniqueConstraint(
            "role_id",
            "permission_id",
            name="uq_role_permission_role_perm",
        ),
        Index("ix_role_permission_role_id", "role_id"),
        Index("ix_role_permission_permission_id", "permission_id"),
        {"schema": "iam"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    role_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("iam.role.id", name="fk_role_permission_role", ondelete="RESTRICT"),
        nullable=False,
    )
    permission_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "iam.permission.id",
            name="fk_role_permission_permission",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class Membership(Base):
    __tablename__ = "membership"
    __table_args__ = (
        UniqueConstraint("user_id", "org_id", name="uq_membership_user_org"),
        UniqueConstraint("org_id", "id", name="uq_membership_org_id"),
        ForeignKeyConstraint(
            ["org_id"],
            ["org.organization.id"],
            name="fk_membership_organization",
            ondelete="RESTRICT",
        ),
        Index("ix_membership_user_id", "user_id"),
        Index("ix_membership_org_id", "org_id"),
        {"schema": "iam"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("iam.user.id", name="fk_membership_user", ondelete="RESTRICT"),
        nullable=False,
    )
    org_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class Grant(Base):
    __tablename__ = "grant"
    __table_args__ = (
        ForeignKeyConstraint(
            ["org_id", "membership_id"],
            ["iam.membership.org_id", "iam.membership.id"],
            name="fk_grant_membership_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["branch_id", "org_id"],
            ["org.branch.id", "org.branch.organization_id"],
            name="fk_grant_branch_org",
            ondelete="RESTRICT",
        ),
        Index(
            "uq_grant_active",
            "membership_id",
            "role_id",
            unique=True,
            postgresql_where=text("revoked_at IS NULL"),
        ),
        Index(
            "uq_grant_active_branch",
            "branch_id",
            "role_id",
            "membership_id",
            unique=True,
            postgresql_where=text("revoked_at IS NULL AND branch_id IS NOT NULL"),
        ),
        Index("ix_grant_membership_id", "membership_id"),
        Index("ix_grant_role_id", "role_id"),
        Index("ix_grant_branch_id", "branch_id"),
        {"schema": "iam"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    org_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    membership_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    role_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("iam.role.id", name="fk_grant_role", ondelete="RESTRICT"),
        nullable=False,
    )
    branch_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    granted_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("iam.user.id", name="fk_grant_granted_by", ondelete="RESTRICT"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )


class UserBranchAssignment(Base):
    """Explicit assignment of a user to one branch within an organization.

    A user may be assigned to multiple branches. Assignment is organization-scoped:
    the branch must belong to the same organization (composite FK).
    """

    __tablename__ = "user_branch_assignment"
    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id"],
            ["iam.user.id"],
            name="fk_user_branch_assignment_user",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["branch_id", "org_id"],
            ["org.branch.id", "org.branch.organization_id"],
            name="fk_user_branch_assignment_branch_org",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["granted_by_id"],
            ["iam.user.id"],
            name="fk_user_branch_assignment_granted_by",
            ondelete="RESTRICT",
        ),
        Index(
            "uq_user_branch_assignment_active",
            "user_id",
            "branch_id",
            unique=True,
            postgresql_where=text("revoked_at IS NULL"),
        ),
        Index("ix_user_branch_assignment_user_id", "user_id"),
        Index("ix_user_branch_assignment_branch_id", "branch_id"),
        {"schema": "iam"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    branch_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    org_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )
    granted_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class InstallationState(Base):
    """Singleton installation record (P1R-2 P3). id is always 1; the PK is
    the database-enforced one-time bootstrap guard. Never updated."""

    __tablename__ = "installation_state"
    __table_args__ = (
        CheckConstraint("id = 1", name="singleton"),
        ForeignKeyConstraint(
            ["organization_id"],
            ["org.organization.id"],
            name="fk_installation_state_organization",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["admin_user_id"],
            ["iam.user.id"],
            name="fk_installation_state_admin_user",
            ondelete="RESTRICT",
        ),
        {"schema": "iam"},
    )

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    admin_user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    installed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
