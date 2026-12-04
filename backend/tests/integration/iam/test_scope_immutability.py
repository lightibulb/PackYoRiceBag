# R8 regression: org_id and scope columns are immutable after creation.
# Requires real PostgreSQL with migration 0005 applied. Marker db.
from __future__ import annotations

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, ProgrammingError

from pyrb.platform.ids import uuid7


@pytest.mark.db
def test_role_org_id_is_immutable(db_session) -> None:
    role_id = uuid7()
    org_id = uuid7()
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

    user = User(
        id=uuid7(),
        login_identity=f"imm-{uuid7()}@example.com",
        password_hash=hash_password("test-password"),
        display_name="Immutability Test",
        is_active=True,
    )
    db_session.add(user)
    db_session.flush()

    org_id = uuid7()
    membership = Membership(id=uuid7(), user_id=user.id, org_id=org_id, is_active=True)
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

    user = User(
        id=uuid7(),
        login_identity=f"imm2-{uuid7()}@example.com",
        password_hash=hash_password("test-password"),
        display_name="Immutability Test 2",
        is_active=True,
    )
    db_session.add(user)
    db_session.flush()

    membership = Membership(id=uuid7(), user_id=user.id, org_id=uuid7(), is_active=True)
    db_session.add(membership)
    db_session.flush()

    with pytest.raises((IntegrityError, ProgrammingError)):
        db_session.execute(
            text("UPDATE iam.membership SET user_id = :new_user WHERE id = :id"),
            {"new_user": uuid7(), "id": membership.id},
        )
    db_session.rollback()
