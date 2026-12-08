"""Branch identifier validation for configuration (Batch F, finding F4).

An invalid resource identifier must never silently widen into a broader-scope
lookup. Validation goes through the org module's public query facade, so config
still performs NO cross-module table reads (ADR-023 decision 7).

Policy:
- branch must exist AND belong to the organization, for reads and writes;
- an INACTIVE branch additionally rejects writes, matching the org lifecycle
  rules, but remains readable so operators can inspect historical settings.
"""

from __future__ import annotations

import uuid

from sqlalchemy.orm import Session as SASession

from pyrb.modules.org.application.queries import get_branch
from pyrb.platform.errors import AppError


class ConfigBranchNotFoundError(AppError):
    status_code = 404
    code = "config.branch_not_found"
    title = "Branch Not Found"
    safe_detail = "The branch does not exist in this organization."


class ConfigBranchInactiveError(AppError):
    status_code = 409
    code = "config.branch_inactive"
    title = "Branch Inactive"
    safe_detail = "Configuration cannot be modified for an inactive branch."


def assert_branch_usable(
    session: SASession,
    org_id: uuid.UUID,
    branch_id: uuid.UUID,
    *,
    require_active: bool,
) -> None:
    view = get_branch(session, branch_id, org_id)
    if view is None:
        raise ConfigBranchNotFoundError()
    if require_active and view.status != "active":
        raise ConfigBranchInactiveError()
