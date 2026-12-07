# Batch C invariant: org commands re-check capability themselves.
# Real PostgreSQL. Marker db. Actors are real iam.user rows because org
# commands now write audit events with an actor FK.
from __future__ import annotations

import uuid

import pytest
from sqlalchemy import Engine

from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.domain.errors import AuthorizationDeniedError
from pyrb.modules.org.application import permissions as perms
from pyrb.modules.org.application.commands import branches, warehouses
from pyrb.modules.org.infrastructure.models import Branch, Organization
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7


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


def _ctx(org_id: uuid.UUID, codes: frozenset[str], actor_id: uuid.UUID) -> AuthorizationContext:
    return AuthorizationContext(user_id=actor_id, org_id=org_id, permissions=codes)


def _seed(db_engine: Engine):
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org = Organization(
            id=uuid7(),
            code=f"authz-{uuid7()}",
            name="Authz",
            status="active",
        )
        session.add(org)
        session.commit()
        actor_id = _actor(session)
        full = _ctx(
            org.id,
            frozenset({perms.BRANCHES_CREATE, perms.WAREHOUSES_CREATE}),
            actor_id,
        )
        branch = branches.handle_create_branch(session, full, code="B1", name="B1")
        return factory, org.id, branch.id, actor_id
    finally:
        session.close()


@pytest.mark.db
def test_create_branch_without_capability_is_denied(
    db_engine: Engine,
) -> None:
    factory, org_id, _, actor_id = _seed(db_engine)
    session = factory()
    try:
        with pytest.raises(AuthorizationDeniedError):
            branches.handle_create_branch(
                session,
                _ctx(org_id, frozenset(), actor_id),
                code="X",
                name="X",
            )
        session.rollback()
    finally:
        session.close()


@pytest.mark.db
def test_deactivate_branch_without_capability_is_denied(
    db_engine: Engine,
) -> None:
    factory, org_id, branch_id, actor_id = _seed(db_engine)
    session = factory()
    try:
        with pytest.raises(AuthorizationDeniedError):
            branches.handle_deactivate_branch(
                session,
                _ctx(org_id, frozenset(), actor_id),
                branch_id=branch_id,
            )
        session.rollback()
        session.expire_all()
        assert session.get(Branch, branch_id).status == "active"
    finally:
        session.close()


@pytest.mark.db
def test_create_warehouse_without_capability_is_denied(
    db_engine: Engine,
) -> None:
    factory, org_id, branch_id, actor_id = _seed(db_engine)
    session = factory()
    try:
        with pytest.raises(AuthorizationDeniedError):
            warehouses.handle_create_warehouse(
                session,
                _ctx(org_id, frozenset(), actor_id),
                branch_id=branch_id,
                code="W1",
                name="W1",
            )
        session.rollback()
    finally:
        session.close()


@pytest.mark.db
def test_holding_an_unrelated_capability_does_not_authorize(
    db_engine: Engine,
) -> None:
    factory, org_id, _, actor_id = _seed(db_engine)
    session = factory()
    try:
        with pytest.raises(AuthorizationDeniedError):
            branches.handle_create_branch(
                session,
                _ctx(org_id, frozenset({perms.BRANCHES_READ}), actor_id),
                code="Y",
                name="Y",
            )
        session.rollback()
    finally:
        session.close()
