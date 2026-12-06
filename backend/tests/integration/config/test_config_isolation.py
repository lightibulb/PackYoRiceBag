# P1.5 configuration tenant isolation. Real PostgreSQL. Marker db.
from __future__ import annotations

import pytest
from sqlalchemy import Engine

from pyrb.modules.config.application import permissions as perms
from pyrb.modules.config.application.commands import settings as config_commands
from pyrb.modules.config.application.registry import SCOPE_ORGANIZATION
from pyrb.modules.config.application.resolver import resolve
from pyrb.modules.config.infrastructure.models import SettingValue
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

ALL = frozenset({perms.ORG_CONFIG_READ, perms.ORG_CONFIG_UPDATE})


def _seed_org(session, code: str) -> Organization:
    org = Organization(id=uuid7(), code=code, name=code, status="active")
    session.add(org)
    session.commit()
    return org


@pytest.mark.db
def test_org_a_cannot_resolve_org_b_value(db_engine: Engine) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org_a = _seed_org(session, f"A-{uuid7()}")
        org_b = _seed_org(session, f"B-{uuid7()}")

        ctx_b = AuthorizationContext(user_id=uuid7(), org_id=org_b.id, permissions=ALL)
        config_commands.handle_set_value(
            session,
            ctx_b,
            key="org.default_timezone",
            value="Asia/Dubai",
            scope=SCOPE_ORGANIZATION,
            org_id=org_b.id,
            branch_id=None,
            expected_version=None,
        )

        resolved_a = resolve(session, key="org.default_timezone", org_id=org_a.id)
        assert resolved_a.source == "default"
        assert resolved_a.value == "UTC"

        resolved_b = resolve(session, key="org.default_timezone", org_id=org_b.id)
        assert resolved_b.source == SCOPE_ORGANIZATION
        assert resolved_b.value == "Asia/Dubai"
    finally:
        session.close()


@pytest.mark.db
def test_org_a_cannot_set_value_under_org_b(db_engine: Engine) -> None:
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org_a = _seed_org(session, f"A2-{uuid7()}")
        org_b = _seed_org(session, f"B2-{uuid7()}")

        ctx_a = AuthorizationContext(user_id=uuid7(), org_id=org_a.id, permissions=ALL)
        config_commands.handle_set_value(
            session,
            ctx_a,
            key="org.locale",
            value="fr-FR",
            scope=SCOPE_ORGANIZATION,
            org_id=org_b.id,
            branch_id=None,
            expected_version=None,
        )

        rows = (
            session.query(SettingValue)
            .filter(
                SettingValue.key == "org.locale",
                SettingValue.organization_id == org_b.id,
            )
            .all()
        )
        assert rows == []

        rows_a = (
            session.query(SettingValue)
            .filter(
                SettingValue.key == "org.locale",
                SettingValue.organization_id == org_a.id,
            )
            .all()
        )
        assert len(rows_a) == 1
    finally:
        session.close()


@pytest.mark.db
def test_branch_value_cannot_reference_foreign_branch(db_engine: Engine) -> None:
    """Composite FK ensures a branch in org_b can't be referenced by a value in org_a."""
    from sqlalchemy.exc import IntegrityError

    from pyrb.modules.org.infrastructure.models import Branch

    factory = create_session_factory(db_engine)
    session = factory()
    try:
        org_a = _seed_org(session, f"BA-{uuid7()}")
        org_b = _seed_org(session, f"BB-{uuid7()}")
        branch_b = Branch(
            id=uuid7(),
            organization_id=org_b.id,
            code=f"X-{uuid7()}",
            name="Foreign",
            status="active",
        )
        session.add(branch_b)
        session.commit()

        bad = SettingValue(
            id=uuid7(),
            key="org.default_timezone",
            scope="branch",
            organization_id=org_a.id,
            branch_id=branch_b.id,
            value="Etc/UTC",
            version=1,
        )
        session.add(bad)
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()
    finally:
        session.close()
