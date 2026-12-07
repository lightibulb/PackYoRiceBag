"""org lifecycle integrity

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-07

Batch C. Adds status vocabularies and lifecycle backstop triggers.

Application commands are the primary enforcement layer and use canonical locks:
organization -> branch -> warehouse. These triggers are defense in depth and also
reject direct SQL that violates the lifecycle vocabulary. They are not a substitute
for application-level tenant authorization.

Status model:
- organization: active | inactive
- branch: active | inactive
- warehouse: active | inactive

Rules:
- inactive organization rejects new/active branches and warehouses;
- inactive branch rejects new/active warehouses;
- branch deactivation is blocked while active warehouses exist;
- organization deactivation is blocked while active branches exist;
- organization_id / branch_id scope columns are immutable.
"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ORGANIZATION_STATUS_FN = """
CREATE FUNCTION org.fn_organization_status() RETURNS trigger AS $fn$
BEGIN
    IF NEW.status = 'inactive' AND OLD.status IS DISTINCT FROM NEW.status THEN
        IF EXISTS (
            SELECT 1 FROM org.branch
            WHERE organization_id = NEW.id AND status = 'active'
        ) THEN
            RAISE EXCEPTION 'org.organization_has_active_branches' USING ERRCODE = '23514';
        END IF;
    END IF;
    RETURN NEW;
END
$fn$ LANGUAGE plpgsql;
"""

_BRANCH_LIFECYCLE_FN = """
CREATE FUNCTION org.fn_branch_lifecycle() RETURNS trigger AS $fn$
DECLARE
    parent_status text;
BEGIN
    IF TG_OP = 'UPDATE' AND NEW.organization_id IS DISTINCT FROM OLD.organization_id THEN
        RAISE EXCEPTION 'org.branch_organization_immutable' USING ERRCODE = '23514';
    END IF;

    IF TG_OP = 'INSERT' OR NEW.status = 'active' THEN
        SELECT status INTO parent_status
        FROM org.organization
        WHERE id = NEW.organization_id
        FOR SHARE;

        IF parent_status IS NULL OR parent_status <> 'active' THEN
            RAISE EXCEPTION 'org.organization_inactive' USING ERRCODE = '23514';
        END IF;
    END IF;

    IF TG_OP = 'UPDATE' AND NEW.status = 'inactive' AND OLD.status = 'active' THEN
        IF EXISTS (
            SELECT 1 FROM org.warehouse
            WHERE branch_id = NEW.id AND status = 'active'
        ) THEN
            RAISE EXCEPTION 'org.branch_has_active_warehouses' USING ERRCODE = '23514';
        END IF;
    END IF;

    RETURN NEW;
END
$fn$ LANGUAGE plpgsql;
"""

_WAREHOUSE_LIFECYCLE_FN = """
CREATE FUNCTION org.fn_warehouse_lifecycle() RETURNS trigger AS $fn$
DECLARE
    org_status text;
    branch_status text;
BEGIN
    IF TG_OP = 'UPDATE' AND NEW.organization_id IS DISTINCT FROM OLD.organization_id THEN
        RAISE EXCEPTION 'org.warehouse_organization_immutable' USING ERRCODE = '23514';
    END IF;
    IF TG_OP = 'UPDATE' AND NEW.branch_id IS DISTINCT FROM OLD.branch_id THEN
        RAISE EXCEPTION 'org.warehouse_branch_immutable' USING ERRCODE = '23514';
    END IF;

    IF TG_OP = 'INSERT' OR NEW.status = 'active' THEN
        SELECT status INTO org_status
        FROM org.organization
        WHERE id = NEW.organization_id
        FOR SHARE;

        IF org_status IS NULL OR org_status <> 'active' THEN
            RAISE EXCEPTION 'org.organization_inactive' USING ERRCODE = '23514';
        END IF;

        SELECT status INTO branch_status
        FROM org.branch
        WHERE id = NEW.branch_id AND organization_id = NEW.organization_id
        FOR SHARE;

        IF branch_status IS NULL OR branch_status <> 'active' THEN
            RAISE EXCEPTION 'org.branch_inactive' USING ERRCODE = '23514';
        END IF;
    END IF;

    RETURN NEW;
END
$fn$ LANGUAGE plpgsql;
"""


def upgrade() -> None:
    op.create_check_constraint(
        "ck_organization_status_allowed",
        "organization",
        "status IN ('active','inactive')",
        schema="org",
    )
    op.create_check_constraint(
        "ck_branch_status_allowed",
        "branch",
        "status IN ('active','inactive')",
        schema="org",
    )
    op.create_check_constraint(
        "ck_warehouse_status_allowed",
        "warehouse",
        "status IN ('active','inactive')",
        schema="org",
    )

    op.execute(_ORGANIZATION_STATUS_FN)
    op.execute(
        "CREATE TRIGGER tg_organization_status BEFORE UPDATE ON org.organization "
        "FOR EACH ROW EXECUTE FUNCTION org.fn_organization_status()"
    )

    op.execute(_BRANCH_LIFECYCLE_FN)
    op.execute(
        "CREATE TRIGGER tg_branch_lifecycle BEFORE INSERT OR UPDATE ON org.branch "
        "FOR EACH ROW EXECUTE FUNCTION org.fn_branch_lifecycle()"
    )

    op.execute(_WAREHOUSE_LIFECYCLE_FN)
    op.execute(
        "CREATE TRIGGER tg_warehouse_lifecycle BEFORE INSERT OR UPDATE ON org.warehouse "
        "FOR EACH ROW EXECUTE FUNCTION org.fn_warehouse_lifecycle()"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS tg_warehouse_lifecycle ON org.warehouse")
    op.execute("DROP FUNCTION IF EXISTS org.fn_warehouse_lifecycle()")
    op.execute("DROP TRIGGER IF EXISTS tg_branch_lifecycle ON org.branch")
    op.execute("DROP FUNCTION IF EXISTS org.fn_branch_lifecycle()")
    op.execute("DROP TRIGGER IF EXISTS tg_organization_status ON org.organization")
    op.execute("DROP FUNCTION IF EXISTS org.fn_organization_status()")
    op.drop_constraint("ck_warehouse_status_allowed", "warehouse", schema="org", type_="check")
    op.drop_constraint("ck_branch_status_allowed", "branch", schema="org", type_="check")
    op.drop_constraint(
			"ck_organization_status_allowed", 
			"organization", schema="org", 
			type_="check"
			)
