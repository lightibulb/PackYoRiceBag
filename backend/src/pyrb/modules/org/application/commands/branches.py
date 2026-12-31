"""Branch lifecycle commands.

Batch C added lifecycle integrity. Batch D adds audit coverage.

Canonical lock order: organization -> branch.

Every committed transition records an audit event in the SAME transaction. An
idempotent no-op records nothing, because no logical change occurred.

Missing resources raise stable org.* domain errors (Batch K). A foreign resource
is indistinguishable from a missing one, so denial leaks no cross-tenant existence.
"""

from __future__ import annotations

import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam import AuthorizationContext, AuthorizationDeniedError
from pyrb.modules.org.application.errors import (
    BranchHasActiveWarehousesError,
    BranchNotFoundError,
    OrganizationInactiveError,
    OrganizationNotFoundError,
    OrgCodeConflictError,
    SingleBranchPostureError,
)
from pyrb.modules.org.application.permissions import (
    BRANCHES_CREATE,
    BRANCHES_DEACTIVATE,
    BRANCHES_UPDATE,
)
from pyrb.modules.org.infrastructure.models import Branch
from pyrb.modules.org.infrastructure.repositories import BranchRepository, OrganizationRepository
from pyrb.platform.audit.catalogue import (
    CATEGORY_ORGANIZATIONAL,
    ORG_BRANCH_ACTIVATED,
    ORG_BRANCH_CREATED,
    ORG_BRANCH_DEACTIVATED,
)
from pyrb.platform.audit.context import AuditResource
from pyrb.platform.audit.service import AuditRecorder, user_action_spec
from pyrb.platform.errors import integrity_constraint_name
from pyrb.platform.ids import uuid7


def _lock_org(
    session: SASession,
    org_id: uuid.UUID,
    *,
    require_active: bool,
    exclusive: bool = False,
) -> None:
    repo = OrganizationRepository(session)
    org = repo.get_for_update(org_id) if exclusive else repo.get_for_share(org_id)
    if org is None:
        raise OrganizationNotFoundError()
    if require_active and org.status != "active":
        raise OrganizationInactiveError()


def _audit(
    session: SASession,
    context: AuthorizationContext,
    action: str,
    branch_id: uuid.UUID,
    metadata: dict,
) -> None:
    AuditRecorder(session).record(
        user_action_spec(
            action=action,
            category=CATEGORY_ORGANIZATIONAL,
            user_id=context.user_id,
            org_id=context.org_id,
            resource=AuditResource(type="branch", id=str(branch_id)),
            metadata=metadata,
        )
    )


def handle_create_branch(
    session: SASession, context: AuthorizationContext, *, code: str, name: str
) -> Branch:
    if not context.has(BRANCHES_CREATE):
        raise AuthorizationDeniedError()

    _lock_org(session, context.org_id, require_active=True, exclusive=True)

    repo = BranchRepository(session)
    if repo.find_by_code(context.org_id, code) is not None:
        raise OrgCodeConflictError()
    if repo.has_active_branch(context.org_id):
        raise SingleBranchPostureError()

    branch = Branch(
        id=uuid7(),
        organization_id=context.org_id,
        code=code,
        name=name,
        status="active",
    )
    repo.add(branch)
    _audit(session, context, ORG_BRANCH_CREATED, branch.id, {"code": code})

    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if integrity_constraint_name(exc) == "uq_branch_org_code":
            raise OrgCodeConflictError() from exc
        raise exc

    return branch


def handle_deactivate_branch(
    session: SASession, context: AuthorizationContext, *, branch_id: uuid.UUID
) -> Branch:
    if not context.has(BRANCHES_DEACTIVATE):
        raise AuthorizationDeniedError()

    repo = BranchRepository(session)
    if repo.get_in_org(branch_id, context.org_id) is None:
        raise BranchNotFoundError()

    _lock_org(session, context.org_id, require_active=False)

    branch = repo.get_for_update(branch_id, context.org_id)
    if branch is None:
        raise BranchNotFoundError()

    if branch.status == "inactive":
        return branch

    if repo.has_active_warehouses(branch.id):
        raise BranchHasActiveWarehousesError()

    branch.status = "inactive"
    _audit(session, context, ORG_BRANCH_DEACTIVATED, branch.id, {})
    session.commit()
    return branch


def handle_activate_branch(
    session: SASession, context: AuthorizationContext, *, branch_id: uuid.UUID
) -> Branch:
    if not context.has(BRANCHES_UPDATE):
        raise AuthorizationDeniedError()

    repo = BranchRepository(session)
    if repo.get_in_org(branch_id, context.org_id) is None:
        raise BranchNotFoundError()

    _lock_org(session, context.org_id, require_active=True, exclusive=True)

    branch = repo.get_for_update(branch_id, context.org_id)
    if branch is None:
        raise BranchNotFoundError()

    if branch.status == "active":
        return branch
    if repo.has_active_branch(context.org_id, exclude_branch_id=branch.id):
        raise SingleBranchPostureError()

    branch.status = "active"
    _audit(session, context, ORG_BRANCH_ACTIVATED, branch.id, {})
    session.commit()
    return branch
