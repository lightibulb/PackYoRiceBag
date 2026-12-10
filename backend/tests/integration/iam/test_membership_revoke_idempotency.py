# P1R-2 8.5 / ADR-021 refinement: repeated revocation is a silent 204 no-op.
from __future__ import annotations

import pytest
from sqlalchemy import func, select

from pyrb.modules.iam.application import permissions as catalogue
from pyrb.modules.iam.application.commands import grants
from pyrb.modules.iam.infrastructure.models import Grant
from pyrb.platform.audit.catalogue import IAM_MEMBERSHIP_REVOKED
from pyrb.platform.audit.models import AuditEvent
from pyrb.platform.ids import uuid7

pytestmark = pytest.mark.db


def _count(session, org_id):
    return session.execute(
        select(func.count())
        .select_from(AuditEvent)
        .where(
            AuditEvent.org_id == org_id,
            AuditEvent.action == IAM_MEMBERSHIP_REVOKED,
        )
    ).scalar_one()


def test_repeat_revocation_is_noop_without_duplicate_audit(iam_kit, iam_org_id) -> None:
    s = iam_kit.session
    actor, target = iam_kit.user(), iam_kit.user()
    membership = iam_kit.membership(target, iam_org_id)
    role = iam_kit.role(org_id=iam_org_id, codes=[catalogue.USERS_READ])
    iam_kit.grant(membership, role, iam_org_id)
    ctx = iam_kit.context(actor.id, iam_org_id, [catalogue.MEMBERSHIPS_REVOKE])
    grants.handle_revoke_membership(s, ctx, user_id=target.id)
    assert _count(s, iam_org_id) == 1
    grants.handle_revoke_membership(s, ctx, user_id=target.id)
    grants.handle_revoke_membership(s, ctx, user_id=target.id)
    assert _count(s, iam_org_id) == 1


def test_stale_grant_on_inactive_membership_is_repaired_and_audited(iam_kit, iam_org_id) -> None:
    s = iam_kit.session
    actor, target = iam_kit.user(), iam_kit.user()
    membership = iam_kit.membership(target, iam_org_id, active=False)
    role = iam_kit.role(org_id=iam_org_id, codes=[catalogue.USERS_READ])
    stale = Grant(
        id=uuid7(),
        org_id=iam_org_id,
        membership_id=membership.id,
        role_id=role.id,
        granted_by_id=None,
    )
    s.add(stale)
    s.commit()
    ctx = iam_kit.context(actor.id, iam_org_id, [catalogue.MEMBERSHIPS_REVOKE])
    grants.handle_revoke_membership(s, ctx, user_id=target.id)
    s.refresh(stale)
    assert stale.revoked_at is not None
    assert _count(s, iam_org_id) == 1
