# Batch C invariant: org commands re-check capability themselves, so invoking an
# application service directly cannot bypass the API route's authorization.
# Real PostgreSQL. Marker db.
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


def _ctx(org_id: uuid.UUID, codes: frozenset[str]) -> AuthorizationContext:
    return AuthorizationContext(user_id=uuid7(), org_id=org_id, permissions=codes)


def _seed(db_engine: Engine):
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org = Organization(id=uuid7(), code=f"authz-{uuid7()}", name="Authz", status="active")
        session.add(org)
        session.commit()
        full = _ctx(
            org.id,
            frozenset({perms.BRANCHES_CREATE, perms.WAREHOUSES_CREATE}),
        )
        branch = branches.handle_create_branch(session, full, code="B1", name="B1")
        return factory, org.id, branch.id
    finally:
        session.close()


@pytest.mark.db
def test_create_branch_without_capability_is_denied(db_engine: Engine) -> None:
    factory, org_id, _ = _seed(db_engine)
    session = factory()
    try:
        with pytest.raises(AuthorizationDeniedError):
            branches.handle_create_branch(session, _ctx(org_id, frozenset()), code="X", name="X")
        session.rollback()
    finally:
        session.close()


@pytest.mark.db
def test_deactivate_branch_without_capability_is_denied(db_engine: Engine) -> None:
    factory, org_id, branch_id = _seed(db_engine)
    session = factory()
    try:
        with pytest.raises(AuthorizationDeniedError):
            branches.handle_deactivate_branch(
                session, _ctx(org_id, frozenset()), branch_id=branch_id
            )
        session.rollback()
        session.expire_all()
        assert session.get(Branch, branch_id).status == "active"
    finally:
        session.close()


@pytest.mark.db
def test_create_warehouse_without_capability_is_denied(db_engine: Engine) -> None:
    factory, org_id, branch_id = _seed(db_engine)
    session = factory()
    try:
        with pytest.raises(AuthorizationDeniedError):
            warehouses.handle_create_warehouse(
                session,
                _ctx(org_id, frozenset()),
                branch_id=branch_id,
                code="W1",
                name="W1",
            )
        session.rollback()
    finally:
        session.close()


@pytest.mark.db
def test_holding_an_unrelated_capability_does_not_authorize(db_engine: Engine) -> None:
    """Read capability must not confer write authority."""
    factory, org_id, _ = _seed(db_engine)
    session = factory()
    try:
        with pytest.raises(AuthorizationDeniedError):
            branches.handle_create_branch(
                session,
                _ctx(org_id, frozenset({perms.BRANCHES_READ})),
                code="Y",
                name="Y",
            )
        session.rollback()
    finally:
        session.close()
