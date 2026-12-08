"""role organization integrity and constraint-name parity

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-07

Batch H. Forward-only; migrations 0003/0006/0013 are NOT edited.

H1: iam.role.org_id gains a real FK to org.organization, and the scope invariant
becomes BIDIRECTIONAL. The old check only forbade a system role from carrying an
org; it allowed a NON-system role to be globally scoped (org_id NULL), which would
make a custom role visible in every organization.

H4: config CHECK constraints are renamed to the names the ORM naming convention
produces. The convention is ck_<table_name>_<suffix> and table_name is
"setting_value", so the historical ck_config_setting_value_* names could never
match ORM metadata.
"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_SCOPE_BIDIRECTIONAL = (
    "(is_system AND org_id IS NULL) OR (NOT is_system AND org_id IS NOT NULL)"
)
_SCOPE_ORIGINAL = "NOT is_system OR org_id IS NULL"

_CONFIG_RENAMES = (
    ("ck_config_setting_value_scope", "ck_setting_value_scope"),
    ("ck_config_setting_value_scope_shape", "ck_setting_value_scope_shape"),
    ("ck_config_setting_value_version", "ck_setting_value_version"),
    ("ck_config_setting_value_key", "ck_setting_value_key"),
)


def upgrade() -> None:
    op.create_foreign_key(
        "fk_role_organization",
        "role",
        "organization",
        ["org_id"],
        ["id"],
        source_schema="iam",
        referent_schema="org",
        ondelete="RESTRICT",
    )
    op.drop_constraint("ck_role_system_scope", "role", schema="iam", type_="check")
    op.create_check_constraint(
        "ck_role_system_scope", "role", _SCOPE_BIDIRECTIONAL, schema="iam"
    )
    for old, new in _CONFIG_RENAMES:
        op.execute(
            f'ALTER TABLE config.setting_value RENAME CONSTRAINT "{old}" TO "{new}"'
        )


def downgrade() -> None:
    for old, new in _CONFIG_RENAMES:
        op.execute(
            f'ALTER TABLE config.setting_value RENAME CONSTRAINT "{new}" TO "{old}"'
        )
    op.drop_constraint("ck_role_system_scope", "role", schema="iam", type_="check")
    op.create_check_constraint(
        "ck_role_system_scope", "role", _SCOPE_ORIGINAL, schema="iam"
    )
    op.drop_constraint("fk_role_organization", "role", schema="iam", type_="foreignkey")
