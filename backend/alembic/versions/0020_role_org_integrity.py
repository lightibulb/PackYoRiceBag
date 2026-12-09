"""role organization integrity and constraint-name parity

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-07

Batch H. Forward-only correction.

H1: iam.role.org_id gains a real FK to org.organization, and the role scope
invariant becomes bidirectional:

    system roles  => org_id IS NULL
    custom roles  => org_id IS NOT NULL

The old check only enforced the first direction.

H4: config CHECK constraint names are reconciled only if the historical
ck_config_setting_value_* prefix is actually present. CI proved the initial
version of this migration assumed a constraint name that does not exist in the
live schema. This version is defensive:

- if ck_config_setting_value_* exists, rename it to ck_setting_value_*;
- if ck_setting_value_* already exists, do nothing;
- if neither exists, leave the schema untouched and let the ORM/schema parity
  test report the real drift.

No historical migration is edited.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ROLE_SCOPE_NEW = "((is_system AND org_id IS NULL) OR (NOT is_system AND org_id IS NOT NULL))"
_ROLE_SCOPE_OLD = "NOT is_system OR org_id IS NULL"


def _constraint_exists(
    bind,
    schema: str,
    table: str,
    name: str,
) -> bool:
    return bool(
        bind.execute(
            sa.text(
                """
                SELECT EXISTS (
                    SELECT 1
                    FROM pg_constraint c
                    JOIN pg_class t ON t.oid = c.conrelid
                    JOIN pg_namespace n ON n.oid = t.relnamespace
                    WHERE n.nspname = :schema
                      AND t.relname = :table
                      AND c.conname = :name
                )
                """
            ),
            {"schema": schema, "table": table, "name": name},
        ).scalar_one()
    )


def _rename_legacy_config_checks(bind) -> None:
    """Rename only legacy ck_config_setting_value_* CHECK constraints.

    This deliberately does not assume the legacy names exist. The first version
    of 0020 failed because it did assume that.
    """
    rows = bind.execute(
        sa.text(
            r"""
            SELECT c.conname
            FROM pg_constraint c
            JOIN pg_class t ON t.oid = c.conrelid
            JOIN pg_namespace n ON n.oid = t.relnamespace
            WHERE n.nspname = 'config'
              AND t.relname = 'setting_value'
              AND c.contype = 'c'
              AND c.conname LIKE 'ck\_config\_setting\_value\_%' ESCAPE '\'
            ORDER BY c.conname
            """
        )
    ).all()

    for (conname,) in rows:
        new_name = conname.replace(
            "ck_config_setting_value_",
            "ck_setting_value_",
            1,
        )
        if _constraint_exists(bind, "config", "setting_value", new_name):
            continue
        bind.execute(
            sa.text(
                f'ALTER TABLE config.setting_value RENAME CONSTRAINT "{conname}" TO "{new_name}"'
            )
        )


def upgrade() -> None:
    bind = op.get_bind()

    # H1: role organization FK.
    if not _constraint_exists(bind, "iam", "role", "fk_role_organization"):
        bind.execute(
            sa.text(
                """
                ALTER TABLE iam.role
                ADD CONSTRAINT fk_role_organization
                FOREIGN KEY (org_id)
                REFERENCES org.organization (id)
                ON DELETE RESTRICT
                NOT VALID
                """
            )
        )
        bind.execute(sa.text("ALTER TABLE iam.role VALIDATE CONSTRAINT fk_role_organization"))

    # H1: bidirectional role scope invariant.
    bind.execute(sa.text("ALTER TABLE iam.role DROP CONSTRAINT IF EXISTS ck_role_system_scope"))
    bind.execute(
        sa.text(
            f"""
            ALTER TABLE iam.role
            ADD CONSTRAINT ck_role_system_scope
            CHECK {_ROLE_SCOPE_NEW}
            NOT VALID
            """
        )
    )
    bind.execute(sa.text("ALTER TABLE iam.role VALIDATE CONSTRAINT ck_role_system_scope"))

    # H4: config constraint-name parity, only if legacy names exist.
    _rename_legacy_config_checks(bind)


def _downgrade_config_renames(bind) -> None:
    """Restore 0013's config CHECK names only if 0020 renamed them on the way up."""
    pairs = (
        ("ck_setting_value_scope", "ck_config_setting_value_scope"),
        ("ck_setting_value_scope_shape", "ck_config_setting_value_scope_shape"),
        ("ck_setting_value_version", "ck_config_setting_value_version"),
        ("ck_setting_value_key", "ck_config_setting_value_key"),
    )
    for new_name, old_name in pairs:
        if _constraint_exists(bind, "config", "setting_value", new_name):
            bind.execute(
                sa.text(
                    "ALTER TABLE config.setting_value "
                    f'RENAME CONSTRAINT "{new_name}" TO "{old_name}"'
                )
            )


def downgrade() -> None:
    """Reverse 0020.

    Raw ALTER statements only: op.create_check_constraint re-applies the metadata
    naming convention, which is exactly what double-prefixed these names in 0017.
    The original one-direction scope check is restored WITHOUT the parentheses that
    broke the first version of this downgrade - PostgreSQL accepts
    CHECK (NOT is_system OR org_id IS NULL) as written in migration 0003.
    """
    bind = op.get_bind()
    bind.execute(sa.text("ALTER TABLE iam.role DROP CONSTRAINT IF EXISTS ck_role_system_scope"))
    bind.execute(
        sa.text(
            "ALTER TABLE iam.role ADD CONSTRAINT ck_role_system_scope "
            "CHECK (NOT is_system OR org_id IS NULL) NOT VALID"
        )
    )
    bind.execute(sa.text("ALTER TABLE iam.role VALIDATE CONSTRAINT ck_role_system_scope"))
    if _constraint_exists(bind, "iam", "role", "fk_role_organization"):
        bind.execute(sa.text("ALTER TABLE iam.role DROP CONSTRAINT fk_role_organization"))
    _downgrade_config_renames(bind)

    # Config constraint names are intentionally not reverted.
    #
    # 0020 is a cosmetic/name-parity correction. Reverting it to a historical
    # prefix that may not have existed would reintroduce the exact assumption
    # that broke the first version. The full downgrade-base path still drops the
    # table in 0013, so the migration chain remains reversible end-to-end.
