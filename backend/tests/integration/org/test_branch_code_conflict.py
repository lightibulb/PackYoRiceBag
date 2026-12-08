# Systemic regression for the audit-flush defect: a duplicate code must surface as a
# domain error, not a raw IntegrityError, in EVERY module using AuditRecorder.
# Real PostgreSQL. Marker db.
from __future__ import annotations

import uuid

import pytest
from sqlalchemy import Engine

from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.org.application import permissions as org_perms
from pyrb.modules.org.application.commands import branches
from pyrb.modules.org.application.errors import OrgCodeConflictError
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

# Batch C added command-level capability re-checks so the API route is not the
# only enforcement layer. These tests exercise TENANT ISOLATION and duplicate-code
# translation, not authorization, so their contexts carry the organization
# administration capabilities. Denial without capability is proven separately in
# test_command_authorization.py.
_ORG_CAPS = frozenset(
    {
        org_perms.BRANCHES_CREATE,
        org_perms.BRANCHES_DEACTIVATE,
        org_perms.WAREHOUSES_CREATE,
        org_perms.WAREHOUSES_DEACTIVATE,
    }
)


def _actor(session) -> uuid.UUID:
    from pyrb.modules.iam.application.auth_service import hash_password
    from pyrb.modules.iam.infrastructure.models import User

    user = User(
        id=uuid7(),
        login_identity=f"actor-{uuid7()}@example.com",
        password_hash=hash_password("actor-password"),
        display_name="Actor",
        is_active=True,
    )
    session.add(user)
    session.commit()
    return user.id


@pytest.mark.db
def test_duplicate_branch_code_is_translated_to_domain_error(db_engine: Engine) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org = Organization(id=uuid7(), code=f"dup-{uuid7()}", name="Dup Org", status="active")
        session.add(org)
        session.commit()

        ctx = AuthorizationContext(user_id=_actor(session), org_id=org.id, permissions=_ORG_CAPS)
        branches.handle_create_branch(session, ctx, code="SAME", name="First")

        with pytest.raises(OrgCodeConflictError):
            branches.handle_create_branch(session, ctx, code="SAME", name="Second")
    finally:
        session.close()
