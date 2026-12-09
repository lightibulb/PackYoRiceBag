"""fix constraint naming convention

Revision ID: 0021
Revises: 0020
Create Date: 2026-12-08

Corrects double-prefixed constraint names caused by migrations specifying full names
while SQLAlchemy's naming convention expected suffixes only.

This migration renames constraints to match what the ORM metadata expects.
All renames are conditional - only executed if the source constraint exists
and the target does not.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0021"
down_revision: str | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Mapping of (schema, table, wrong_name) -> correct_name
# Only rename if wrong_name exists AND correct_name doesn't exist
RENAMES = [
    # iam.permission
    (
        "iam",
        "permission",
        "ck_permission_ck_permission_code_format",
        "ck_permission_code_format",
    ),
    # iam.role
    (
        "iam",
        "role",
        "ck_role_ck_role_name_not_empty",
        "ck_role_name_not_empty",
    ),
    (
        "iam",
        "role",
        "ck_role_ck_role_system_scope",
        "ck_role_system_scope",
    ),
    (
        "iam",
        "role",
        "ck_role_ck_role_platform_scope",
        "ck_role_platform_scope",
    ),
    (
        "iam",
        "role",
        "ck_role_ck_role_platform_system",
        "ck_role_platform_system",
    ),
    # org.organization
    (
        "org",
        "organization",
        "ck_organization_ck_organization_code_not_empty",
        "ck_organization_code_not_empty",
    ),
    (
        "org",
        "organization",
        "ck_organization_ck_organization_status_allowed",
        "ck_organization_status_allowed",
    ),
    # org.branch
    (
        "org",
        "branch",
        "ck_branch_ck_branch_status_allowed",
        "ck_branch_status_allowed",
    ),
    # org.warehouse
    (
        "org",
        "warehouse",
        "ck_warehouse_ck_warehouse_status_allowed",
        "ck_warehouse_status_allowed",
    ),
    # fiscal.fiscal_year
    (
        "fiscal",
        "fiscal_year",
        "ck_fiscal_year_ck_fiscal_year_start_before_end",
        "ck_fiscal_year_start_before_end",
    ),
    (
        "fiscal",
        "fiscal_year",
        "ck_fiscal_year_ck_fiscal_year_status_allowed",
        "ck_fiscal_year_status_allowed",
    ),
    (
        "fiscal",
        "fiscal_year",
        "ck_fiscal_year_ck_fiscal_year_label_not_empty",
        "ck_fiscal_year_label_not_empty",
    ),
    # fiscal.fiscal_period
    (
        "fiscal",
        "fiscal_period",
        "ck_fiscal_period_ck_fiscal_period_start_before_end",
        "ck_fiscal_period_start_before_end",
    ),
    (
        "fiscal",
        "fiscal_period",
        "ck_fiscal_period_ck_fiscal_period_sequence_positive",
        "ck_fiscal_period_sequence_positive",
    ),
    (
        "fiscal",
        "fiscal_period",
        "ck_fiscal_period_ck_fiscal_period_status_allowed",
        "ck_fiscal_period_status_allowed",
    ),
    (
        "fiscal",
        "fiscal_period",
        "ck_fiscal_period_ck_fiscal_period_period_type_allowed",
        "ck_fiscal_period_period_type_allowed",
    ),
    (
        "fiscal",
        "fiscal_period",
        "ck_fiscal_period_ck_fiscal_period_label_not_empty",
        "ck_fiscal_period_label_not_empty",
    ),
    # config.setting_value
    (
        "config",
        "setting_value",
        "ck_setting_value_ck_config_setting_value_scope",
        "ck_setting_value_scope",
    ),
    (
        "config",
        "setting_value",
        "ck_setting_value_ck_config_setting_value_scope_shape",
        "ck_setting_value_scope_shape",
    ),
    (
        "config",
        "setting_value",
        "ck_setting_value_ck_config_setting_value_version",
        "ck_setting_value_version",
    ),
    (
        "config",
        "setting_value",
        "ck_setting_value_ck_config_setting_value_key",
        "ck_setting_value_key",
    ),
]

_EXISTS_SQL = sa.text(
    "SELECT EXISTS ("
    "SELECT 1 FROM information_schema.table_constraints "
    "WHERE table_schema = :schema "
    "AND table_name = :table "
    "AND constraint_name = :name"
    ")"
)


def _constraint_exists(conn, schema: str, table: str, name: str) -> bool:
    return bool(
        conn.execute(
            _EXISTS_SQL,
            {"schema": schema, "table": table, "name": name},
        ).scalar()
    )


def upgrade() -> None:
    conn = op.get_bind()
    for schema, table, old_name, new_name in RENAMES:
        if not _constraint_exists(conn, schema, table, old_name):
            continue
        if _constraint_exists(conn, schema, table, new_name):
            continue
        # Identifiers are hardcoded constants from RENAMES; safe concatenation.
        conn.execute(
            sa.text(
                'ALTER TABLE "' + schema + '"."' + table + '" '
                'RENAME CONSTRAINT "' + old_name + '" TO "' + new_name + '"'
            )
        )


def downgrade() -> None:
    conn = op.get_bind()
    for schema, table, old_name, new_name in RENAMES:
        if not _constraint_exists(conn, schema, table, new_name):
            continue
        if _constraint_exists(conn, schema, table, old_name):
            continue
        conn.execute(
            sa.text(
                'ALTER TABLE "' + schema + '"."' + table + '" '
                'RENAME CONSTRAINT "' + new_name + '" TO "' + old_name + '"'
            )
        )
