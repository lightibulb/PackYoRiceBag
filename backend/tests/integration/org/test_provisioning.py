# Batch E: organization provisioning. Real PostgreSQL. Marker db.
from __future__ import annotations

import uuid

import pytest
from sqlalchemy import Engine, select

from pyrb.modules.iam.application.authorization import resolve_permissions
from pyrb.modules.iam.domain.authorization import PlatformContext
from pyrb.modules.iam.domain.errors import (
    GrantConflictError,
    PlatformAuthorityRequiredError,
)
from pyrb.modules.iam.infrastructure.authorization_repositories import (
    PermissionRepository,
)
from pyrb.modules.iam.infrastructure.models import (
    Grant,
    Membership,
    Role,
    RolePermission,
    User,
)
from pyrb.modules.org.application.commands import organizations
from pyrb.modules.org.application.errors import OrganizationAlreadyExistsError
from pyrb.modules.org.application.permissions import (
    PLATFORM_ORGANIZATIONS_CREATE,
)
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.permission_registry import ORG_ADMIN_PERMISSIONS
from pyrb.platform.db import create_session_factory
from pyrb.platform.errors import ValidationFailure
from pyrb.platform.ids import uuid7


def _actor(session) -> uuid.UUID:
    from pyrb.modules.iam.application.auth_service import hash_password

    user = User(
        id=uuid7(),
        login_identity=f"prov-actor-{uuid7()}@example.com",
        password_hash=hash_password("actor-password"),
        display_name="Provisioner",
        is_active=True,
    )
    session.add(user)
    session.commit()
    return user.id


def _ensure_org_admin_role(session) -> None:
    role = session.execute(
        select(Role).where(Role.name == "org_admin", Role.org_id.is_(None))
    ).scalar_one_or_none()
    if role is None:
        role = Role(
            id=uuid7(),
            org_id=None,
            name="org_admin",
            description="Organization administrator.",
            is_system=True,
            is_platform=False,
            is_active=True,
        )
        session.add(role)
        session.flush()
    attached = {
        row.permission_id
        for row in session.execute(
            select(RolePermission).where(RolePermission.role_id == role.id)
        ).scalars()
    }
    for perm in PermissionRepository(session).by_codes(ORG_ADMIN_PERMISSIONS):
        if perm.id not in attached:
            session.add(RolePermission(id=uuid7(), role_id=role.id, permission_id=perm.id))
    session.commit()


def _platform_ctx(actor_id: uuid.UUID, *, with_capability: bool = True) -> PlatformContext:
    codes = frozenset({PLATFORM_ORGANIZATIONS_CREATE}) if with_capability else frozenset()
    return PlatformContext(user_id=actor_id, permissions=codes)


@pytest.mark.db
def test_platform_admin_provisions_org_with_initial_admin(
    db_engine: Engine,
) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        _ensure_org_admin_role(session)
        actor_id = _actor(session)
        org = organizations.handle_provision_organization(
            session,
            _platform_ctx(actor_id),
            code=f"prov-{uuid7().hex[:8]}",
            name="Provisioned Org",
            admin_login_identity=f"admin-{uuid7()}@example.com",
            admin_password="admin-password",
            admin_display_name="Org Admin",
        )
        assert org.status == "active"

        admin = session.execute(select(User).where(User.display_name == "Org Admin")).scalar_one()
        membership = session.execute(
            select(Membership).where(
                Membership.user_id == admin.id,
                Membership.org_id == org.id,
            )
        ).scalar_one()
        assert membership.is_active is True
        grants = (
            session.execute(select(Grant).where(Grant.membership_id == membership.id))
            .scalars()
            .all()
        )
        assert len(grants) == 1
        assert resolve_permissions(session, admin.id, org.id) != frozenset()
    finally:
        session.close()


@pytest.mark.db
def test_duplicate_org_code_is_rejected_and_writes_nothing(
    db_engine: Engine,
) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        _ensure_org_admin_role(session)
        actor_id = _actor(session)
        code = f"dup-{uuid7().hex[:8]}"
        organizations.handle_provision_organization(
            session,
            _platform_ctx(actor_id),
            code=code,
            name="First",
            admin_login_identity=f"a1-{uuid7()}@example.com",
            admin_password="password-one",
            admin_display_name="First Admin",
        )
        with pytest.raises(OrganizationAlreadyExistsError):
            organizations.handle_provision_organization(
                session,
                _platform_ctx(actor_id),
                code=code,
                name="Second",
                admin_login_identity=f"a2-{uuid7()}@example.com",
                admin_password="password-two",
                admin_display_name="Second Admin",
            )
        session.rollback()
        rows = (
            session.execute(select(Organization).where(Organization.code == code)).scalars().all()
        )
        assert len(rows) == 1
    finally:
        session.close()


@pytest.mark.db
def test_provisioning_rejects_invalid_credentials_before_org_write(
    db_engine: Engine,
) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        _ensure_org_admin_role(session)
        actor_id = _actor(session)
        weak_code = f"weak-{uuid7().hex[:8]}"
        with pytest.raises(ValidationFailure):
            organizations.handle_provision_organization(
                session,
                _platform_ctx(actor_id),
                code=weak_code,
                name="Weak Password",
                admin_login_identity=f"weak-{uuid7()}@example.com",
                admin_password="short",
                admin_display_name="Weak Admin",
            )
        bad_identity = "ab"
        bad_code = f"badid-{uuid7().hex[:8]}"
        with pytest.raises(ValidationFailure):
            organizations.handle_provision_organization(
                session,
                _platform_ctx(actor_id),
                code=bad_code,
                name="Bad Identity",
                admin_login_identity=bad_identity,
                admin_password="password-one",
                admin_display_name="Bad Identity Admin",
            )
        session.rollback()
        assert (
            session.execute(
                select(Organization).where(Organization.code == weak_code)
            ).scalar_one_or_none()
            is None
        )
        assert (
            session.execute(
                select(Organization).where(Organization.code == bad_code)
            ).scalar_one_or_none()
            is None
        )
        assert (
            session.execute(
                select(User).where(User.login_identity == bad_identity)
            ).scalar_one_or_none()
            is None
        )
    finally:
        session.close()


@pytest.mark.db
def test_provisioning_without_platform_capability_is_denied(
    db_engine: Engine,
) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        _ensure_org_admin_role(session)
        actor_id = _actor(session)
        with pytest.raises(PlatformAuthorityRequiredError):
            organizations.handle_provision_organization(
                session,
                _platform_ctx(actor_id, with_capability=False),
                code=f"deny-{uuid7().hex[:8]}",
                name="Denied",
                admin_login_identity=f"d-{uuid7()}@example.com",
                admin_password="password",
                admin_display_name="Denied Admin",
            )
    finally:
        session.close()


@pytest.mark.db
def test_duplicate_admin_login_rolls_back_entire_provision(
    db_engine: Engine,
) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        _ensure_org_admin_role(session)
        actor_id = _actor(session)
        shared_login = f"shared-{uuid7()}@example.com"
        organizations.handle_provision_organization(
            session,
            _platform_ctx(actor_id),
            code=f"first-{uuid7().hex[:8]}",
            name="First",
            admin_login_identity=shared_login,
            admin_password="password-one",
            admin_display_name="Shared Admin",
        )
        new_code = f"second-{uuid7().hex[:8]}"
        with pytest.raises(GrantConflictError):
            organizations.handle_provision_organization(
                session,
                _platform_ctx(actor_id),
                code=new_code,
                name="Second",
                admin_login_identity=shared_login,
                admin_password="password-two",
                admin_display_name="Shared Admin Again",
            )
        session.rollback()
        assert (
            session.execute(
                select(Organization).where(Organization.code == new_code)
            ).scalar_one_or_none()
            is None
        )
    finally:
        session.close()
