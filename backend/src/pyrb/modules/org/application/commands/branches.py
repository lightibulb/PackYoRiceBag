"""Branch lifecycle commands.

Batch C added lifecycle integrity. Batch D adds audit coverage.

Canonical lock order: organization -> branch.

Every committed transition records an audit event in the SAME transaction. An
idempotent no-op records nothing, because no logical change occurred.

Missing resources still raise LookupError for compatibility with the existing org API
tests. Batch K will align the full RFC 9457 error contract.
"""

from __future__ import annotations

import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.domain.errors import AuthorizationDeniedError
from pyrb.modules.org.application.errors import (
    BranchHasActiveWarehousesError,
    OrganizationInactiveError,
    OrgCodeConflictError,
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


def _lock_org(session: SASession, org_id: uuid.UUID, *, require_active: bool) -> None:
    org = OrganizationRepository(session).get_for_share(org_id)
    if org is None:
        raise LookupError("Organization not found.")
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

    _lock_org(session, context.org_id, require_active=True)

    branch = Branch(
        id=uuid7(),
        organization_id=context.org_id,
        code=code,
        name=name,
        status="active",
    )
    BranchRepository(session).add(branch)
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
        raise LookupError("Branch not found in this organization.")

    _lock_org(session, context.org_id, require_active=False)

    branch = repo.get_for_update(branch_id, context.org_id)
    if branch is None:
        raise LookupError("Branch not found in this organization.")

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
        raise LookupError("Branch not found in this organization.")

    _lock_org(session, context.org_id, require_active=True)

    branch = repo.get_for_update(branch_id, context.org_id)
    if branch is None:
        raise LookupError("Branch not found in this organization.")

    if branch.status == "active":
        return branch

    branch.status = "active"
    _audit(session, context, ORG_BRANCH_ACTIVATED, branch.id, {})
    session.commit()
    return branch
