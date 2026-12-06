# P1.5 configuration lifecycle integration tests. Real PostgreSQL. Marker db.
from __future__ import annotations

import uuid

import pytest
from sqlalchemy import Engine

from pyrb.modules.config.application import permissions as perms
from pyrb.modules.config.application.commands import settings as config_commands
from pyrb.modules.config.application.registry import (
    SCOPE_BRANCH,
    SCOPE_ORGANIZATION,
    ConfigInvalidValueError,
)
from pyrb.modules.config.application.resolver import resolve
from pyrb.modules.config.infrastructure.models import SettingValue
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.domain.errors import AuthorizationDeniedError
from pyrb.modules.org.infrastructure.models import Branch, Organization
from pyrb.platform.audit.catalogue import CATEGORY_SYSTEM_CONFIG
from pyrb.platform.audit.models import AuditEvent
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

ALL_ORG_PERMS = frozenset(
    {
        perms.ORG_CONFIG_READ,
        perms.ORG_CONFIG_UPDATE,
        perms.BRANCH_CONFIG_UPDATE,
        perms.BRANCH_CONFIG_READ,
    }
)


def _seed_org(session) -> tuple[Organization, Branch]:
    org = Organization(id=uuid7(), code=f"cfg-{uuid7()}", name="Config Org", status="active")
    session.add(org)
    session.flush()
    branch = Branch(
        id=uuid7(), organization_id=org.id, code=f"BR-{uuid7()}", name="Main", status="active"
    )
    session.add(branch)
    session.commit()
    return org, branch


def _actor(session) -> uuid.UUID:
    """Create a real iam.user row: setting_value.updated_by_id has a FK to it."""
    from pyrb.modules.iam.application.auth_service import hash_password
    from pyrb.modules.iam.infrastructure.models import User

    user = User(
        id=uuid7(),
        login_identity=f"actor-{uuid7()}@example.com",
        password_hash=hash_password("actor-password"),
        display_name="Actor",
        is_active=True,
    )
    session.add(user)
    session.commit()
    return user.id


def _ctx(session, org_id, codes=ALL_ORG_PERMS) -> AuthorizationContext:
    return AuthorizationContext(user_id=_actor(session), org_id=org_id, permissions=codes)


@pytest.mark.db
def test_set_then_resolve_org_value(db_engine: Engine) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org, _ = _seed_org(session)
        ctx = _ctx(session, org.id)
        row = config_commands.handle_set_value(
            session,
            ctx,
            key="org.default_timezone",
            value="Asia/Karachi",
            scope=SCOPE_ORGANIZATION,
            org_id=org.id,
            branch_id=None,
            expected_version=None,
            reason="local time",
        )
        assert row.version == 1

        resolved = resolve(session, key="org.default_timezone", org_id=org.id)
        assert resolved.value == "Asia/Karachi"
        assert resolved.source == SCOPE_ORGANIZATION
        assert resolved.version == 1
    finally:
        session.close()


@pytest.mark.db
def test_update_increments_version_and_requires_expected_version(db_engine: Engine) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org, _ = _seed_org(session)
        ctx = _ctx(session, org.id)
        config_commands.handle_set_value(
            session,
            ctx,
            key="org.locale",
            value="ur-PK",
            scope=SCOPE_ORGANIZATION,
            org_id=org.id,
            branch_id=None,
            expected_version=None,
        )

        with pytest.raises(config_commands.ConfigVersionConflictError):
            config_commands.handle_set_value(
                session,
                ctx,
                key="org.locale",
                value="en-GB",
                scope=SCOPE_ORGANIZATION,
                org_id=org.id,
                branch_id=None,
                expected_version=99,
            )

        updated = config_commands.handle_set_value(
            session,
            ctx,
            key="org.locale",
            value="en-GB",
            scope=SCOPE_ORGANIZATION,
            org_id=org.id,
            branch_id=None,
            expected_version=1,
        )
        assert updated.version == 2
    finally:
        session.close()


@pytest.mark.db
def test_invalid_value_is_rejected_before_write(db_engine: Engine) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org, _ = _seed_org(session)
        ctx = _ctx(session, org.id)

        with pytest.raises(ConfigInvalidValueError):
            config_commands.handle_set_value(
                session,
                ctx,
                key="org.default_currency",
                value="XXX",
                scope=SCOPE_ORGANIZATION,
                org_id=org.id,
                branch_id=None,
                expected_version=None,
            )

        rows = (
            session.query(SettingValue)
            .filter(
                SettingValue.key == "org.default_currency",
                SettingValue.organization_id == org.id,
            )
            .all()
        )
        assert rows == []
    finally:
        session.close()


@pytest.mark.db
def test_branch_override_rejected_when_key_disallows_branch(db_engine: Engine) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org, branch = _seed_org(session)
        ctx = _ctx(session, org.id)

        with pytest.raises(config_commands.ConfigScopeNotAllowedError):
            config_commands.handle_set_value(
                session,
                ctx,
                key="org.locale",
                value="fr-FR",
                scope=SCOPE_BRANCH,
                org_id=org.id,
                branch_id=branch.id,
                expected_version=None,
            )
    finally:
        session.close()


@pytest.mark.db
def test_missing_permission_is_rejected(db_engine: Engine) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org, _ = _seed_org(session)
        reader = _ctx(session, org.id, frozenset({perms.ORG_CONFIG_READ}))

        with pytest.raises(AuthorizationDeniedError):
            config_commands.handle_set_value(
                session,
                reader,
                key="org.locale",
                value="en-GB",
                scope=SCOPE_ORGANIZATION,
                org_id=org.id,
                branch_id=None,
                expected_version=None,
            )
    finally:
        session.close()


@pytest.mark.db
def test_reset_removes_override_and_restores_default(db_engine: Engine) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org, _ = _seed_org(session)
        ctx = _ctx(session, org.id)
        config_commands.handle_set_value(
            session,
            ctx,
            key="org.default_timezone",
            value="Asia/Karachi",
            scope=SCOPE_ORGANIZATION,
            org_id=org.id,
            branch_id=None,
            expected_version=None,
        )
        config_commands.handle_reset_value(
            session,
            ctx,
            key="org.default_timezone",
            scope=SCOPE_ORGANIZATION,
            org_id=org.id,
            branch_id=None,
            expected_version=1,
        )
        resolved = resolve(session, key="org.default_timezone", org_id=org.id)
        assert resolved.value == "UTC"
        assert resolved.source == "default"
    finally:
        session.close()


@pytest.mark.db
def test_successful_update_emits_audit_event(db_engine: Engine) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org, _ = _seed_org(session)
        ctx = _ctx(session, org.id)
        config_commands.handle_set_value(
            session,
            ctx,
            key="org.locale",
            value="en-GB",
            scope=SCOPE_ORGANIZATION,
            org_id=org.id,
            branch_id=None,
            expected_version=None,
        )
        events = (
            session.query(AuditEvent)
            .filter(
                AuditEvent.org_id == org.id,
                AuditEvent.action == config_commands.ACTION_UPDATED,
                AuditEvent.category == CATEGORY_SYSTEM_CONFIG,
            )
            .all()
        )
        assert len(events) == 1
        assert events[0].metadata_["setting_key"] == "org.locale"
        assert events[0].metadata_["new_value"] == "en-GB"
    finally:
        session.close()
