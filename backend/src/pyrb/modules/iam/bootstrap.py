"""Explicit, audited IAM bootstrap. Never auto-run (P0.3 D12, ADR-019).

P1R-2 P3 / ADR-027:
- Installation is ONE-TIME, enforced by the iam.installation_state singleton
  row (PK guard) plus a transaction-scoped advisory lock. Repeating with the
  recorded identity is a strict no-op; any other identity is refused. It can
  never create additional privileged identities.
- Every public bootstrap function owns exactly ONE session and ONE commit.
  Internal helpers never commit.
- Every bootstrap role validates the COMPLETE expected permission set and
  the scope/system/platform/active invariants of any reused role.
- Post-installation platform-admin extension is a trusted operator act that
  requires --confirm-platform-admin-extension and is audited as such.
"""

from __future__ import annotations

import argparse
import getpass
import os
import sys
import uuid

from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as SASession
from sqlalchemy.orm import sessionmaker

from pyrb.config import get_settings
from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.application.password_policy import (
    validate_login_identity,
    validate_password,
)
from pyrb.modules.iam.application.platform_continuity import lock_platform_authority
from pyrb.modules.iam.domain.errors import (
    BootstrapStateInvalidError,
    InstallationAlreadyCompleteError,
)
from pyrb.modules.iam.infrastructure.authorization_repositories import (
    GrantRepository,
    MembershipRepository,
    PermissionRepository,
)
from pyrb.modules.iam.infrastructure.models import (
    Grant,
    InstallationState,
    Membership,
    Role,
    RolePermission,
    User,
)
from pyrb.modules.iam.infrastructure.repositories import UserRepository
from pyrb.permission_registry import ORG_ADMIN_PERMISSIONS, PLATFORM_ADMIN_PERMISSIONS
from pyrb.platform.audit.catalogue import (
    ACTOR_SYSTEM,
    CATEGORY_ACCESS_CONTROL,
    IAM_BOOTSTRAP_INSTALLATION,
    IAM_BOOTSTRAP_ORGANIZATION_ADMIN,
    IAM_BOOTSTRAP_PLATFORM_ADMIN,
    OUTCOME_SUCCESS,
    SEVERITY_CRITICAL,
)
from pyrb.platform.audit.context import AuditActor, AuditEventSpec, AuditOrgContext, AuditResource
from pyrb.platform.audit.service import AuditRecorder
from pyrb.platform.db import create_database_engine, create_session_factory
from pyrb.platform.errors import ValidationFailure, integrity_constraint_name
from pyrb.platform.ids import uuid7

SYSTEM_ADMIN_ROLE = "org_admin"
PLATFORM_ADMIN_ROLE = "platform_admin"
_INSTALL_LOCK_KEY = "iam.installation_bootstrap"


def _validate_bootstrap_credentials(login_identity: str, password: str) -> None:
    validate_login_identity(login_identity)
    validate_password(password)


def _lock_installation(session: SASession) -> None:
    session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:lock_key)::bigint)"),
        {"lock_key": _INSTALL_LOCK_KEY},
    )


def _ensure_bootstrap_role(
    session: SASession,
    name: str,
    description: str,
    codes: frozenset[str],
    is_platform: bool,
) -> Role:
    """Complete-catalogue validation + role-invariant validation. Never commits."""
    permissions = PermissionRepository(session).by_codes(codes)
    found = {p.code for p in permissions}
    missing = set(codes) - found
    if missing:
        raise BootstrapStateInvalidError(
            f"permission catalogue incomplete: {sorted(missing)}; run alembic upgrade head first"
        )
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
    elif (
        role.org_id is not None
        or not role.is_system
        or role.is_platform != is_platform
        or not role.is_active
    ):
        raise BootstrapStateInvalidError(
            f"existing role {name!r} violates bootstrap scope/flag invariants"
        )
    attached = {
        row.permission_id
        for row in session.execute(
            select(RolePermission).where(RolePermission.role_id == role.id)
        ).scalars()
    }
    for permission in permissions:
        if permission.id not in attached:
            session.add(RolePermission(id=uuid7(), role_id=role.id, permission_id=permission.id))
    return role


def _org_admin_in_session(
    session: SASession,
    *,
    login_identity: str,
    password: str,
    display_name: str,
    org_id: uuid.UUID,
) -> User:
    """User + org_admin role + membership + grant. NEVER commits."""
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
    elif not user.is_active:
        raise BootstrapStateInvalidError("existing bootstrap identity is inactive; refusing reuse")
    role = _ensure_bootstrap_role(
        session,
        SYSTEM_ADMIN_ROLE,
        "Organization administrator. Seeded by the bootstrap command.",
        ORG_ADMIN_PERMISSIONS,
        False,
    )
    memberships = MembershipRepository(session)
    membership = memberships.get(user.id, org_id)
    if membership is None:
        membership = Membership(id=uuid7(), user_id=user.id, org_id=org_id, is_active=True)
        memberships.add(membership)
        session.flush()
    else:
        membership.is_active = True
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
    return user


def bootstrap_first_user(
    factory: sessionmaker[SASession],
    login_identity: str,
    password: str,
    display_name: str,
) -> str:
    """Create a user if absent. Returns created or exists. Never overwrites."""
    _validate_bootstrap_credentials(login_identity, password)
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
    """One session, one commit. Operator path; audited."""
    _validate_bootstrap_credentials(login_identity, password)
    session: SASession = factory()
    try:
        _org_admin_in_session(
            session,
            login_identity=login_identity,
            password=password,
            display_name=display_name,
            org_id=org_id,
        )
        AuditRecorder(session).record(
            AuditEventSpec(
                action=IAM_BOOTSTRAP_ORGANIZATION_ADMIN,
                category=CATEGORY_ACCESS_CONTROL,
                outcome=OUTCOME_SUCCESS,
                actor=AuditActor(type=ACTOR_SYSTEM),
                severity=SEVERITY_CRITICAL,
                resource=AuditResource(type="organization", id=str(org_id)),
                org_context=AuditOrgContext(org_id=org_id),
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


def bootstrap_platform_admin(
    factory: sessionmaker[SASession],
    *,
    login_identity: str,
    password: str,
    display_name: str,
    org_id: uuid.UUID,
    confirm_extension: bool = False,
) -> str:
    """ATOMIC platform-admin bootstrap (one session, one commit).

    Post-installation this is the documented break-glass / expansion path
    (ADR-027) and requires explicit operator confirmation. It serializes on
    the platform advisory lock so it cannot race a continuity-protected
    revocation or deactivation.
    """
    _validate_bootstrap_credentials(login_identity, password)
    session: SASession = factory()
    try:
        lock_platform_authority(session)
        state = session.get(InstallationState, 1)
        if state is not None and not confirm_extension:
            raise InstallationAlreadyCompleteError(
                "installation already complete; creating another platform "
                "administrator requires --confirm-platform-admin-extension "
                "(trusted operator act, audited)"
            )
        user = _org_admin_in_session(
            session,
            login_identity=login_identity,
            password=password,
            display_name=display_name,
            org_id=org_id,
        )
        role = _ensure_bootstrap_role(
            session,
            PLATFORM_ADMIN_ROLE,
            "Platform administrator.",
            PLATFORM_ADMIN_PERMISSIONS,
            True,
        )
        membership = MembershipRepository(session).get(user.id, org_id)
        if membership is None:
            raise BootstrapStateInvalidError("membership missing after organization bootstrap")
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
        AuditRecorder(session).record(
            AuditEventSpec(
                action=IAM_BOOTSTRAP_PLATFORM_ADMIN,
                category=CATEGORY_ACCESS_CONTROL,
                outcome=OUTCOME_SUCCESS,
                actor=AuditActor(type=ACTOR_SYSTEM),
                severity=SEVERITY_CRITICAL,
                resource=AuditResource(type="platform", id="bootstrap"),
                metadata={"bootstrap": True, "post_installation_extension": state is not None},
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
    """ONE-TIME fresh installation: org + roles + user + membership + grants
    + installation state + audit, in ONE transaction.

    Second-attempt contract (tested):
    - same recorded login AND org code -> strict no-op, "already installed";
      nothing is re-granted, no password is touched.
    - any other login or org code -> InstallationAlreadyCompleteError.
    - org code or login exists WITHOUT installation state -> refused as
      inconsistent legacy state; adoption is a documented owner procedure.
    """
    from pyrb.modules.org import create_organization, find_organization_id_by_code

    _validate_bootstrap_credentials(login_identity, password)
    session: SASession = factory()
    try:
        _lock_installation(session)
        state = session.get(InstallationState, 1)
        if state is not None:
            org_id = find_organization_id_by_code(session, org_code)
            user = UserRepository(session).get_by_login_identity(login_identity)
            if (
                org_id == state.organization_id
                and user is not None
                and user.id == state.admin_user_id
            ):
                return "already installed"
            raise InstallationAlreadyCompleteError()
        if find_organization_id_by_code(session, org_code) is not None:
            raise BootstrapStateInvalidError(
                "organization code exists without installation state; see bootstrap runbook"
            )
        if UserRepository(session).get_by_login_identity(login_identity) is not None:
            raise BootstrapStateInvalidError(
                "login identity exists without installation state; see bootstrap runbook"
            )
        org_id = create_organization(session, code=org_code, name=org_name)
        user = User(
            id=uuid7(),
            login_identity=login_identity,
            password_hash=hash_password(password),
            display_name=display_name,
            is_active=True,
        )
        session.add(user)
        session.flush()
        org_admin = _ensure_bootstrap_role(
            session,
            SYSTEM_ADMIN_ROLE,
            "Organization administrator.",
            ORG_ADMIN_PERMISSIONS,
            False,
        )
        platform_admin = _ensure_bootstrap_role(
            session,
            PLATFORM_ADMIN_ROLE,
            "Platform administrator.",
            PLATFORM_ADMIN_PERMISSIONS,
            True,
        )
        membership = Membership(id=uuid7(), user_id=user.id, org_id=org_id, is_active=True)
        session.add(membership)
        session.flush()
        grants = GrantRepository(session)
        for role in (org_admin, platform_admin):
            grants.add(
                Grant(
                    id=uuid7(),
                    org_id=org_id,
                    membership_id=membership.id,
                    role_id=role.id,
                    granted_by_id=None,
                )
            )
        session.add(InstallationState(id=1, organization_id=org_id, admin_user_id=user.id))
        AuditRecorder(session).record(
            AuditEventSpec(
                action=IAM_BOOTSTRAP_INSTALLATION,
                category=CATEGORY_ACCESS_CONTROL,
                outcome=OUTCOME_SUCCESS,
                actor=AuditActor(type=ACTOR_SYSTEM),
                severity=SEVERITY_CRITICAL,
                org_context=AuditOrgContext(org_id=org_id),
                resource=AuditResource(type="organization", id=str(org_id)),
                metadata={"org_code": org_code, "admin_user_id": str(user.id)},
            )
        )
        try:
            session.commit()
        except IntegrityError as exc:
            session.rollback()
            if integrity_constraint_name(exc) == "pk_installation_state":
                raise InstallationAlreadyCompleteError(
                    "a concurrent installation completed first"
                ) from exc
            raise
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
    parser = argparse.ArgumentParser(description="IAM bootstrap. One-time installation; audited.")
    parser.add_argument("--login", required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--org-id")
    parser.add_argument("--org-code")
    parser.add_argument("--org-name")
    parser.add_argument("--platform-admin", action="store_true")
    parser.add_argument(
        "--confirm-platform-admin-extension",
        action="store_true",
        help="Trusted operator confirmation required to create an additional "
        "platform administrator AFTER installation (ADR-027 break-glass).",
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
                    confirm_extension=args.confirm_platform_admin_extension,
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
        except ValidationFailure as exc:
            sys.stderr.write(f"Invalid credentials: {exc.detail}\n")
            return 1
    finally:
        engine.dispose()
    sys.stdout.write(result + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
