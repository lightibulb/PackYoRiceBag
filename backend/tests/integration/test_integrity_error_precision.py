# P1R-2 P7: unexpected integrity failures must NOT be disguised as conflicts.
from __future__ import annotations

from types import SimpleNamespace

import pytest
from sqlalchemy.exc import IntegrityError

from pyrb.modules.iam.application import permissions as catalogue
from pyrb.modules.iam.application.commands import roles
from pyrb.modules.iam.domain.errors import GrantConflictError

pytestmark = pytest.mark.db

CTX_CODES = [
    catalogue.ROLES_CREATE,
    catalogue.ROLE_PERMISSIONS_ASSIGN,
    catalogue.USERS_READ,
]


def test_duplicate_role_name_is_conflict(iam_kit, iam_org_id) -> None:
    actor = iam_kit.user()
    ctx = iam_kit.context(actor.id, iam_org_id, CTX_CODES)
    roles.handle_create_role(
        iam_kit.session, ctx, name="dup", description="", permission_codes=frozenset()
    )
    with pytest.raises(GrantConflictError):
        roles.handle_create_role(
            iam_kit.session, ctx, name="dup", description="", permission_codes=frozenset()
        )


def test_check_violation_propagates_not_conflict(iam_kit, iam_org_id) -> None:
    actor = iam_kit.user()
    ctx = iam_kit.context(actor.id, iam_org_id, CTX_CODES)
    with pytest.raises(IntegrityError):
        roles.handle_create_role(
            iam_kit.session, ctx, name="", description="", permission_codes=frozenset()
        )
    iam_kit.session.rollback()


def test_audit_fk_failure_propagates_and_rolls_back(iam_kit, iam_org_id, monkeypatch) -> None:
    from sqlalchemy import select

    from pyrb.modules.iam.infrastructure.models import Role
    from pyrb.platform.audit.service import AuditRecorder

    actor = iam_kit.user()
    ctx = iam_kit.context(actor.id, iam_org_id, CTX_CODES)

    def boom(self, spec):
        exc = IntegrityError("INSERT audit.event", {}, None)
        exc.orig = SimpleNamespace(
            diag=SimpleNamespace(constraint_name="fk_audit_event_actor_user")
        )
        raise exc

    monkeypatch.setattr(AuditRecorder, "record", boom)
    with pytest.raises(IntegrityError):
        roles.handle_create_role(
            iam_kit.session, ctx, name="auditfail", description="", permission_codes=frozenset()
        )
    iam_kit.session.rollback()
    assert (
        iam_kit.session.execute(select(Role).where(Role.name == "auditfail")).scalar_one_or_none()
        is None
    )
