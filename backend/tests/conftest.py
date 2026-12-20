# Shared pytest fixtures and marker auto-assignment.
# DB-marked tests require real PostgreSQL via PYRB_TEST_DATABASE__URL.
# They fail loudly, never silently skip, per P0.4 anti-green-washing.

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from pyrb.config import (
    AppSettings,
    DatabaseSettings,
    LoggingSettings,
    SecuritySettings,
    ServerSettings,
    Settings,
    get_settings,
)

TEST_DB_ENV = "PYRB_TEST_DATABASE__URL"
DEFAULT_TEST_DB_URL = "postgresql+psycopg://pyrb:pyrb@127.0.0.1:5432/pyrb_test"


@pytest.fixture(autouse=True)
def _clear_settings_cache() -> Iterator[None]:
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _base_settings(database_url: str) -> Settings:
    return Settings(
        _env_file=None,
        app=AppSettings(environment="test", debug=False, docs_enabled=True),
        server=ServerSettings(),
        logging=LoggingSettings(level="WARNING", format="json"),
        security=SecuritySettings(),
        database=DatabaseSettings(url=database_url),
    )


@pytest.fixture
def settings() -> Settings:
    return _base_settings(DEFAULT_TEST_DB_URL)


@pytest.fixture(scope="session")
def pg_url() -> str:
    url = os.environ.get(TEST_DB_ENV)
    if not url:
        pytest.fail(
            "PostgreSQL is required for db-marked tests. "
            f"Set {TEST_DB_ENV} or run the no-DB subset: pytest -m 'not db'. "
            "See docs/guides/getting-started.md.",
            pytrace=False,
        )
    return url


@pytest.fixture
def db_settings(pg_url: str) -> Settings:
    return _base_settings(pg_url)


@pytest.fixture
def db_engine(db_settings: Settings) -> Iterator[Engine]:
    from pyrb.platform.db import create_database_engine

    engine = create_database_engine(db_settings.database)
    yield engine
    engine.dispose()


PRIVILEGED_DB_ENV = "PYRB_PRIVILEGED_DATABASE__URL"


@pytest.fixture
def privileged_pg_url() -> str:
    """Owner/superuser connection, used ONLY by tests that must CREATE ROLE.

    Batch J2 runs the suite under a least-privilege role. The privilege probe
    cannot create roles under that role, so it is given a separate owner
    connection instead of being skipped or silently weakened.
    """
    url = os.environ.get(PRIVILEGED_DB_ENV)
    if not url:
        pytest.fail(
            "Privilege-proof tests require an owner connection. "
            f"Set {PRIVILEGED_DB_ENV} to the migration/owner URL.",
            pytrace=False,
        )
    return url


@pytest.fixture
def privileged_engine(privileged_pg_url: str) -> Iterator[Engine]:
    from pyrb.platform.db import create_database_engine

    engine = create_database_engine(DatabaseSettings(url=privileged_pg_url))
    yield engine
    engine.dispose()


@pytest.fixture
def db_session(db_engine: Engine) -> Iterator[Session]:
    from pyrb.platform.db import create_session_factory

    factory = create_session_factory(db_engine)
    session = factory()
    yield session
    session.close()


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    for item in items:
        path = str(item.fspath)
        if "/unit/" in path:
            item.add_marker("unit")
        elif "/integration/" in path:
            item.add_marker("integration")
        elif "/architecture/" in path:
            item.add_marker("architecture")


class IamKit:
    """Builder helpers for IAM integration tests. Each call commits its own rows."""

    def __init__(self, session) -> None:
        self.session = session

    def user(self, *, active: bool = True):
        from pyrb.modules.iam.application.auth_service import hash_password
        from pyrb.modules.iam.infrastructure.models import User
        from pyrb.platform.ids import uuid7

        user = User(
            id=uuid7(),
            login_identity=f"u-{uuid7()}@example.com",
            password_hash=hash_password("correct-horse-battery"),
            display_name="Test User",
            is_active=active,
        )
        self.session.add(user)
        self.session.commit()
        return user

    def membership(self, user, org_id, *, active: bool = True):
        from pyrb.modules.iam.infrastructure.models import Membership
        from pyrb.platform.ids import uuid7

        membership = Membership(id=uuid7(), user_id=user.id, org_id=org_id, is_active=active)
        self.session.add(membership)
        self.session.commit()
        return membership

    def role(self, org_id=None, *, system: bool = False, active: bool = True, codes=()):
        from pyrb.modules.iam.infrastructure.authorization_repositories import (
            PermissionRepository,
        )
        from pyrb.modules.iam.infrastructure.models import Role, RolePermission
        from pyrb.platform.ids import uuid7

        role = Role(
            id=uuid7(),
            org_id=None if system else org_id,
            name=f"r-{uuid7()}",
            description="test role",
            is_system=system,
            is_active=active,
        )
        self.session.add(role)
        self.session.flush()
        for permission in PermissionRepository(self.session).by_codes(frozenset(codes)):
            self.session.add(
                RolePermission(id=uuid7(), role_id=role.id, permission_id=permission.id)
            )
        self.session.commit()
        return role

    def grant(self, membership, role, org_id, *, branch_id=None):
        from pyrb.modules.iam.infrastructure.models import Grant
        from pyrb.platform.ids import uuid7

        grant = Grant(
            id=uuid7(),
            org_id=org_id,
            membership_id=membership.id,
            role_id=role.id,
            granted_by_id=None,
            branch_id=branch_id,
        )
        self.session.add(grant)
        self.session.commit()
        return grant

    def branch(self, org_id, *, status: str = "active"):
        from pyrb.modules.org.infrastructure.models import Branch
        from pyrb.platform.ids import uuid7

        branch = Branch(
            id=uuid7(),
            organization_id=org_id,
            code=f"b-{uuid7()}",
            name="Test Branch",
            status=status,
        )
        self.session.add(branch)
        self.session.commit()
        return branch

    def org(self, *, status: str = "active"):
        from pyrb.modules.org.infrastructure.models import Organization
        from pyrb.platform.ids import uuid7

        org = Organization(
            id=uuid7(),
            code=f"o-{uuid7()}",
            name="Test Organization",
            status=status,
        )
        self.session.add(org)
        self.session.commit()
        return org

    def assign_branch(self, user_id, branch, *, granted_by=None, revoked_at=None):
        from pyrb.modules.iam.infrastructure.models import UserBranchAssignment
        from pyrb.platform.ids import uuid7

        assignment = UserBranchAssignment(
            id=uuid7(),
            user_id=user_id,
            branch_id=branch.id,
            org_id=branch.organization_id,
            is_active=True,
            granted_by_id=granted_by,
            revoked_at=revoked_at,
        )
        self.session.add(assignment)
        self.session.commit()
        return assignment

    def context(self, user_id, org_id, codes):
        from pyrb.modules.iam.domain.authorization import AuthorizationContext

        return AuthorizationContext(user_id=user_id, org_id=org_id, permissions=frozenset(codes))


@pytest.fixture
def iam_org_id(db_session):
    from pyrb.modules.org.infrastructure.models import Organization
    from pyrb.platform.ids import uuid7

    org = Organization(
        id=uuid7(),
        code=f"test-{uuid7()}",
        name="Test Organization",
        status="active",
    )
    db_session.add(org)
    db_session.flush()
    return org.id


@pytest.fixture
def iam_kit(db_session) -> IamKit:
    return IamKit(db_session)
