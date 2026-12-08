# R8 regression: org_id and scope columns are immutable after creation.
# Requires real PostgreSQL with migration 0005 applied. Marker db.
# P1.3 note: membership.org_id now has a real FK to org.organization, so the two
# membership tests create their parent organization first. The immutability
# assertions are unchanged. The role test needs no parent org (role.org_id has
# no FK) — SUPERSEDED by Batch H1, which added the FK.

from __future__ import annotations

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, ProgrammingError

from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.ids import uuid7


def _new_org(db_session) -> Organization:
    org = Organization(
        id=uuid7(),
        code=f"scope-{uuid7()}",
        name="Scope Org",
        status="active",
    )
    db_session.add(org)
    db_session.flush()
    return org


@pytest.mark.db
def test_role_org_id_is_immutable(db_session) -> None:
    # Batch H1 added a real FK on iam.role.org_id, so the parent org must exist.
    # The immutability assertion itself is unchanged.
    org = _new_org(db_session)
    role_id = uuid7()
    org_id = org.id
    db_session.execute(
        text(
            "INSERT INTO iam.role (id, org_id, name, description, is_system, is_active) "
            "VALUES (:id, :org, 'imm-test', '', false, true)"
        ),
        {"id": role_id, "org": org_id},
    )
    db_session.flush()

    with pytest.raises((IntegrityError, ProgrammingError)):
        db_session.execute(
            text("UPDATE iam.role SET org_id = :new_org WHERE id = :id"),
            {"new_org": uuid7(), "id": role_id},
        )
    db_session.rollback()


@pytest.mark.db
def test_membership_org_id_is_immutable(db_session) -> None:
    from pyrb.modules.iam.application.auth_service import hash_password
    from pyrb.modules.iam.infrastructure.models import Membership, User

    org = _new_org(db_session)
    user = User(
        id=uuid7(),
        login_identity=f"imm-{uuid7()}@example.com",
        password_hash=hash_password("test-password"),
        display_name="Immutability Test",
        is_active=True,
    )
    db_session.add(user)
    db_session.flush()

    membership = Membership(id=uuid7(), user_id=user.id, org_id=org.id, is_active=True)
    db_session.add(membership)
    db_session.flush()

    with pytest.raises((IntegrityError, ProgrammingError)):
        db_session.execute(
            text("UPDATE iam.membership SET org_id = :new_org WHERE id = :id"),
            {"new_org": uuid7(), "id": membership.id},
        )
    db_session.rollback()


@pytest.mark.db
def test_membership_user_id_is_immutable(db_session) -> None:
    from pyrb.modules.iam.application.auth_service import hash_password
    from pyrb.modules.iam.infrastructure.models import Membership, User

    org = _new_org(db_session)
    user = User(
        id=uuid7(),
        login_identity=f"imm2-{uuid7()}@example.com",
        password_hash=hash_password("test-password"),
        display_name="Immutability Test 2",
        is_active=True,
    )
    db_session.add(user)
    db_session.flush()

    membership = Membership(id=uuid7(), user_id=user.id, org_id=org.id, is_active=True)
    db_session.add(membership)
    db_session.flush()

    with pytest.raises((IntegrityError, ProgrammingError)):
        db_session.execute(
            text("UPDATE iam.membership SET user_id = :new_user WHERE id = :id"),
            {"new_user": uuid7(), "id": membership.id},
        )
    db_session.rollback()
