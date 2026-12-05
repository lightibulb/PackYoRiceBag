"""Branch lifecycle commands."""

from __future__ import annotations

import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.domain.errors import GrantConflictError
from pyrb.modules.org.infrastructure.models import Branch
from pyrb.modules.org.infrastructure.repositories import BranchRepository
from pyrb.platform.ids import uuid7


def handle_create_branch(
    session: SASession, context: AuthorizationContext, *, code: str, name: str
) -> Branch:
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
    repo = BranchRepository(session)
    branch = repo.get_in_org(branch_id, context.org_id)
    if branch is None:
        raise LookupError("Branch not found in this organization.")
    branch.status = "inactive"
    session.commit()
    return branch
