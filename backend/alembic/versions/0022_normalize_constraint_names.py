"""normalize constraint names to the ORM naming convention

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-08

Corrects naming drift between the ORM convention (ck_<table>_<suffix> and
pk_<table>) and earlier migrations that passed already-prefixed names to
op.create_check_constraint, which re-applies the convention and double-prefixes.

Uses raw ALTER ... RENAME CONSTRAINT and ADD CONSTRAINT, which do NOT re-apply the
naming convention, so the names land exactly as the ORM metadata expects. Downgrade
reverses the renames so earlier migrations' downgrades still target their names.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0022"
down_revision: str | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # audit.event: double-prefixed CHECKs -> convention names
    op.execute(
        sa.text(
            "ALTER TABLE audit.event "
            "RENAME CONSTRAINT ck_event_ck_event_actor_type TO ck_event_actor_type"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE audit.event "
            "RENAME CONSTRAINT ck_event_ck_event_outcome TO ck_event_outcome"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE audit.event "
            "RENAME CONSTRAINT ck_event_ck_event_category TO ck_event_category"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE audit.event "
            "RENAME CONSTRAINT ck_event_ck_event_severity TO ck_event_severity"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE audit.event "
            "RENAME CONSTRAINT ck_event_ck_event_schema_version "
            "TO ck_event_schema_version"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE audit.event "
            "RENAME CONSTRAINT ck_event_ck_event_actor_consistency "
            "TO ck_event_actor_consistency"
        )
    )
    # audit.event: schema-prefixed PK -> pk_<table>
    op.execute(sa.text("ALTER TABLE audit.event RENAME CONSTRAINT pk_audit_event TO pk_event"))

    # config.setting_value: schema-prefixed PK -> pk_<table>
    op.execute(
        sa.text(
            "ALTER TABLE config.setting_value "
            "RENAME CONSTRAINT pk_config_setting_value TO pk_setting_value"
        )
    )

    # iam.role: drop the stray double-prefixed scope check, then guarantee a single
    # bidirectional ck_role_system_scope regardless of prior state.
    op.execute(
        sa.text("ALTER TABLE iam.role DROP CONSTRAINT IF EXISTS ck_role_ck_role_system_scope")
    )
    op.execute(sa.text("ALTER TABLE iam.role DROP CONSTRAINT IF EXISTS ck_role_system_scope"))
    op.execute(
        sa.text(
            "ALTER TABLE iam.role ADD CONSTRAINT ck_role_system_scope "
            "CHECK ((is_system AND org_id IS NULL) "
            "OR (NOT is_system AND org_id IS NOT NULL)) NOT VALID"
        )
    )
    op.execute(sa.text("ALTER TABLE iam.role VALIDATE CONSTRAINT ck_role_system_scope"))


def downgrade() -> None:
    # iam.role: leave the single bidirectional check in place. 0020.downgrade and
    # 0003.downgrade manage the role scope/table later in the chain, so restoring
    # the stray double-prefixed duplicate here is unnecessary and would be wrong.

    # config.setting_value PK reverse
    op.execute(
        sa.text(
            "ALTER TABLE config.setting_value "
            "RENAME CONSTRAINT pk_setting_value TO pk_config_setting_value"
        )
    )

    # audit.event reverse renames
    op.execute(sa.text("ALTER TABLE audit.event RENAME CONSTRAINT pk_event TO pk_audit_event"))
    op.execute(
        sa.text(
            "ALTER TABLE audit.event "
            "RENAME CONSTRAINT ck_event_actor_consistency "
            "TO ck_event_ck_event_actor_consistency"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE audit.event "
            "RENAME CONSTRAINT ck_event_schema_version "
            "TO ck_event_ck_event_schema_version"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE audit.event "
            "RENAME CONSTRAINT ck_event_severity TO ck_event_ck_event_severity"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE audit.event "
            "RENAME CONSTRAINT ck_event_category TO ck_event_ck_event_category"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE audit.event "
            "RENAME CONSTRAINT ck_event_outcome TO ck_event_ck_event_outcome"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE audit.event "
            "RENAME CONSTRAINT ck_event_actor_type TO ck_event_ck_event_actor_type"
        )
    )
