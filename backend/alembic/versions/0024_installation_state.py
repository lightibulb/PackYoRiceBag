"""one-time installation state (P1R-2 P3)

Revision ID: 0024
Revises: 0023
Create Date: 2026-12-10

Singleton row (id = 1) recording the completed installation bootstrap.
The PRIMARY KEY is the authoritative one-time guard: a concurrent second
installation cannot commit a second row. Raw SQL is used so constraint
names land exactly as the ORM naming convention expects (0022/0023 lesson).

Operational note: after upgrading an existing deployment, re-run
scripts/provision_ci_roles.py (or grant SELECT, INSERT on
iam.installation_state to the runtime role) so the bootstrap CLI and
installation-state reads work under the least-privilege role.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0024"
down_revision: str | None = "0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        sa.text(
            """
            CREATE TABLE iam.installation_state (
                id SMALLINT NOT NULL,
                organization_id UUID NOT NULL,
                admin_user_id UUID NOT NULL,
                installed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                CONSTRAINT pk_installation_state PRIMARY KEY (id),
                CONSTRAINT ck_installation_state_singleton CHECK (id = 1),
                CONSTRAINT fk_installation_state_organization
                    FOREIGN KEY (organization_id)
                    REFERENCES org.organization (id) ON DELETE RESTRICT,
                CONSTRAINT fk_installation_state_admin_user
                    FOREIGN KEY (admin_user_id)
                    REFERENCES iam.user (id) ON DELETE RESTRICT
            )
            """
        )
    )


def downgrade() -> None:
    op.execute(sa.text("DROP TABLE iam.installation_state"))
