"""bind membership org foreign key

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-04

Closes the P1.2 residual gap: iam.membership.org_id now references org.organization.id.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_foreign_key(
        "fk_membership_organization",
        "membership",
        "organization",
        ["org_id"],
        ["id"],
        source_schema="iam",
        referent_schema="org",
        ondelete="RESTRICT",
    )


def downgrade() -> None:
    op.drop_constraint("fk_membership_organization", "membership", schema="iam", type_="foreignkey")
