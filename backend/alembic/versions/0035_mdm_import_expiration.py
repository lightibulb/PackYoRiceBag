"""mdm import job expiration state (D10)

Revision ID: 0035
Revises: 0034
Create Date: 2026-12-21

Adds the explicit terminal 'expired' lifecycle state for abandoned
uploaded/preview_ready import jobs (owner-approved 90-day policy).

SAFE FOR POPULATED DATABASES: the CHECK only adds a permitted status value and
the trigger only adds transitions from uploaded/preview_ready -> expired.
Existing jobs and rows are not rewritten, so no data reconciliation is needed.

Forward-only behavior: only uploaded/preview_ready jobs may expire; approved,
processing, and terminal jobs are never eligible. No permission seed.

Formatting rule: every SQL statement is a SINGLE literal, lines <= 100 chars.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0035"
down_revision: str | None = "0034"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_STATUS_DROP = "ALTER TABLE mdm.import_job DROP CONSTRAINT ck_import_job_status_allowed"

_STATUS_ADD = """
ALTER TABLE mdm.import_job
    ADD CONSTRAINT ck_import_job_status_allowed
    CHECK (status IN
           ('uploaded','preview_ready','validation_failed','approved',
            'processing','completed','completed_with_errors','failed','expired'))
"""

_STATUS_ADD_PREVIOUS = """
ALTER TABLE mdm.import_job
    ADD CONSTRAINT ck_import_job_status_allowed
    CHECK (status IN
           ('uploaded','preview_ready','validation_failed','approved',
            'processing','completed','completed_with_errors','failed'))
"""

_GUARD = """
CREATE OR REPLACE FUNCTION mdm.fn_import_job_guard() RETURNS trigger AS $fn$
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
             AND NEW.status IN ('preview_ready','validation_failed','expired'))
            OR (OLD.status = 'preview_ready'
                AND NEW.status IN ('approved','expired'))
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

# Exact 0029 body, restored on downgrade.
_PREVIOUS_GUARD = """
CREATE OR REPLACE FUNCTION mdm.fn_import_job_guard() RETURNS trigger AS $fn$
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


def upgrade() -> None:
    op.execute(sa.text(_STATUS_DROP))
    op.execute(sa.text(_STATUS_ADD))
    op.execute(sa.text(_GUARD))


def downgrade() -> None:
    op.execute(sa.text(_PREVIOUS_GUARD))
    op.execute(sa.text(_STATUS_DROP))
    op.execute(sa.text(_STATUS_ADD_PREVIOUS))
