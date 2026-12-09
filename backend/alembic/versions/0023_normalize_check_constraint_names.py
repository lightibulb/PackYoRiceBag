"""normalize check constraint names to the ORM naming convention

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-09

Migrations 0001-0022 created CHECK constraints with explicit names that the
Base.metadata naming convention then prefixed again, producing double-prefixed
names such as ck_role_ck_role_name_not_empty. The ORM models use suffix names
that the convention expands to single-prefixed names such as
ck_role_name_not_empty. The two disagreed, so the schema-parity test failed.

This migration renames the database CHECK constraints to the single-prefixed
names the ORM metadata expects. Only CHECK constraints are renamed. Primary
keys, foreign keys, unique constraints, indexes, the audit.event constraints
fixed by 0022, and iam.role ck_role_system_scope fixed by 0020 are untouched.

The downgrade reverses every rename, restoring the double-prefixed names so the
historical migrations' downgrades, which resolve names through the same naming
convention, continue to find them. This keeps the full upgrade/downgrade chain
reversible.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0023"
down_revision: str | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        sa.text(
            "ALTER TABLE iam.permission "
            "RENAME CONSTRAINT ck_permission_ck_permission_code_format "
            "TO ck_permission_code_format"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE iam.role "
            "RENAME CONSTRAINT ck_role_ck_role_name_not_empty "
            "TO ck_role_name_not_empty"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE iam.role "
            "RENAME CONSTRAINT ck_role_ck_role_platform_scope "
            "TO ck_role_platform_scope"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE iam.role "
            "RENAME CONSTRAINT ck_role_ck_role_platform_system "
            "TO ck_role_platform_system"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE org.organization "
            "RENAME CONSTRAINT ck_organization_ck_organization_code_not_empty "
            "TO ck_organization_code_not_empty"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE org.organization "
            "RENAME CONSTRAINT ck_organization_ck_organization_status_allowed "
            "TO ck_organization_status_allowed"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE org.branch "
            "RENAME CONSTRAINT ck_branch_ck_branch_status_allowed "
            "TO ck_branch_status_allowed"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE org.warehouse "
            "RENAME CONSTRAINT ck_warehouse_ck_warehouse_status_allowed "
            "TO ck_warehouse_status_allowed"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE fiscal.fiscal_year "
            "RENAME CONSTRAINT ck_fiscal_year_ck_fiscal_year_label_not_empty "
            "TO ck_fiscal_year_label_not_empty"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE fiscal.fiscal_year "
            "RENAME CONSTRAINT ck_fiscal_year_ck_fiscal_year_start_before_end "
            "TO ck_fiscal_year_start_before_end"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE fiscal.fiscal_year "
            "RENAME CONSTRAINT ck_fiscal_year_ck_fiscal_year_status_allowed "
            "TO ck_fiscal_year_status_allowed"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE fiscal.fiscal_period "
            "RENAME CONSTRAINT ck_fiscal_period_ck_fiscal_period_label_not_empty "
            "TO ck_fiscal_period_label_not_empty"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE fiscal.fiscal_period "
            "RENAME CONSTRAINT ck_fiscal_period_ck_fiscal_period_period_type_allowed "
            "TO ck_fiscal_period_period_type_allowed"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE fiscal.fiscal_period "
            "RENAME CONSTRAINT ck_fiscal_period_ck_fiscal_period_sequence_positive "
            "TO ck_fiscal_period_sequence_positive"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE fiscal.fiscal_period "
            "RENAME CONSTRAINT ck_fiscal_period_ck_fiscal_period_start_before_end "
            "TO ck_fiscal_period_start_before_end"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE fiscal.fiscal_period "
            "RENAME CONSTRAINT ck_fiscal_period_ck_fiscal_period_status_allowed "
            "TO ck_fiscal_period_status_allowed"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE config.setting_value "
            "RENAME CONSTRAINT ck_setting_value_ck_config_setting_value_key "
            "TO ck_setting_value_key"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE config.setting_value "
            "RENAME CONSTRAINT ck_setting_value_ck_config_setting_value_scope "
            "TO ck_setting_value_scope"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE config.setting_value "
            "RENAME CONSTRAINT ck_setting_value_ck_config_setting_value_scope_shape "
            "TO ck_setting_value_scope_shape"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE config.setting_value "
            "RENAME CONSTRAINT ck_setting_value_ck_config_setting_value_version "
            "TO ck_setting_value_version"
        )
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            "ALTER TABLE iam.permission "
            "RENAME CONSTRAINT ck_permission_code_format "
            "TO ck_permission_ck_permission_code_format"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE iam.role "
            "RENAME CONSTRAINT ck_role_name_not_empty "
            "TO ck_role_ck_role_name_not_empty"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE iam.role "
            "RENAME CONSTRAINT ck_role_platform_scope "
            "TO ck_role_ck_role_platform_scope"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE iam.role "
            "RENAME CONSTRAINT ck_role_platform_system "
            "TO ck_role_ck_role_platform_system"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE org.organization "
            "RENAME CONSTRAINT ck_organization_code_not_empty "
            "TO ck_organization_ck_organization_code_not_empty"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE org.organization "
            "RENAME CONSTRAINT ck_organization_status_allowed "
            "TO ck_organization_ck_organization_status_allowed"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE org.branch "
            "RENAME CONSTRAINT ck_branch_status_allowed "
            "TO ck_branch_ck_branch_status_allowed"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE org.warehouse "
            "RENAME CONSTRAINT ck_warehouse_status_allowed "
            "TO ck_warehouse_ck_warehouse_status_allowed"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE fiscal.fiscal_year "
            "RENAME CONSTRAINT ck_fiscal_year_label_not_empty "
            "TO ck_fiscal_year_ck_fiscal_year_label_not_empty"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE fiscal.fiscal_year "
            "RENAME CONSTRAINT ck_fiscal_year_start_before_end "
            "TO ck_fiscal_year_ck_fiscal_year_start_before_end"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE fiscal.fiscal_year "
            "RENAME CONSTRAINT ck_fiscal_year_status_allowed "
            "TO ck_fiscal_year_ck_fiscal_year_status_allowed"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE fiscal.fiscal_period "
            "RENAME CONSTRAINT ck_fiscal_period_label_not_empty "
            "TO ck_fiscal_period_ck_fiscal_period_label_not_empty"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE fiscal.fiscal_period "
            "RENAME CONSTRAINT ck_fiscal_period_period_type_allowed "
            "TO ck_fiscal_period_ck_fiscal_period_period_type_allowed"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE fiscal.fiscal_period "
            "RENAME CONSTRAINT ck_fiscal_period_sequence_positive "
            "TO ck_fiscal_period_ck_fiscal_period_sequence_positive"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE fiscal.fiscal_period "
            "RENAME CONSTRAINT ck_fiscal_period_start_before_end "
            "TO ck_fiscal_period_ck_fiscal_period_start_before_end"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE fiscal.fiscal_period "
            "RENAME CONSTRAINT ck_fiscal_period_status_allowed "
            "TO ck_fiscal_period_ck_fiscal_period_status_allowed"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE config.setting_value "
            "RENAME CONSTRAINT ck_setting_value_key "
            "TO ck_setting_value_ck_config_setting_value_key"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE config.setting_value "
            "RENAME CONSTRAINT ck_setting_value_scope "
            "TO ck_setting_value_ck_config_setting_value_scope"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE config.setting_value "
            "RENAME CONSTRAINT ck_setting_value_scope_shape "
            "TO ck_setting_value_ck_config_setting_value_scope_shape"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE config.setting_value "
            "RENAME CONSTRAINT ck_setting_value_version "
            "TO ck_setting_value_ck_config_setting_value_version"
        )
    )
