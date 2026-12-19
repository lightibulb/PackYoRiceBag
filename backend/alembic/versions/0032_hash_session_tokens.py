"""session bearer tokens stored as hashes, legacy sessions revoked

Revision ID: 0032
Revises: 0031
Create Date: 2026-12-19

The cookie used to be the raw iam.session.id UUID. Login also wrote that UUID
into audit.event.resource_id, so audit-read access or login-body capture yielded
a usable session credential. This migration adds token_hash; application code
now sends a high-entropy random token in the cookie and stores only its SHA-256
digest. iam.session.id remains an internal non-credential correlation ID.

Existing sessions are revoked and assigned fresh random token hashes, so legacy
cookie values and previously exposed raw-ID audit resource values stop working.
"""

from __future__ import annotations

import secrets
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0032"
down_revision: str | None = "0031"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "session",
        sa.Column("token_hash", sa.String(length=64), nullable=True),
        schema="iam",
    )
    bind = op.get_bind()
    session_ids = bind.execute(sa.text("SELECT id FROM iam.session")).scalars().all()
    rotate = sa.text(
        """
        UPDATE iam.session
        SET token_hash = :token_hash,
            revoked_at = COALESCE(revoked_at, now())
        WHERE id = :session_id
        """
    )
    for session_id in session_ids:
        bind.execute(rotate, {"token_hash": secrets.token_hex(32), "session_id": session_id})
    op.alter_column(
        "session",
        "token_hash",
        existing_type=sa.String(length=64),
        nullable=False,
        schema="iam",
    )
    op.create_unique_constraint("uq_session_token_hash", "session", ["token_hash"], schema="iam")


def downgrade() -> None:
    op.drop_constraint("uq_session_token_hash", "session", schema="iam", type_="unique")
    op.drop_column("session", "token_hash", schema="iam")
