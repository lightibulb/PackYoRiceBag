"""audit integrity, vocabulary parity, truncate protection, platform read capability

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-07

Batch D. Forward-only correction; migrations 0009/0012 are NOT edited.

1. Renames audit CHECK constraints to the names the ORM naming convention produces
   (ck_event_*). Table name is "event"; the convention does not include the schema,
   so the historical ck_audit_event_* names could never match ORM metadata.
2. Adds the severity CHECK the catalogue always claimed existed, plus schema_version
   and actor-consistency checks.
3. Blocks TRUNCATE with a statement trigger and marks both triggers ENABLE ALWAYS so
   they still fire under session_replication_role=replica.
4. Seeds iam:platform.audit.read (frozen literal, R6 discipline).

Privileges are NOT changed here: runtime-role separation is an operational step
(scripts/provision-audit-privileges.sql) proven by a non-superuser regression test.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ACTOR = "actor_type IN ('user','system','service','anonymous')"
_OUTCOME = "outcome IN ('success','denied','failed')"
_CATEGORY = (
    "category IN ('auth','access_control','organizational','system_config','business','fiscal')"
)
_SEVERITY = "severity IN ('info','warning','critical')"
_VERSION = "schema_version >= 1"
_CONSISTENCY = "actor_type <> 'user' OR actor_user_id IS NOT NULL"

_NO_TRUNCATE = """
CREATE FUNCTION audit.fn_event_no_truncate() RETURNS trigger AS $fn$
BEGIN
    RAISE EXCEPTION 'audit.event_truncate_forbidden' USING ERRCODE = '23514';
END
$fn$ LANGUAGE plpgsql;
"""

_SEED = (
    "01936f00-0000-7000-8000-0000000000f1",
    "iam:platform.audit.read",
    "audit",
    "Read platform-wide audit events that carry no organization scope.",
)


def upgrade() -> None:
    for old in ("ck_audit_event_actor_type", "ck_audit_event_outcome", "ck_audit_event_category"):
        op.drop_constraint(old, "event", schema="audit", type_="check")

    op.create_check_constraint("ck_event_actor_type", "event", _ACTOR, schema="audit")
    op.create_check_constraint("ck_event_outcome", "event", _OUTCOME, schema="audit")
    op.create_check_constraint("ck_event_category", "event", _CATEGORY, schema="audit")
    op.create_check_constraint("ck_event_severity", "event", _SEVERITY, schema="audit")
    op.create_check_constraint("ck_event_schema_version", "event", _VERSION, schema="audit")
    op.create_check_constraint("ck_event_actor_consistency", "event", _CONSISTENCY, schema="audit")

    op.execute(_NO_TRUNCATE)
    op.execute(
        "CREATE TRIGGER tg_audit_event_no_truncate BEFORE TRUNCATE ON audit.event "
        "FOR EACH STATEMENT EXECUTE FUNCTION audit.fn_event_no_truncate()"
    )
    op.execute("ALTER TABLE audit.event ENABLE ALWAYS TRIGGER tg_audit_event_immutable")
    op.execute("ALTER TABLE audit.event ENABLE ALWAYS TRIGGER tg_audit_event_no_truncate")

    identifier, code, module, description = _SEED
    op.get_bind().execute(
        sa.text(
            "INSERT INTO iam.permission (id, code, module, description) "
            "VALUES (:id, :code, :module, :description) ON CONFLICT (code) DO NOTHING"
        ),
        {"id": identifier, "code": code, "module": module, "description": description},
    )


def downgrade() -> None:
    op.get_bind().execute(
        sa.text("DELETE FROM iam.permission WHERE code = :code"), {"code": _SEED[1]}
    )
    op.execute("ALTER TABLE audit.event DISABLE ALWAYS TRIGGER tg_audit_event_no_truncate")
    op.execute("ALTER TABLE audit.event DISABLE ALWAYS TRIGGER tg_audit_event_immutable")
    op.execute("DROP TRIGGER IF EXISTS tg_audit_event_no_truncate ON audit.event")
    op.execute("DROP FUNCTION IF EXISTS audit.fn_event_no_truncate()")
    for name in (
        "ck_event_actor_consistency",
        "ck_event_schema_version",
        "ck_event_severity",
        "ck_event_category",
        "ck_event_outcome",
        "ck_event_actor_type",
    ):
        op.drop_constraint(name, "event", schema="audit", type_="check")
    op.create_check_constraint("ck_audit_event_actor_type", "event", _ACTOR, schema="audit")
    op.create_check_constraint("ck_audit_event_outcome", "event", _OUTCOME, schema="audit")
    op.create_check_constraint("ck_audit_event_category", "event", _CATEGORY, schema="audit")
