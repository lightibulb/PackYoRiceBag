"""D12 B3: branch scope enforced in configuration handlers and SQL queries.

Real PostgreSQL. Marker db. These tests invoke application handlers directly
(bypassing the HTTP edge) and query the repository directly, proving branch
authorization is not an endpoint filter. HTTP-layer and concurrency isolation
tests belong to the B5 batch.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest

from pyrb.modules.config.application import permissions as perms
from pyrb.modules.config.application.commands import settings as config_commands
from pyrb.modules.config.application.queries import (
    list_effective_authorized,
    list_stored_authorized,
    resolve_effective,
)
from pyrb.modules.config.application.registry import SCOPE_BRANCH, SCOPE_ORGANIZATION
from pyrb.modules.config.infrastructure.repositories import ConfigValueRepository
from pyrb.modules.iam.application.authorization import resolve_permissions
from pyrb.modules.iam.domain.errors import AuthorizationDeniedError, MembershipRequiredError
from pyrb.modules.iam.infrastructure.repositories import UserBranchAssignmentRepository

BRANCH_READ = perms.BRANCH_CONFIG_READ
BRANCH_UPDATE = perms.BRANCH_CONFIG_UPDATE
ORG_READ = perms.ORG_CONFIG_READ
ORG_UPDATE = perms.ORG_CONFIG_UPDATE


def _actor_with_branch_access(iam_kit, org_id, branches, codes=(BRANCH_READ, BRANCH_UPDATE)):
    """Create a real user with membership, assignments, and branch-scoped grants."""
    user = iam_kit.user()
    membership = iam_kit.membership(user, org_id)
    grants = []
    for branch in branches:
        role = iam_kit.role(org_id, codes=codes)
        iam_kit.assign_branch(user.id, branch)
        grants.append(iam_kit.grant(membership, role, org_id, branch_id=branch.id))
    return user, membership, grants


@pytest.mark.db
def test_branch_handler_and_queries_use_verified_branch_context(
    db_session, iam_kit, iam_org_id
) -> None:
    branch = iam_kit.branch(iam_org_id)
    user, _membership, _grants = _actor_with_branch_access(iam_kit, iam_org_id, [branch])
    ctx = iam_kit.context(user.id, iam_org_id, frozenset())

    row = config_commands.handle_set_value(
        db_session,
        ctx,
        key="org.default_timezone",
        value="Asia/Dubai",
        scope=SCOPE_BRANCH,
        org_id=iam_org_id,
        branch_id=branch.id,
        expected_version=None,
    )
    assert row.organization_id == iam_org_id
    assert row.branch_id == branch.id
    assert row.version == 1

    resolved = resolve_effective(db_session, ctx, key="org.default_timezone", branch_id=branch.id)
    assert resolved["value"] == "Asia/Dubai"
    assert resolved["source"] == SCOPE_BRANCH

    effective = list_effective_authorized(db_session, ctx, branch_id=branch.id)
    assert {r["key"]: r["source"] for r in effective}["org.default_timezone"] == SCOPE_BRANCH

    stored = list_stored_authorized(db_session, ctx, scope=SCOPE_BRANCH, branch_id=branch.id)
    assert [view.key for view in stored] == ["org.default_timezone"]

    config_commands.handle_reset_value(
        db_session,
        ctx,
        key="org.default_timezone",
        scope=SCOPE_BRANCH,
        org_id=iam_org_id,
        branch_id=branch.id,
        expected_version=1,
    )
    resolved_after = resolve_effective(
        db_session, ctx, key="org.default_timezone", branch_id=branch.id
    )
    assert resolved_after["source"] == "default"


@pytest.mark.db
def test_org_scoped_grant_of_branch_capability_does_not_satisfy_branch_scope(
    db_session, iam_kit, iam_org_id
) -> None:
    branch = iam_kit.branch(iam_org_id)
    user = iam_kit.user()
    membership = iam_kit.membership(user, iam_org_id)
    iam_kit.assign_branch(user.id, branch)
    role = iam_kit.role(iam_org_id, codes=(BRANCH_READ, BRANCH_UPDATE))
    # branch_id=None: an organization-scoped grant of the same capability codes.
    iam_kit.grant(membership, role, iam_org_id)

    org_permissions = resolve_permissions(db_session, user.id, iam_org_id)
    assert BRANCH_UPDATE in org_permissions
    ctx = iam_kit.context(user.id, iam_org_id, org_permissions)

    with pytest.raises(AuthorizationDeniedError):
        config_commands.handle_set_value(
            db_session,
            ctx,
            key="org.default_timezone",
            value="Asia/Dubai",
            scope=SCOPE_BRANCH,
            org_id=iam_org_id,
            branch_id=branch.id,
            expected_version=None,
        )
    with pytest.raises(AuthorizationDeniedError):
        resolve_effective(db_session, ctx, key="org.default_timezone", branch_id=branch.id)
    with pytest.raises(AuthorizationDeniedError):
        config_commands.handle_reset_value(
            db_session,
            ctx,
            key="org.default_timezone",
            scope=SCOPE_BRANCH,
            org_id=iam_org_id,
            branch_id=branch.id,
            expected_version=1,
        )


@pytest.mark.db
def test_branch_scope_without_branch_id_and_org_scope_with_branch_id_are_denied(
    db_session, iam_kit, iam_org_id
) -> None:
    branch = iam_kit.branch(iam_org_id)
    user, _membership, _grants = _actor_with_branch_access(iam_kit, iam_org_id, [branch])
    branch_ctx = iam_kit.context(user.id, iam_org_id, frozenset())
    org_ctx = iam_kit.context(user.id, iam_org_id, frozenset({ORG_READ, ORG_UPDATE}))

    with pytest.raises(AuthorizationDeniedError):
        config_commands.handle_set_value(
            db_session,
            branch_ctx,
            key="org.default_timezone",
            value="Asia/Dubai",
            scope=SCOPE_BRANCH,
            org_id=iam_org_id,
            branch_id=None,
            expected_version=None,
        )
    with pytest.raises(AuthorizationDeniedError):
        config_commands.handle_reset_value(
            db_session,
            branch_ctx,
            key="org.default_timezone",
            scope=SCOPE_BRANCH,
            org_id=iam_org_id,
            branch_id=None,
            expected_version=1,
        )
    with pytest.raises(AuthorizationDeniedError):
        resolve_effective(db_session, branch_ctx, key="org.default_timezone", branch_id=None)
    with pytest.raises(AuthorizationDeniedError):
        list_stored_authorized(db_session, branch_ctx, scope=SCOPE_BRANCH, branch_id=None)
    with pytest.raises(AuthorizationDeniedError):
        config_commands.handle_set_value(
            db_session,
            org_ctx,
            key="org.default_timezone",
            value="Asia/Dubai",
            scope=SCOPE_ORGANIZATION,
            org_id=iam_org_id,
            branch_id=branch.id,
            expected_version=None,
        )

    repo = ConfigValueRepository(db_session)
    assert repo.list_for_scope(SCOPE_BRANCH, org_id=iam_org_id, branch_id=branch.id) == []
    assert repo.list_for_scope(SCOPE_ORGANIZATION, org_id=iam_org_id, branch_id=None) == []


@pytest.mark.db
def test_cross_branch_handler_and_query_denied_for_unassigned_branch(
    db_session, iam_kit, iam_org_id
) -> None:
    branch_a = iam_kit.branch(iam_org_id)
    branch_b = iam_kit.branch(iam_org_id)
    user, _membership, _grants = _actor_with_branch_access(iam_kit, iam_org_id, [branch_a])
    ctx = iam_kit.context(user.id, iam_org_id, frozenset())

    row_a = config_commands.handle_set_value(
        db_session,
        ctx,
        key="org.default_timezone",
        value="Asia/Dubai",
        scope=SCOPE_BRANCH,
        org_id=iam_org_id,
        branch_id=branch_a.id,
        expected_version=None,
    )

    with pytest.raises(AuthorizationDeniedError):
        config_commands.handle_set_value(
            db_session,
            ctx,
            key="org.default_timezone",
            value="Asia/Karachi",
            scope=SCOPE_BRANCH,
            org_id=iam_org_id,
            branch_id=branch_b.id,
            expected_version=None,
        )
    db_session.rollback()
    with pytest.raises(AuthorizationDeniedError):
        config_commands.handle_reset_value(
            db_session,
            ctx,
            key="org.default_timezone",
            scope=SCOPE_BRANCH,
            org_id=iam_org_id,
            branch_id=branch_b.id,
            expected_version=1,
        )
    db_session.rollback()
    with pytest.raises(AuthorizationDeniedError):
        resolve_effective(db_session, ctx, key="org.default_timezone", branch_id=branch_b.id)
    with pytest.raises(AuthorizationDeniedError):
        list_effective_authorized(db_session, ctx, branch_id=branch_b.id)
    with pytest.raises(AuthorizationDeniedError):
        list_stored_authorized(db_session, ctx, scope=SCOPE_BRANCH, branch_id=branch_b.id)

    repo = ConfigValueRepository(db_session)
    assert repo.list_for_scope(SCOPE_BRANCH, org_id=iam_org_id, branch_id=branch_b.id) == []
    rows_a = repo.list_for_scope(SCOPE_BRANCH, org_id=iam_org_id, branch_id=branch_a.id)
    assert [r.id for r in rows_a] == [row_a.id]


@pytest.mark.db
def test_assigned_branch_without_branch_grant_is_denied(db_session, iam_kit, iam_org_id) -> None:
    branch_a = iam_kit.branch(iam_org_id)
    branch_b = iam_kit.branch(iam_org_id)
    user = iam_kit.user()
    membership = iam_kit.membership(user, iam_org_id)
    iam_kit.assign_branch(user.id, branch_a)
    iam_kit.assign_branch(user.id, branch_b)
    role = iam_kit.role(iam_org_id, codes=(BRANCH_READ, BRANCH_UPDATE))
    iam_kit.grant(membership, role, iam_org_id, branch_id=branch_a.id)
    ctx = iam_kit.context(user.id, iam_org_id, frozenset())

    config_commands.handle_set_value(
        db_session,
        ctx,
        key="org.default_timezone",
        value="Asia/Dubai",
        scope=SCOPE_BRANCH,
        org_id=iam_org_id,
        branch_id=branch_a.id,
        expected_version=None,
    )
    with pytest.raises(AuthorizationDeniedError):
        config_commands.handle_set_value(
            db_session,
            ctx,
            key="org.default_timezone",
            value="Asia/Karachi",
            scope=SCOPE_BRANCH,
            org_id=iam_org_id,
            branch_id=branch_b.id,
            expected_version=None,
        )
    db_session.rollback()
    with pytest.raises(AuthorizationDeniedError):
        resolve_effective(db_session, ctx, key="org.default_timezone", branch_id=branch_b.id)


@pytest.mark.db
def test_revoked_assignment_and_grant_deny_next_handler_call(
    db_session, iam_kit, iam_org_id
) -> None:
    branch = iam_kit.branch(iam_org_id)
    user, membership, grants = _actor_with_branch_access(iam_kit, iam_org_id, [branch])
    ctx = iam_kit.context(user.id, iam_org_id, frozenset())

    config_commands.handle_set_value(
        db_session,
        ctx,
        key="org.default_timezone",
        value="Asia/Dubai",
        scope=SCOPE_BRANCH,
        org_id=iam_org_id,
        branch_id=branch.id,
        expected_version=None,
    )
    grant = grants[0]

    # Revoke the branch grant: the next call must deny immediately (no caching).
    grant.revoked_at = datetime.now(UTC)
    db_session.commit()
    with pytest.raises(AuthorizationDeniedError):
        resolve_effective(db_session, ctx, key="org.default_timezone", branch_id=branch.id)
    with pytest.raises(AuthorizationDeniedError):
        config_commands.handle_reset_value(
            db_session,
            ctx,
            key="org.default_timezone",
            scope=SCOPE_BRANCH,
            org_id=iam_org_id,
            branch_id=branch.id,
            expected_version=1,
        )

    # Restoring the grant cannot bypass a revoked assignment.
    grant.revoked_at = None
    UserBranchAssignmentRepository(db_session).revoke(
        user.id, iam_org_id, branch.id, datetime.now(UTC)
    )
    db_session.commit()
    with pytest.raises(AuthorizationDeniedError):
        config_commands.handle_set_value(
            db_session,
            ctx,
            key="org.default_timezone",
            value="Asia/Karachi",
            scope=SCOPE_BRANCH,
            org_id=iam_org_id,
            branch_id=branch.id,
            expected_version=1,
        )

    membership.is_active = False
    db_session.commit()
    with pytest.raises(MembershipRequiredError):
        resolve_effective(db_session, ctx, key="org.default_timezone", branch_id=branch.id)


@pytest.mark.db
def test_repository_branch_queries_require_exact_org_and_branch(
    db_session, iam_kit, iam_org_id
) -> None:
    branch_a = iam_kit.branch(iam_org_id)
    branch_b = iam_kit.branch(iam_org_id)
    user, _membership, _grants = _actor_with_branch_access(
        iam_kit, iam_org_id, [branch_a, branch_b]
    )
    ctx = iam_kit.context(user.id, iam_org_id, frozenset())

    config_commands.handle_set_value(
        db_session,
        ctx,
        key="org.default_timezone",
        value="Asia/Dubai",
        scope=SCOPE_BRANCH,
        org_id=iam_org_id,
        branch_id=branch_a.id,
        expected_version=None,
    )
    config_commands.handle_set_value(
        db_session,
        ctx,
        key="org.default_timezone",
        value="Asia/Karachi",
        scope=SCOPE_BRANCH,
        org_id=iam_org_id,
        branch_id=branch_b.id,
        expected_version=None,
    )

    repo = ConfigValueRepository(db_session)
    row_a = repo.get("org.default_timezone", SCOPE_BRANCH, iam_org_id, branch_a.id)
    row_b = repo.get("org.default_timezone", SCOPE_BRANCH, iam_org_id, branch_b.id)
    assert row_a is not None and row_a.value == "Asia/Dubai"
    assert row_b is not None and row_b.value == "Asia/Karachi"

    locked_a = repo.get_for_update("org.default_timezone", SCOPE_BRANCH, iam_org_id, branch_a.id)
    assert locked_a is not None and locked_a.id == row_a.id

    # Malformed scope shapes return nothing and never widen to branch rows.
    assert repo.get("org.default_timezone", SCOPE_BRANCH, iam_org_id, None) is None
    assert repo.get_for_update("org.default_timezone", SCOPE_BRANCH, iam_org_id, None) is None
    assert repo.list_for_scope(SCOPE_BRANCH, org_id=iam_org_id, branch_id=None) == []
    assert repo.list_for_scope(SCOPE_ORGANIZATION, org_id=iam_org_id, branch_id=branch_a.id) == []

    # Another organization's query with the same branch UUID sees nothing.
    other_org_id = uuid.uuid4()
    assert repo.get("org.default_timezone", SCOPE_BRANCH, other_org_id, branch_a.id) is None
    assert repo.list_for_scope(SCOPE_BRANCH, org_id=other_org_id, branch_id=branch_a.id) == []

    assert [
        r.id for r in repo.list_for_scope(SCOPE_BRANCH, org_id=iam_org_id, branch_id=branch_a.id)
    ] == [row_a.id]
    assert [
        r.id for r in repo.list_for_scope(SCOPE_BRANCH, org_id=iam_org_id, branch_id=branch_b.id)
    ] == [row_b.id]
