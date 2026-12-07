"""Explicit, audited IAM bootstrap. Never auto-run (P0.3 D12, ADR-019).

There is no superuser bypass in the application. The first organization administrator
is created here, by an operator, in one transaction. Re-running is idempotent and never
overwrites an existing password.
"""

from __future__ import annotations

import argparse
import getpass
import os
import sys
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session as SASession
from sqlalchemy.orm import sessionmaker

import pyrb.platform.audit.catalogue as _audit_catalogue
import pyrb.platform.audit.context as _audit_context
import pyrb.platform.audit.service as _audit_service
from pyrb.config import get_settings
from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.infrastructure.authorization_repositories import (
    GrantRepository,
    MembershipRepository,
    PermissionRepository,
)
from pyrb.modules.iam.infrastructure.models import Grant, Membership, Role, RolePermission, User
from pyrb.modules.iam.infrastructure.repositories import UserRepository
from pyrb.permission_registry import (
    ORG_ADMIN_PERMISSIONS,
    PLATFORM_ADMIN_PERMISSIONS,
)
from pyrb.platform.db import create_database_engine, create_session_factory
from pyrb.platform.ids import uuid7

SYSTEM_ADMIN_ROLE = "org_admin"


def bootstrap_first_user(
    factory: sessionmaker[SASession],
    login_identity: str,
    password: str,
    display_name: str,
) -> str:
    """Create a user if absent. Returns created or exists. Never overwrites."""
    session: SASession = factory()
    try:
        users = UserRepository(session)
        if users.get_by_login_identity(login_identity) is not None:
            return "exists"
        users.add(
            User(
                id=uuid7(),
                login_identity=login_identity,
                password_hash=hash_password(password),
                display_name=display_name,
                is_active=True,
            )
        )
        session.commit()
        return "created"
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def bootstrap_organization_admin(
    factory: sessionmaker[SASession],
    *,
    login_identity: str,
    password: str,
    display_name: str,
    org_id: uuid.UUID,
) -> str:
    """Create user, system admin role, membership and grant in ONE transaction.

    The organization record itself arrives in P1.3; org_id is supplied by the operator
    (ADR-019). Requires migration 0003 to have seeded the permission catalogue.
    """
    session: SASession = factory()
    try:
        users = UserRepository(session)
        user = users.get_by_login_identity(login_identity)
        if user is None:
            user = User(
                id=uuid7(),
                login_identity=login_identity,
                password_hash=hash_password(password),
                display_name=display_name,
                is_active=True,
            )
            users.add(user)
            session.flush()

        codes = ORG_ADMIN_PERMISSIONS
        permissions = PermissionRepository(session).by_codes(codes)
        if len(permissions) != len(codes):
            raise RuntimeError(
                "permission catalogue incomplete; run alembic upgrade head (through 0014) first"
            )

        role = session.execute(
            select(Role).where(Role.name == SYSTEM_ADMIN_ROLE, Role.org_id.is_(None))
        ).scalar_one_or_none()
        if role is None:
            role = Role(
                id=uuid7(),
                org_id=None,
                name=SYSTEM_ADMIN_ROLE,
                description="Organization administrator. Seeded by the bootstrap command.",
                is_system=True,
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
        for permission in permissions:
            if permission.id not in attached:
                session.add(
                    RolePermission(id=uuid7(), role_id=role.id, permission_id=permission.id)
                )

        memberships = MembershipRepository(session)
        membership = memberships.get(user.id, org_id)
        if membership is None:
            membership = Membership(id=uuid7(), user_id=user.id, org_id=org_id, is_active=True)
            memberships.add(membership)
            session.flush()
        else:
            membership.is_active = True

        grant_repo = GrantRepository(session)
        if grant_repo.active(membership.id, role.id) is None:
            grant_repo.add(
                Grant(
                    id=uuid7(),
                    org_id=org_id,
                    membership_id=membership.id,
                    role_id=role.id,
                    granted_by_id=None,
                )
            )

        # Batch D audit coverage
        _audit_service.AuditRecorder(session).record(
            _audit_context.AuditEventSpec(
                action=_audit_catalogue.IAM_BOOTSTRAP_ORGANIZATION_ADMIN,
                category=_audit_catalogue.CATEGORY_ACCESS_CONTROL,
                outcome=_audit_catalogue.OUTCOME_SUCCESS,
                actor=_audit_context.AuditActor(type=_audit_catalogue.ACTOR_SYSTEM),
                severity=_audit_catalogue.SEVERITY_CRITICAL,
                resource=_audit_context.AuditResource(type="organization", id=str(org_id)),
                org_context=_audit_context.AuditOrgContext(org_id=org_id),
                metadata={"bootstrap": True},
            )
        )
        session.commit()
        return "organization admin ready"
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


PLATFORM_ADMIN_ROLE = "platform_admin"


def bootstrap_platform_admin(
    factory: sessionmaker[SASession],
    *,
    login_identity: str,
    password: str,
    display_name: str,
    org_id: uuid.UUID,
) -> str:
    """Create the first PLATFORM administrator in ONE transaction (ADR-020).

    The platform role is global (org_id NULL), system-owned and is_platform true.
    Its grant attaches to a membership, because platform authority reuses the
    ordinary grant chain. Requires migration 0004.
    """
    session: SASession = factory()
    try:
        bootstrap_organization_admin(
            factory,
            login_identity=login_identity,
            password=password,
            display_name=display_name,
            org_id=org_id,
        )
        users = UserRepository(session)
        user = users.get_by_login_identity(login_identity)
        if user is None:
            raise RuntimeError("bootstrap user missing after organization bootstrap")

        codes = PLATFORM_ADMIN_PERMISSIONS
        permissions = PermissionRepository(session).by_codes(codes)
        if len(permissions) != len(codes):
            raise RuntimeError(
                "platform catalogue incomplete; run alembic upgrade head (through 0014) first"
            )

        role = session.execute(
            select(Role).where(Role.name == PLATFORM_ADMIN_ROLE, Role.org_id.is_(None))
        ).scalar_one_or_none()
        if role is None:
            role = Role(
                id=uuid7(),
                org_id=None,
                name=PLATFORM_ADMIN_ROLE,
                description="Platform administrator. Global account lifecycle only.",
                is_system=True,
                is_platform=True,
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
        for permission in permissions:
            if permission.id not in attached:
                session.add(
                    RolePermission(id=uuid7(), role_id=role.id, permission_id=permission.id)
                )

        membership = MembershipRepository(session).get(user.id, org_id)
        if membership is None:
            raise RuntimeError("membership missing after organization bootstrap")
        grants = GrantRepository(session)
        if grants.active(membership.id, role.id) is None:
            grants.add(
                Grant(
                    id=uuid7(),
                    org_id=org_id,
                    membership_id=membership.id,
                    role_id=role.id,
                    granted_by_id=None,
                )
            )
        # Batch D audit coverage
        _audit_service.AuditRecorder(session).record(
            _audit_context.AuditEventSpec(
                action=_audit_catalogue.IAM_BOOTSTRAP_PLATFORM_ADMIN,
                category=_audit_catalogue.CATEGORY_ACCESS_CONTROL,
                outcome=_audit_catalogue.OUTCOME_SUCCESS,
                actor=_audit_context.AuditActor(type=_audit_catalogue.ACTOR_SYSTEM),
                severity=_audit_catalogue.SEVERITY_CRITICAL,
                resource=_audit_context.AuditResource(type="platform", id="bootstrap"),
                metadata={"bootstrap": True},
            )
        )
        session.commit()
        return "platform admin ready"
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def bootstrap_installation(
    factory: sessionmaker[SASession],
    *,
    login_identity: str,
    password: str,
    display_name: str,
    org_code: str,
    org_name: str,
) -> str:
    """Fresh-install bootstrap: organization + platform admin + org admin, ONE txn.

    This is the only path that creates the FIRST organization, because no platform
    authority exists yet. It is operator-run, never auto-executed, and idempotent:
    re-running returns early without duplicating rows. The organization and its initial
    administrator commit together, so no orphaned organization is possible.
    """
    from pyrb.modules.org.infrastructure.models import Organization
    from pyrb.modules.org.infrastructure.repositories import OrganizationRepository
    from pyrb.permission_registry import ORG_ADMIN_PERMISSIONS, PLATFORM_ADMIN_PERMISSIONS

    session: SASession = factory()
    try:
        orgs = OrganizationRepository(session)
        org = orgs.find_by_code(org_code)
        if org is None:
            org = Organization(id=uuid7(), code=org_code, name=org_name, status="active")
            orgs.add(org)
            session.flush()

        users = UserRepository(session)
        user = users.get_by_login_identity(login_identity)
        if user is None:
            user = User(
                id=uuid7(),
                login_identity=login_identity,
                password_hash=hash_password(password),
                display_name=display_name,
                is_active=True,
            )
            users.add(user)
            session.flush()

        perms = PermissionRepository(session)

        def ensure_role(
            name: str, description: str, codes: frozenset[str], is_platform: bool
        ) -> Role:
            role = session.execute(
                select(Role).where(Role.name == name, Role.org_id.is_(None))
            ).scalar_one_or_none()
            if role is None:
                role = Role(
                    id=uuid7(),
                    org_id=None,
                    name=name,
                    description=description,
                    is_system=True,
                    is_platform=is_platform,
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
            for permission in perms.by_codes(codes):
                if permission.id not in attached:
                    session.add(
                        RolePermission(id=uuid7(), role_id=role.id, permission_id=permission.id)
                    )
            return role

        memberships = MembershipRepository(session)
        membership = memberships.get(user.id, org.id)
        if membership is None:
            membership = Membership(id=uuid7(), user_id=user.id, org_id=org.id, is_active=True)
            memberships.add(membership)
            session.flush()
        else:
            membership.is_active = True

        grant_repo = GrantRepository(session)

        org_admin = ensure_role(
            "org_admin", "Organization administrator.", ORG_ADMIN_PERMISSIONS, False
        )
        if grant_repo.active(membership.id, org_admin.id) is None:
            grant_repo.add(
                Grant(
                    id=uuid7(),
                    org_id=org.id,
                    membership_id=membership.id,
                    role_id=org_admin.id,
                    granted_by_id=None,
                )
            )

        platform_admin = ensure_role(
            "platform_admin", "Platform administrator.", PLATFORM_ADMIN_PERMISSIONS, True
        )
        if grant_repo.active(membership.id, platform_admin.id) is None:
            grant_repo.add(
                Grant(
                    id=uuid7(),
                    org_id=org.id,
                    membership_id=membership.id,
                    role_id=platform_admin.id,
                    granted_by_id=None,
                )
            )

        session.commit()
        return "installation ready"
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def _read_password() -> str | None:
    supplied = os.environ.get("PYRB_BOOTSTRAP_PASSWORD")
    if supplied:
        return supplied
    password = getpass.getpass("Password: ")
    if password != getpass.getpass("Confirm password: "):
        sys.stderr.write("Passwords do not match.\n")
        return None
    return password


def main() -> int:
    parser = argparse.ArgumentParser(description="IAM bootstrap. Idempotent; never overwrites.")
    parser.add_argument("--login", required=True, help="Login identity, e.g. an email.")
    parser.add_argument("--name", required=True, help="Display name.")
    parser.add_argument("--org-id", help="Organization UUID. Omit to create the user only.")
    parser.add_argument("--org-code", help="Create the first organization with this code.")
    parser.add_argument("--org-name", help="Display name for the first organization.")
    parser.add_argument(
        "--platform-admin",
        action="store_true",
        help="Also grant the global platform account-lifecycle capability.",
    )
    args = parser.parse_args()

    password = _read_password()
    if not password:
        sys.stderr.write("Password must not be empty.\n")
        return 1

    settings = get_settings()
    engine = create_database_engine(settings.database)
    factory = create_session_factory(engine)
    try:
        if args.org_code and args.org_name:
            result = bootstrap_installation(
                factory,
                login_identity=args.login,
                password=password,
                display_name=args.name,
                org_code=args.org_code,
                org_name=args.org_name,
            )
        elif args.org_id and args.platform_admin:
            result = bootstrap_platform_admin(
                factory,
                login_identity=args.login,
                password=password,
                display_name=args.name,
                org_id=uuid.UUID(args.org_id),
            )
        elif args.org_id:
            result = bootstrap_organization_admin(
                factory,
                login_identity=args.login,
                password=password,
                display_name=args.name,
                org_id=uuid.UUID(args.org_id),
            )
        else:
            result = bootstrap_first_user(factory, args.login, password, args.name)
    finally:
        engine.dispose()

    sys.stdout.write(result + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
