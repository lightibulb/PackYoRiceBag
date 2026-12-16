"""mdm import row state machine (Phase 2 remediation F9)

Revision ID: 0030
Revises: 0029
Create Date: 2026-12-15

0029 guarded only row IDENTITY (organization / job / row_number). The status
CHECK restricted the SET of statuses but not the transitions, so direct SQL
could move a row from 'created' back to 'pending', or resurrect a terminal row.

This migration replaces mdm.fn_import_row_guard with identity immutability PLUS
the legal transition graph, derived from the actual application paths:

    pending -> blocked | already_exists        (preview)
    pending -> created | failed | already_exists (execute)
    failed  -> created | already_exists        (retry)
    created / already_exists / blocked          (terminal, no outgoing)

A status value that does not change is always permitted: payload retention and
updated_at maintenance rely on that.

SAFE FOR POPULATED DATABASES: a BEFORE UPDATE transition trigger constrains
FUTURE transitions only. No existing static row can violate it, so no data
reconciliation is required. Deliberately NOT added here: any constraint that
inspects existing state (for example "terminal rows must have NULL payload"),
which would require reconciliation first.

CREATE OR REPLACE FUNCTION keeps the existing trigger binding; no table rewrite
and no long ACCESS EXCLUSIVE lock on mdm.import_row.

Formatting rule (0026/0027 lesson): every SQL statement is a SINGLE literal and
every physical line stays within 100 characters. No permission seed: the frozen
seed list in test_migration_history is deliberately NOT extended.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0030"
down_revision: str | None = "0029"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_GUARDED = """
CREATE OR REPLACE FUNCTION mdm.fn_import_row_guard() RETURNS trigger AS $fn$
BEGIN
    IF NEW.organization_id IS DISTINCT FROM OLD.organization_id
       OR NEW.job_id IS DISTINCT FROM OLD.job_id
       OR NEW.row_number IS DISTINCT FROM OLD.row_number THEN
        RAISE EXCEPTION 'mdm.import_row_scope_immutable'
            USING ERRCODE = '23514';
    END IF;
    IF NEW.status IS DISTINCT FROM OLD.status THEN
        IF NOT (
            (OLD.status = 'pending'
             AND NEW.status IN ('blocked','already_exists','created','failed'))
            OR (OLD.status = 'failed'
                AND NEW.status IN ('created','already_exists'))
        ) THEN
            RAISE EXCEPTION 'mdm.import_row_transition_invalid'
                USING ERRCODE = '23514';
        END IF;
    END IF;
    RETURN NEW;
END
$fn$ LANGUAGE plpgsql;
"""

# Exact 0029 body, restored on downgrade.
_IDENTITY_ONLY = """
CREATE OR REPLACE FUNCTION mdm.fn_import_row_guard() RETURNS trigger AS $fn$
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


def upgrade() -> None:
    op.execute(sa.text(_GUARDED))


def downgrade() -> None:
    op.execute(sa.text(_IDENTITY_ONLY))
