"""fiscal permissions and audit fiscal category

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-06

Two changes:
  1. Seeds seven fiscal permission codes. Data is FROZEN here as literals: no runtime
     catalogue import and no runtime id generator (R6 discipline).
  2. Extends audit.event's category CHECK to admit 'fiscal'. Declared P1.4 schema
     extension: additive and reversible, no audit behaviour change.

Downgrade of (2) fails if fiscal audit rows exist. That is intentional: history is
not silently discarded.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_PERMISSIONS: tuple[tuple[str, str, str], ...] = (
    ("01936f00-0000-7000-8000-0000000000c1", "fiscal:years.read", "Read fiscal years."),
    ("01936f00-0000-7000-8000-0000000000c2", "fiscal:years.create", "Create a fiscal year."),
    ("01936f00-0000-7000-8000-0000000000c3", "fiscal:periods.read", "Read fiscal periods."),
    ("01936f00-0000-7000-8000-0000000000c4", "fiscal:periods.create", "Create a period."),
    ("01936f00-0000-7000-8000-0000000000c5", "fiscal:periods.generate", "Generate periods."),
    ("01936f00-0000-7000-8000-0000000000c6", "fiscal:periods.close", "Close a period."),
    ("01936f00-0000-7000-8000-0000000000c7", "fiscal:periods.reopen", "Reopen a period."),
)

_CATEGORIES_WITH_FISCAL = (
    "category IN ('auth','access_control','organizational','system_config','business','fiscal')"
)
_CATEGORIES_ORIGINAL = (
    "category IN ('auth','access_control','organizational','system_config','business')"
)


def upgrade() -> None:
    bind = op.get_bind()
    stmt = sa.text(
        "INSERT INTO iam.permission (id, code, module, description) "
        "VALUES (:id, :code, :module, :description) ON CONFLICT (code) DO NOTHING"
    )
    for identifier, code, description in _PERMISSIONS:
        bind.execute(
            stmt,
            {"id": identifier, "code": code, "module": "fiscal", "description": description},
        )

    op.drop_constraint("ck_audit_event_category", "event", schema="audit", type_="check")
    op.create_check_constraint(
        "ck_audit_event_category", "event", _CATEGORIES_WITH_FISCAL, schema="audit"
    )


def downgrade() -> None:
    op.drop_constraint("ck_audit_event_category", "event", schema="audit", type_="check")
    op.create_check_constraint(
        "ck_audit_event_category", "event", _CATEGORIES_ORIGINAL, schema="audit"
    )
    bind = op.get_bind()
    for _, code, _ in _PERMISSIONS:
        bind.execute(sa.text("DELETE FROM iam.permission WHERE code = :code"), {"code": code})
