# P2.1 audit atomicity + P7 precision. Real PostgreSQL.
from __future__ import annotations

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.mdm.application import permissions as perms
from pyrb.modules.mdm.application.commands import parties
from pyrb.modules.mdm.infrastructure.models import Party
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.audit.models import AuditEvent
from pyrb.platform.audit.service import AuditRecorder, user_action_spec
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = pytest.mark.db
ALL = frozenset(code for code, _ in perms.PERMISSIONS)


def _seed(db_engine):
    factory = create_session_factory(db_engine)
    s = factory()
    try:
        org = Organization(id=uuid7(), code=f"ax-{uuid7()}", name="AX", status="active")
        s.add(org)
        s.commit()
        actor = User(
            id=uuid7(),
            login_identity=f"ax-{uuid7()}@example.com",
            password_hash=hash_password("ax-password"),
            display_name="AX",
            is_active=True,
        )
        s.add(actor)
        s.commit()
        ctx = AuthorizationContext(user_id=actor.id, org_id=org.id, permissions=ALL)
        return factory, org.id, ctx
    finally:
        s.close()


def _counts(s, org_id):
    parties_n = s.execute(
        select(func.count()).select_from(Party).where(Party.organization_id == org_id)
    ).scalar_one()
    events_n = s.execute(
        select(func.count()).select_from(AuditEvent).where(AuditEvent.org_id == org_id)
    ).scalar_one()
    return parties_n, events_n


def test_injected_audit_failure_rolls_back_party(db_engine, monkeypatch) -> None:
    factory, org_id, ctx = _seed(db_engine)
    s = factory()
    try:

        def boom(self, spec):
            raise RuntimeError("injected audit failure")

        monkeypatch.setattr(AuditRecorder, "record", boom)
        with pytest.raises(RuntimeError):
            parties.handle_create_party(s, ctx, party_type="individual", display_name="Doomed")
        s.rollback()
        monkeypatch.undo()
        assert _counts(s, org_id) == (0, 0)
        # Retry succeeds after the fault is removed.
        parties.handle_create_party(s, ctx, party_type="individual", display_name="Recovered")
        assert _counts(s, org_id) == (1, 1)
    finally:
        s.close()


def test_unknown_integrity_failure_stays_observable_and_writes_nothing(
    db_engine, monkeypatch
) -> None:
    """P7: an audit CHECK violation (unknown constraint) must NOT be disguised
    as mdm.party_conflict; it propagates and the party insert rolls back."""
    factory, org_id, ctx = _seed(db_engine)
    s = factory()
    try:
        import pyrb.modules.mdm.application.commands.parties as mod

        def bad_spec(**kw):
            kw["category"] = "invalid_category"
            return user_action_spec(**kw)

        monkeypatch.setattr(mod, "user_action_spec", bad_spec)
        with pytest.raises(IntegrityError):
            parties.handle_create_party(s, ctx, party_type="individual", display_name="Bad Audit")
        monkeypatch.undo()
        assert _counts(s, org_id) == (0, 0)
    finally:
        s.close()
