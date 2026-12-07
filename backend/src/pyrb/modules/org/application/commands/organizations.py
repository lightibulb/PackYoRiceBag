"""Organization provisioning (Batch E).

Creating an organization is a PLATFORM-level act, transactionally coupled to creating
its initial administrator so an organization can never be committed without an
authorized admin. Duplicate org code or admin login is rejected BEFORE any write.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.domain.authorization import (
    PlatformContext,
    assert_platform_capability,
)
from pyrb.modules.iam.domain.errors import GrantConflictError
from pyrb.modules.iam.infrastructure.models import Grant, Membership, Role, User
from pyrb.modules.org.application.errors import OrganizationAlreadyExistsError
from pyrb.modules.org.application.permissions import PLATFORM_ORGANIZATIONS_CREATE
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.modules.org.infrastructure.repositories import OrganizationRepository
from pyrb.platform.audit.catalogue import (
    CATEGORY_ORGANIZATIONAL,
    ORG_ORGANIZATION_PROVISIONED,
)
from pyrb.platform.audit.context import AuditResource
from pyrb.platform.audit.service import AuditRecorder, user_action_spec
from pyrb.platform.ids import uuid7

ORG_ADMIN_ROLE = "org_admin"


def _org_admin_role(session: SASession) -> Role:
    role = session.execute(
        select(Role).where(Role.name == ORG_ADMIN_ROLE, Role.org_id.is_(None))
    ).scalar_one_or_none()
    if role is None:
        raise GrantConflictError(
            "org_admin system role missing; run the bootstrap CLI before provisioning."
        )
    return role


def handle_provision_organization(
    session: SASession,
    context: PlatformContext,
    *,
    code: str,
    name: str,
    admin_login_identity: str,
    admin_password: str,
    admin_display_name: str,
) -> Organization:
    assert_platform_capability(context, PLATFORM_ORGANIZATIONS_CREATE)

    orgs = OrganizationRepository(session)
    if orgs.find_by_code(code) is not None:
        raise OrganizationAlreadyExistsError()

    existing_admin = session.execute(
        select(User).where(User.login_identity == admin_login_identity)
    ).scalar_one_or_none()
    if existing_admin is not None:
        raise GrantConflictError("Administrator login identity already exists.")

    role = _org_admin_role(session)

    try:
        org = Organization(id=uuid7(), code=code, name=name, status="active")
        orgs.add(org)
        session.flush()

        admin = User(
            id=uuid7(),
            login_identity=admin_login_identity,
            password_hash=hash_password(admin_password),
            display_name=admin_display_name,
            is_active=True,
        )
        session.add(admin)
        session.flush()

        membership = Membership(id=uuid7(), user_id=admin.id, org_id=org.id, is_active=True)
        session.add(membership)
        session.flush()

        grant = Grant(
            id=uuid7(),
            org_id=org.id,
            membership_id=membership.id,
            role_id=role.id,
            granted_by_id=context.user_id,
        )
        session.add(grant)

        AuditRecorder(session).record(
            user_action_spec(
                action=ORG_ORGANIZATION_PROVISIONED,
                category=CATEGORY_ORGANIZATIONAL,
                user_id=context.user_id,
                org_id=org.id,
                resource=AuditResource(type="organization", id=str(org.id)),
                metadata={"code": code, "admin_user_id": str(admin.id)},
            )
        )
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise GrantConflictError("Provisioning conflicted with existing records.") from exc
    return org
