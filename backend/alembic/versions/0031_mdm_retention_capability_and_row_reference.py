"""mdm retention capability and import row reference immutability

Revision ID: 0031
Revises: 0030
Create Date: 2026-12-16

Two forward-only changes.

1. Seeds mdm:imports.retention.manage. Executing an import must not confer the
   ability to permanently delete stored payloads. Grants NOTHING to any role;
   existing deployments attach it via the org-admin bootstrap.

2. Extends mdm.fn_import_row_guard so entity_id is IMMUTABLE once non-null.
   A created row must never be silently repointed at a different entity.

SAFE FOR POPULATED DATABASES: the added rule is a BEFORE UPDATE constraint on a
CHANGE, so no existing static row can violate it. Deliberately NOT added: a CHECK
requiring entity_id for 'already_exists' rows, because the execution conflict path
legitimately records already_exists without knowing the id; and no polymorphic
foreign key, because entity_id references seven different tables and a
conventional FK cannot express that honestly.

Formatting rule: every SQL statement is a SINGLE literal, lines <= 100 chars.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0031"
down_revision: str | None = "0030"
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
    IF OLD.entity_id IS NOT NULL
       AND NEW.entity_id IS DISTINCT FROM OLD.entity_id THEN
        RAISE EXCEPTION 'mdm.import_row_entity_reference_immutable'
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

# Exact 0030 body, restored on downgrade.
_PREVIOUS = """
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

# Frozen RFC 9562 v7-shaped constant. MUST match import_permissions.py.
_PERMISSIONS: tuple[tuple[str, str, str], ...] = (
    ("01936f00-0000-7000-8000-0000000001f7", "mdm:imports.retention.manage",
     "Manage retention of stored import payloads."),
)


def upgrade() -> None:
    op.execute(sa.text(_GUARDED))
    bind = op.get_bind()
    insert = sa.text("""
INSERT INTO iam.permission (id, code, module, description)
VALUES (:id, :code, :module, :description) ON CONFLICT (code) DO NOTHING
""")
    for identifier, code, description in _PERMISSIONS:
        bind.execute(
            insert,
            {"id": identifier, "code": code, "module": "mdm",
             "description": description},
        )


def downgrade() -> None:
    bind = op.get_bind()
    # RESTRICT blocks while roles reference the capability (0004 pattern).
    for _, code, _ in _PERMISSIONS:
        bind.execute(
            sa.text("DELETE FROM iam.permission WHERE code = :code"), {"code": code}
        )
    op.execute(sa.text(_PREVIOUS))
