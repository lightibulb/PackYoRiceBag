"""Organization provisioning (Batch E; owner-only writes corrected in Batch I).

Creating an organization is a PLATFORM-level act, transactionally coupled to
creating its initial administrator so an organization can never be committed
without an authorized admin.

Boundary (ADR-005 / ADR-026): this command writes ONLY org.organization. The
iam.user / iam.membership / iam.grant rows are written by iam's own provisioning
service, inside this same transaction. The previous version inserted iam rows
directly from org, which violated owner-only schema writes.
"""

from __future__ import annotations

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam import (
    GrantConflictError,
    PlatformContext,
    assert_login_identity_available,
    assert_platform_capability,
    provision_initial_admin,
    validate_password,
)
from pyrb.modules.org.application.errors import OrganizationAlreadyExistsError
from pyrb.modules.org.application.permissions import PLATFORM_ORGANIZATIONS_CREATE
from pyrb.modules.org.application.provisioning import create_organization
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.modules.org.infrastructure.repositories import OrganizationRepository
from pyrb.platform.audit.catalogue import (
    CATEGORY_ORGANIZATIONAL,
    ORG_ORGANIZATION_PROVISIONED,
)
from pyrb.platform.audit.context import AuditResource
from pyrb.platform.audit.service import AuditRecorder, user_action_spec
from pyrb.platform.errors import integrity_constraint_name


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
    validate_password(admin_password)

    orgs = OrganizationRepository(session)
    if orgs.find_by_code(code) is not None:
        raise OrganizationAlreadyExistsError()
    assert_login_identity_available(session, admin_login_identity)

    try:
        org_id = create_organization(session, code=code, name=name)
        admin_id = provision_initial_admin(
            session,
            org_id=org_id,
            login_identity=admin_login_identity,
            password=admin_password,
            display_name=admin_display_name,
            granted_by_id=context.user_id,
        )
        AuditRecorder(session).record(
            user_action_spec(
                action=ORG_ORGANIZATION_PROVISIONED,
                category=CATEGORY_ORGANIZATIONAL,
                user_id=context.user_id,
                org_id=org_id,
                resource=AuditResource(type="organization", id=str(org_id)),
                metadata={"code": code, "admin_user_id": str(admin_id)},
            )
        )
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        constraint = integrity_constraint_name(exc)
        if constraint == "uq_organization_code":
            raise OrganizationAlreadyExistsError() from exc
        if constraint == "uq_user_login_identity":
            raise GrantConflictError("Administrator login identity already exists.") from exc
        raise

    org = orgs.get(org_id)
    if org is None:  # pragma: no cover - defensive, commit succeeded
        raise GrantConflictError("Provisioned organization could not be re-read.")
    return org
