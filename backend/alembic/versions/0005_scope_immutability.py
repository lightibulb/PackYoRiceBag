"""scope immutability triggers

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-04

ADR-019 / R8: organization scope columns are immutable after creation.
This eliminates the concurrency hazard in fn_grant_role_scope, which reads
role.org_id and membership.org_id without locking. If those values cannot
change, the trigger's read is always consistent.

Guarantee: for any non-superuser runtime role, attempting to UPDATE
org_id on iam.role, iam.membership, or iam.grant raises an exception.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ROLE_IMMUTABLE = """
CREATE FUNCTION iam.fn_role_org_immutable() RETURNS trigger AS $fn$
BEGIN
    IF NEW.org_id IS DISTINCT FROM OLD.org_id THEN
        RAISE EXCEPTION 'iam.role_org_immutable' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END
$fn$ LANGUAGE plpgsql;
"""

_MEMBERSHIP_IMMUTABLE = """
CREATE FUNCTION iam.fn_membership_org_immutable() RETURNS trigger AS $fn$
BEGIN
    IF NEW.org_id IS DISTINCT FROM OLD.org_id THEN
        RAISE EXCEPTION 'iam.membership_org_immutable' USING ERRCODE = '23514';
    END IF;
    IF NEW.user_id IS DISTINCT FROM OLD.user_id THEN
        RAISE EXCEPTION 'iam.membership_user_immutable' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END
$fn$ LANGUAGE plpgsql;
"""

_GRANT_IMMUTABLE = """
CREATE FUNCTION iam.fn_grant_scope_immutable() RETURNS trigger AS $fn$
BEGIN
    IF NEW.org_id IS DISTINCT FROM OLD.org_id THEN
        RAISE EXCEPTION 'iam.grant_org_immutable' USING ERRCODE = '23514';
    END IF;
    IF NEW.membership_id IS DISTINCT FROM OLD.membership_id THEN
        RAISE EXCEPTION 'iam.grant_membership_immutable' USING ERRCODE = '23514';
    END IF;
    IF NEW.role_id IS DISTINCT FROM OLD.role_id THEN
        RAISE EXCEPTION 'iam.grant_role_immutable' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END
$fn$ LANGUAGE plpgsql;
"""


def upgrade() -> None:
    op.execute(_ROLE_IMMUTABLE)
    op.execute(
        "CREATE TRIGGER tg_role_org_immutable BEFORE UPDATE ON iam.role "
        "FOR EACH ROW EXECUTE FUNCTION iam.fn_role_org_immutable()"
    )

    op.execute(_MEMBERSHIP_IMMUTABLE)
    op.execute(
        "CREATE TRIGGER tg_membership_org_immutable BEFORE UPDATE ON iam.membership "
        "FOR EACH ROW EXECUTE FUNCTION iam.fn_membership_org_immutable()"
    )

    op.execute(_GRANT_IMMUTABLE)
    op.execute(
        "CREATE TRIGGER tg_grant_scope_immutable BEFORE UPDATE ON iam.grant "
        "FOR EACH ROW EXECUTE FUNCTION iam.fn_grant_scope_immutable()"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS tg_grant_scope_immutable ON iam.grant")
    op.execute("DROP FUNCTION IF EXISTS iam.fn_grant_scope_immutable()")
    op.execute("DROP TRIGGER IF EXISTS tg_membership_org_immutable ON iam.membership")
    op.execute("DROP FUNCTION IF EXISTS iam.fn_membership_org_immutable()")
    op.execute("DROP TRIGGER IF EXISTS tg_role_org_immutable ON iam.role")
    op.execute("DROP FUNCTION IF EXISTS iam.fn_role_org_immutable()")
