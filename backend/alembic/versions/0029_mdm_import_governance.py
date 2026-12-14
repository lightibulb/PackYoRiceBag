"""mdm master-data import governance (P2.5)

Revision ID: 0029
Revises: 0028
Create Date: 2026-12-14

Two tables only. Import jobs and row-level results. No mapping-profile table:
CSV headers ARE the supported field names, validated against a code-owned
registry, so a persisted mapping would be redundant.

Uploaded files are NEVER stored. Only a bounded, mapped, normalized row payload
is persisted, and it is cleared once the row is created. That payload is the
justification for JSONB here: retry needs the row data and the file is gone.

State machine is enforced by a BEFORE UPDATE trigger, not only by application
code. Preview is a precondition of approval/execution at the DATABASE layer via
a CHECK on previewed_at.

entity_id on a row is deliberately NOT a foreign key: it references one of seven
different master-data tables. Referential integrity comes from the creating
command handler, which owns the write.

Permission seed is FROZEN literals (R6). Grants NOTHING to any role.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0029"
down_revision: str | None = "0028"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_JOB = """
CREATE TABLE mdm.import_job (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    entity_type VARCHAR(32) NOT NULL,
    mode VARCHAR(16) NOT NULL DEFAULT 'create_only',
    status VARCHAR(24) NOT NULL DEFAULT 'uploaded',
    file_name VARCHAR(255) NOT NULL,
    file_sha256 VARCHAR(64) NOT NULL,
    byte_size INTEGER NOT NULL,
    row_count INTEGER NOT NULL DEFAULT 0,
    created_count INTEGER NOT NULL DEFAULT 0,
    failed_count INTEGER NOT NULL DEFAULT 0,
    blocked_count INTEGER NOT NULL DEFAULT 0,
    exists_count INTEGER NOT NULL DEFAULT 0,
    warning_count INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    previewed_at TIMESTAMPTZ,
    approved_at TIMESTAMPTZ,
    executed_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    created_by_id UUID NOT NULL,
    approved_by_id UUID,
    executed_by_id UUID,
    CONSTRAINT pk_import_job PRIMARY KEY (id),
    CONSTRAINT uq_import_job_org_id UNIQUE (organization_id, id),
    CONSTRAINT ck_import_job_entity_type_allowed
        CHECK (entity_type IN
               ('party','product_category','product','product_attribute',
                'unit','product_unit','product_conversion')),
    CONSTRAINT ck_import_job_mode_allowed CHECK (mode IN ('create_only')),
    CONSTRAINT ck_import_job_status_allowed
        CHECK (status IN
               ('uploaded','preview_ready','validation_failed','approved',
                'processing','completed','completed_with_errors','failed')),
    CONSTRAINT ck_import_job_sha_format CHECK (file_sha256 ~ '^[0-9a-f]{64}$'),
    CONSTRAINT ck_import_job_file_name_not_empty CHECK (length(file_name) > 0),
    CONSTRAINT ck_import_job_byte_size_positive CHECK (byte_size > 0),
    CONSTRAINT ck_import_job_counts_non_negative
        CHECK (row_count >= 0 AND created_count >= 0 AND failed_count >= 0
               AND blocked_count >= 0 AND exists_count >= 0
               AND warning_count >= 0),
    CONSTRAINT ck_import_job_preview_before_approval
        CHECK (status NOT IN
               ('approved','processing','completed','completed_with_errors','failed')
               OR previewed_at IS NOT NULL),
    CONSTRAINT fk_import_job_organization FOREIGN KEY (organization_id)
        REFERENCES org.organization (id) ON DELETE RESTRICT,
    CONSTRAINT fk_import_job_created_by FOREIGN KEY (created_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_import_job_approved_by FOREIGN KEY (approved_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_import_job_executed_by FOREIGN KEY (executed_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT
)
"""

_ROW = """
CREATE TABLE mdm.import_row (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    job_id UUID NOT NULL,
    row_number INTEGER NOT NULL,
    natural_key VARCHAR(255) NOT NULL,
    status VARCHAR(16) NOT NULL DEFAULT 'pending',
    payload JSONB,
    entity_id UUID,
    error_code VARCHAR(64),
    error_field VARCHAR(64),
    error_detail VARCHAR(500),
    warning_detail VARCHAR(500),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT pk_import_row PRIMARY KEY (id),
    CONSTRAINT uq_import_row_job_number UNIQUE (job_id, row_number),
    CONSTRAINT ck_import_row_status_allowed
        CHECK (status IN
               ('pending','blocked','created','failed','already_exists')),
    CONSTRAINT ck_import_row_number_positive CHECK (row_number >= 1),
    CONSTRAINT ck_import_row_created_has_entity
        CHECK (status <> 'created' OR entity_id IS NOT NULL),
    CONSTRAINT ck_import_row_blocked_has_error
        CHECK (status <> 'blocked' OR error_code IS NOT NULL),
    CONSTRAINT ck_import_row_failed_has_error
        CHECK (status <> 'failed' OR error_code IS NOT NULL),
    CONSTRAINT fk_import_row_job_org FOREIGN KEY (organization_id, job_id)
        REFERENCES mdm.import_job (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_import_row_organization FOREIGN KEY (organization_id)
        REFERENCES org.organization (id) ON DELETE RESTRICT
)
"""

_INDEXES = (
    """
CREATE INDEX ix_import_job_org_status
    ON mdm.import_job (organization_id, status)
""",
    """
CREATE INDEX ix_import_job_org_entity
    ON mdm.import_job (organization_id, entity_type)
""",
    """
CREATE INDEX ix_import_job_org_sha
    ON mdm.import_job (organization_id, file_sha256)
""",
    """
CREATE INDEX ix_import_row_organization_id
    ON mdm.import_row (organization_id)
""",
    """
CREATE INDEX ix_import_row_job_status
    ON mdm.import_row (job_id, status)
""",
)

_GUARD = """
CREATE FUNCTION mdm.fn_import_job_guard() RETURNS trigger AS $fn$
BEGIN
    IF NEW.organization_id IS DISTINCT FROM OLD.organization_id
       OR NEW.entity_type IS DISTINCT FROM OLD.entity_type
       OR NEW.mode IS DISTINCT FROM OLD.mode
       OR NEW.file_sha256 IS DISTINCT FROM OLD.file_sha256
       OR NEW.file_name IS DISTINCT FROM OLD.file_name
       OR NEW.byte_size IS DISTINCT FROM OLD.byte_size
       OR NEW.created_by_id IS DISTINCT FROM OLD.created_by_id THEN
        RAISE EXCEPTION 'mdm.import_job_definition_immutable'
            USING ERRCODE = '23514';
    END IF;
    IF NEW.status IS DISTINCT FROM OLD.status THEN
        IF NOT (
            (OLD.status = 'uploaded'
             AND NEW.status IN ('preview_ready','validation_failed'))
            OR (OLD.status = 'preview_ready' AND NEW.status = 'approved')
            OR (OLD.status = 'approved' AND NEW.status = 'processing')
            OR (OLD.status = 'processing'
                AND NEW.status IN
                    ('completed','completed_with_errors','failed'))
            OR (OLD.status IN ('completed_with_errors','failed')
                AND NEW.status = 'approved')
        ) THEN
            RAISE EXCEPTION 'mdm.import_job_transition_invalid'
                USING ERRCODE = '23514';
        END IF;
    END IF;
    RETURN NEW;
END
$fn$ LANGUAGE plpgsql;
"""

_ROW_GUARD = """
CREATE FUNCTION mdm.fn_import_row_guard() RETURNS trigger AS $fn$
BEGIN
    IF NEW.organization_id IS DISTINCT FROM OLD.organization_id
       OR NEW.job_id IS DISTINCT FROM OLD.job_id
       OR NEW.row_number IS DISTINCT FROM OLD.row_number THEN
        RAISE EXCEPTION 'mdm.import_row_scope_immutable'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END
$fn$ LANGUAGE plpgsql;
"""

_TRIGGERS = (
    """
CREATE TRIGGER tg_import_job_guard
BEFORE UPDATE ON mdm.import_job
FOR EACH ROW EXECUTE FUNCTION mdm.fn_import_job_guard()
""",
    """
CREATE TRIGGER tg_import_row_guard
BEFORE UPDATE ON mdm.import_row
FOR EACH ROW EXECUTE FUNCTION mdm.fn_import_row_guard()
""",
)

_DROP_TRIGGERS = (
    "DROP TRIGGER IF EXISTS tg_import_row_guard ON mdm.import_row",
    "DROP TRIGGER IF EXISTS tg_import_job_guard ON mdm.import_job",
)
_DROP_FUNCTIONS = (
    "DROP FUNCTION IF EXISTS mdm.fn_import_row_guard()",
    "DROP FUNCTION IF EXISTS mdm.fn_import_job_guard()",
)
_DROP_TABLES = (
    "DROP TABLE mdm.import_row",
    "DROP TABLE mdm.import_job",
)

# Frozen RFC 9562 version-7 shaped constants. Descriptions MUST match
# mdm/application/import_permissions.py (contract test pins both).
_PERMISSIONS: tuple[tuple[str, str, str], ...] = (
    (
        "01936f00-0000-7000-8000-0000000001f1",
        "mdm:governance.read",
        "Run read-only master-data governance and quality scans.",
    ),
    (
        "01936f00-0000-7000-8000-0000000001f2",
        "mdm:imports.read",
        "List import jobs and read their validation and result reports.",
    ),
    (
        "01936f00-0000-7000-8000-0000000001f3",
        "mdm:imports.create",
        "Upload a master-data import file and create an import job.",
    ),
    (
        "01936f00-0000-7000-8000-0000000001f4",
        "mdm:imports.preview",
        "Validate and preview an import job without changing master data.",
    ),
    (
        "01936f00-0000-7000-8000-0000000001f5",
        "mdm:imports.execute",
        "Approve and execute a previewed import job.",
    ),
    (
        "01936f00-0000-7000-8000-0000000001f6",
        "mdm:master_data.export",
        "Export supported master data as CSV within the organization.",
    ),
)


def upgrade() -> None:
    op.execute(sa.text(_JOB))
    op.execute(sa.text(_ROW))
    for stmt in _INDEXES:
        op.execute(sa.text(stmt))
    op.execute(sa.text(_GUARD))
    op.execute(sa.text(_ROW_GUARD))
    for stmt in _TRIGGERS:
        op.execute(sa.text(stmt))
    bind = op.get_bind()
    insert = sa.text("""
INSERT INTO iam.permission (id, code, module, description)
VALUES (:id, :code, :module, :description) ON CONFLICT (code) DO NOTHING
""")
    for identifier, code, description in _PERMISSIONS:
        bind.execute(
            insert,
            {"id": identifier, "code": code, "module": "mdm", "description": description},
        )


def downgrade() -> None:
    bind = op.get_bind()
    # RESTRICT blocks while roles reference the capabilities (0004 pattern).
    for _, code, _ in _PERMISSIONS:
        bind.execute(
            sa.text("DELETE FROM iam.permission WHERE code = :code"),
            {"code": code},
        )
    for stmt in _DROP_TRIGGERS:
        op.execute(sa.text(stmt))
    for stmt in _DROP_FUNCTIONS:
        op.execute(sa.text(stmt))
    for stmt in _DROP_TABLES:
        op.execute(sa.text(stmt))
    # The mdm schema is NOT dropped: 0025-0027 own the master-data tables.
