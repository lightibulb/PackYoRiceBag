"""Branch lifecycle commands (Batch C).

Canonical lock order: organization -> branch.
Creation and activation require an active organization. Deactivation is allowed for
cleanup even if the organization is inactive, but is blocked while active warehouses
exist. Missing resources still raise LookupError for compatibility with the existing
org API tests; Batch K will align the full error contract.
"""

from __future__ import annotations

import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.domain.errors import AuthorizationDeniedError, GrantConflictError
from pyrb.modules.org.application.errors import (
    BranchHasActiveWarehousesError,
    OrganizationInactiveError,
)
from pyrb.modules.org.application.permissions import (
    BRANCHES_CREATE,
    BRANCHES_DEACTIVATE,
    BRANCHES_UPDATE,
)
from pyrb.modules.org.infrastructure.models import Branch
from pyrb.modules.org.infrastructure.repositories import BranchRepository, OrganizationRepository
from pyrb.platform.ids import uuid7


def _lock_org(session: SASession, org_id: uuid.UUID, *, require_active: bool) -> None:
    org = OrganizationRepository(session).get_for_share(org_id)
    if org is None:
        raise LookupError("Organization not found.")
    if require_active and org.status != "active":
        raise OrganizationInactiveError()


def handle_create_branch(
    session: SASession, context: AuthorizationContext, *, code: str, name: str
) -> Branch:
    if not context.has(BRANCHES_CREATE):
        raise AuthorizationDeniedError()
    _lock_org(session, context.org_id, require_active=True)
    branch = Branch(
        id=uuid7(), organization_id=context.org_id, code=code, name=name, status="active"
    )
    BranchRepository(session).add(branch)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise GrantConflictError("Branch code already exists in this organization.") from exc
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
    branch.status = "active"
    session.commit()
    return branch
