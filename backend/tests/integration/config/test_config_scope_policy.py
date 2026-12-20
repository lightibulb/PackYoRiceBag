# Batch F: scope authorization, real validators, branch identifiers, and the three
# previously untested paths (P15-06). Real PostgreSQL. Marker db.
from __future__ import annotations

import uuid

import pytest
from sqlalchemy import Engine

from pyrb.modules.config.application import permissions as perms
from pyrb.modules.config.application.branch_scope import (
    ConfigBranchInactiveError,
    ConfigBranchNotFoundError,
)
from pyrb.modules.config.application.commands import settings as config_commands
from pyrb.modules.config.application.queries import (
    list_effective_authorized,
    list_stored_authorized,
    resolve_effective,
)
from pyrb.modules.config.application.registry import (
    SCOPE_BRANCH,
    SCOPE_ORGANIZATION,
    SCOPE_SYSTEM,
    ConfigInvalidValueError,
)
from pyrb.modules.config.application.resolver import resolve
from pyrb.modules.config.infrastructure.models import SettingValue
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.domain.authorization import PlatformContext
from pyrb.modules.iam.domain.errors import (
    AuthorizationDeniedError,
    PlatformAuthorityRequiredError,
)
from pyrb.modules.org.infrastructure.models import Branch, Organization
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

ORG_ONLY = frozenset({perms.ORG_CONFIG_READ, perms.ORG_CONFIG_UPDATE})
BRANCH_ONLY = frozenset({perms.BRANCH_CONFIG_READ, perms.BRANCH_CONFIG_UPDATE})
BOTH = ORG_ONLY | BRANCH_ONLY


def _actor(session) -> uuid.UUID:
    from pyrb.modules.iam.application.auth_service import hash_password
    from pyrb.modules.iam.infrastructure.models import User

    user = User(
        id=uuid7(),
        login_identity=f"cfg-{uuid7()}@example.com",
        password_hash=hash_password("cfg-password"),
        display_name="Config Actor",
        is_active=True,
    )
    session.add(user)
    session.commit()
    return user.id


def _seed(session):
    org = Organization(id=uuid7(), code=f"c-{uuid7()}", name="C", status="active")
    session.add(org)
    session.flush()
    branch = Branch(
        id=uuid7(),
        organization_id=org.id,
        code=f"b-{uuid7()}",
        name="B",
        status="active",
    )
    session.add(branch)
    session.commit()
    return org, branch, _actor(session)


def _ctx(actor, org_id, codes):
    return AuthorizationContext(user_id=actor, org_id=org_id, permissions=codes)


def _grant_branch_permissions(session, user_id, org_id, branch_id, codes) -> None:
    """Real membership + assignment + branch-scoped grant (D12 B3)."""
    from pyrb.modules.iam.infrastructure.authorization_repositories import PermissionRepository
    from pyrb.modules.iam.infrastructure.models import (
        Grant,
        Membership,
        Role,
        RolePermission,
        UserBranchAssignment,
    )

    membership = Membership(id=uuid7(), user_id=user_id, org_id=org_id, is_active=True)
    assignment = UserBranchAssignment(
        id=uuid7(), user_id=user_id, branch_id=branch_id, org_id=org_id, is_active=True
    )
    role = Role(
        id=uuid7(),
        org_id=org_id,
        name=f"cfg-branch-{uuid7()}",
        description="branch config role",
        is_system=False,
        is_active=True,
    )
    session.add_all([membership, assignment, role])
    session.flush()
    for permission in PermissionRepository(session).by_codes(frozenset(codes)):
        session.add(RolePermission(id=uuid7(), role_id=role.id, permission_id=permission.id))
    session.add(
        Grant(
            id=uuid7(),
            org_id=org_id,
            membership_id=membership.id,
            role_id=role.id,
            granted_by_id=None,
            branch_id=branch_id,
        )
    )
    session.commit()


@pytest.mark.db
def test_branch_write_needs_only_branch_capability(db_engine: Engine) -> None:
    """F1/B3: a verified branch-scoped update grant works without org permissions."""
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org, branch, actor = _seed(session)
        _grant_branch_permissions(session, actor, org.id, branch.id, {perms.BRANCH_CONFIG_UPDATE})
        row = config_commands.handle_set_value(
            session,
            _ctx(actor, org.id, frozenset()),
            key="org.default_timezone",
            value="Asia/Dubai",
            scope=SCOPE_BRANCH,
            org_id=org.id,
            branch_id=branch.id,
            expected_version=None,
        )
        assert row.version == 1
        assert row.organization_id == org.id
        assert row.branch_id == branch.id
    finally:
        session.close()


@pytest.mark.db
def test_org_capability_does_not_confer_branch_capability(db_engine: Engine) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org, branch, actor = _seed(session)
        # Active membership and branch assignment, but no branch-scoped grant.
        _grant_branch_permissions(session, actor, org.id, branch.id, set())
        with pytest.raises(AuthorizationDeniedError):
            config_commands.handle_set_value(
                session,
                _ctx(actor, org.id, ORG_ONLY),
                key="org.default_timezone",
                value="Asia/Dubai",
                scope=SCOPE_BRANCH,
                org_id=org.id,
                branch_id=branch.id,
                expected_version=None,
            )
    finally:
        session.close()


@pytest.mark.db
def test_branch_read_capability_is_enforced(db_engine: Engine) -> None:
    """F2/B3: branch read requires a verified branch-scoped read grant."""
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org, branch, actor = _seed(session)
        _grant_branch_permissions(session, actor, org.id, branch.id, set())
        with pytest.raises(AuthorizationDeniedError):
            resolve_effective(
                session,
                _ctx(actor, org.id, ORG_ONLY),
                key="org.default_timezone",
                branch_id=branch.id,
            )
        reader = _actor(session)
        _grant_branch_permissions(session, reader, org.id, branch.id, {perms.BRANCH_CONFIG_READ})
        row = resolve_effective(
            session,
            _ctx(reader, org.id, frozenset()),
            key="org.default_timezone",
            branch_id=branch.id,
        )
        assert row["key"] == "org.default_timezone"
    finally:
        session.close()


@pytest.mark.db
def test_invalid_timezone_and_locale_are_rejected(db_engine: Engine) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org, _branch, actor = _seed(session)
        ctx = _ctx(actor, org.id, BOTH)
        for key, bad in (
            ("org.default_timezone", "Mars/Olympus"),
            ("org.locale", "not a locale"),
        ):
            with pytest.raises(ConfigInvalidValueError):
                config_commands.handle_set_value(
                    session,
                    ctx,
                    key=key,
                    value=bad,
                    scope=SCOPE_ORGANIZATION,
                    org_id=org.id,
                    branch_id=None,
                    expected_version=None,
                )
            session.rollback()
    finally:
        session.close()


@pytest.mark.db
def test_foreign_and_unknown_branch_do_not_widen_scope(db_engine: Engine) -> None:
    """F4: an invalid identifier must not fall back to org/system/default."""
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org, branch, actor = _seed(session)
        _grant_branch_permissions(session, actor, org.id, branch.id, {perms.BRANCH_CONFIG_UPDATE})
        other = Organization(id=uuid7(), code=f"o-{uuid7()}", name="O", status="active")
        session.add(other)
        session.flush()
        foreign = Branch(
            id=uuid7(),
            organization_id=other.id,
            code=f"fb-{uuid7()}",
            name="FB",
            status="active",
        )
        session.add(foreign)
        session.commit()

        for bad_id in (foreign.id, uuid7()):
            with pytest.raises(ConfigBranchNotFoundError):
                resolve(
                    session,
                    key="org.default_timezone",
                    org_id=org.id,
                    branch_id=bad_id,
                )
            # With B3 the branch grant/assignment lookup fails closed first.
            with pytest.raises(AuthorizationDeniedError):
                config_commands.handle_set_value(
                    session,
                    _ctx(actor, org.id, frozenset()),
                    key="org.default_timezone",
                    value="Asia/Dubai",
                    scope=SCOPE_BRANCH,
                    org_id=org.id,
                    branch_id=bad_id,
                    expected_version=None,
                )
            session.rollback()
    finally:
        session.close()


@pytest.mark.db
def test_inactive_branch_rejects_writes_but_stays_readable(db_engine: Engine) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org, branch, actor = _seed(session)
        branch.status = "inactive"
        session.commit()
        _grant_branch_permissions(
            session,
            actor,
            org.id,
            branch.id,
            {perms.BRANCH_CONFIG_READ, perms.BRANCH_CONFIG_UPDATE},
        )

        with pytest.raises(ConfigBranchInactiveError):
            config_commands.handle_set_value(
                session,
                _ctx(actor, org.id, frozenset()),
                key="org.default_timezone",
                value="Asia/Dubai",
                scope=SCOPE_BRANCH,
                org_id=org.id,
                branch_id=branch.id,
                expected_version=None,
            )
        session.rollback()

        row = resolve_effective(
            session,
            _ctx(actor, org.id, frozenset()),
            key="org.default_timezone",
            branch_id=branch.id,
        )
        assert row["source"] == "default"
    finally:
        session.close()


@pytest.mark.db
def test_system_scope_command_writes_and_versions(db_engine: Engine) -> None:
    """P15-06: handle_set_system_value had no regression test."""
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        actor = _actor(session)
        platform = PlatformContext(
            user_id=actor,
            permissions=frozenset({perms.PLATFORM_SYSTEM_CONFIG_UPDATE}),
        )
        created = config_commands.handle_set_system_value(
            session,
            platform,
            key="org.default_timezone",
            value="Asia/Karachi",
            expected_version=None,
        )
        assert created.version == 1
        updated = config_commands.handle_set_system_value(
            session,
            platform,
            key="org.default_timezone",
            value="Asia/Dubai",
            expected_version=1,
        )
        assert updated.version == 2

        weak = PlatformContext(user_id=actor, permissions=frozenset())
        with pytest.raises(PlatformAuthorityRequiredError):
            config_commands.handle_set_system_value(
                session,
                weak,
                key="org.default_timezone",
                value="UTC",
                expected_version=2,
            )
        session.rollback()
    finally:
        session.close()


@pytest.mark.db
def test_effective_listing_omits_unset_and_is_authorized(db_engine: Engine) -> None:
    """P15-06: the effective-catalogue path had no regression test."""
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org, branch, actor = _seed(session)
        _grant_branch_permissions(session, actor, org.id, branch.id, {perms.BRANCH_CONFIG_READ})
        rows = list_effective_authorized(
            session, _ctx(actor, org.id, frozenset()), branch_id=branch.id
        )
        keys = {r["key"] for r in rows}
        assert "org.default_timezone" in keys
        assert "org.default_currency" not in keys

        with pytest.raises(AuthorizationDeniedError):
            list_effective_authorized(session, _ctx(actor, org.id, frozenset()), branch_id=None)
        with pytest.raises(AuthorizationDeniedError):
            list_stored_authorized(
                session,
                _ctx(actor, org.id, BRANCH_ONLY),
                scope=SCOPE_ORGANIZATION,
                branch_id=None,
            )
    finally:
        session.close()


@pytest.mark.db
def test_branch_fk_violation_has_its_own_error(db_engine: Engine) -> None:
    """P15-06: composite-FK translation must not be a version conflict."""
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org, _branch, actor = _seed(session)
        other = Organization(id=uuid7(), code=f"o-{uuid7()}", name="O", status="active")
        session.add(other)
        session.flush()
        foreign = Branch(
            id=uuid7(),
            organization_id=other.id,
            code=f"fb-{uuid7()}",
            name="FB",
            status="active",
        )
        session.add(foreign)
        session.commit()

        bad = SettingValue(
            id=uuid7(),
            key="org.default_timezone",
            scope=SCOPE_BRANCH,
            organization_id=org.id,
            branch_id=foreign.id,
            value="UTC",
            version=1,
            updated_by_id=actor,
        )
        session.add(bad)
        from sqlalchemy.exc import IntegrityError

        with pytest.raises(IntegrityError) as caught:
            session.commit()
        session.rollback()
        constraint = getattr(getattr(caught.value.orig, "diag", None), "constraint_name", "")
        assert constraint == "fk_config_setting_value_branch_org"
    finally:
        session.close()


@pytest.mark.db
def test_scope_system_is_rejected_on_org_command(db_engine: Engine) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org, _branch, actor = _seed(session)
        with pytest.raises(config_commands.ConfigScopeNotAllowedError):
            config_commands.handle_set_value(
                session,
                _ctx(actor, org.id, BOTH),
                key="org.default_timezone",
                value="UTC",
                scope=SCOPE_SYSTEM,
                org_id=org.id,
                branch_id=None,
                expected_version=None,
            )
    finally:
        session.close()
