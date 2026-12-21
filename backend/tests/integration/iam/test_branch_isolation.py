"""D12 B5: cross-branch isolation across HTTP, handlers, and nested resources.

Real PostgreSQL. Marker db. Covers privilege escalation, nested resources, and
direct application-handler invocation without going through the API. Concurrent
isolation/revocation proofs live in tests/concurrency/test_branch_isolation_concurrency.py.
"""

from __future__ import annotations

import uuid
from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from pyrb.config import Settings
from pyrb.main import create_app
from pyrb.modules.config.application import permissions as config_perms
from pyrb.modules.config.application.commands import settings as config_commands
from pyrb.modules.config.application.queries import (
    list_effective_authorized,
    list_stored_authorized,
    resolve_effective,
)
from pyrb.modules.config.application.registry import SCOPE_BRANCH, SCOPE_ORGANIZATION
from pyrb.modules.config.infrastructure.models import SettingValue
from pyrb.modules.config.infrastructure.repositories import ConfigValueRepository
from pyrb.modules.iam.application import permissions as iam_perms
from pyrb.modules.iam.application.authorization import resolve_permissions
from pyrb.modules.iam.application.commands import grants, roles, users
from pyrb.modules.iam.domain.authorization import AuthorizationContext
from pyrb.modules.iam.domain.errors import AuthorizationDeniedError, MembershipRequiredError
from pyrb.modules.iam.infrastructure.models import Role, User
from pyrb.modules.org.application import permissions as org_perms
from pyrb.modules.org.application.commands import warehouses as warehouse_commands
from pyrb.modules.org.infrastructure.models import Branch, Organization, Warehouse
from pyrb.platform.ids import uuid7

PASSWORD = "correct-horse-battery"
BRANCH_READ = config_perms.BRANCH_CONFIG_READ
BRANCH_UPDATE = config_perms.BRANCH_CONFIG_UPDATE
ORG_READ = config_perms.ORG_CONFIG_READ
ORG_UPDATE = config_perms.ORG_CONFIG_UPDATE


def _actor(
    iam_kit, org_id, *, branches=(), org_codes=(), branch_codes=(BRANCH_READ, BRANCH_UPDATE)
):
    user = iam_kit.user()
    membership = iam_kit.membership(user, org_id)
    grants = []
    if org_codes:
        role = iam_kit.role(org_id, codes=org_codes)
        grants.append(iam_kit.grant(membership, role, org_id))
    for branch in branches:
        role = iam_kit.role(org_id, codes=branch_codes)
        iam_kit.assign_branch(user.id, branch)
        grants.append(iam_kit.grant(membership, role, org_id, branch_id=branch.id))
    return user, membership, grants


def _branch_only_ctx(user_id: uuid.UUID, org_id: uuid.UUID) -> AuthorizationContext:
    return AuthorizationContext(user_id=user_id, org_id=org_id, permissions=frozenset())


@contextmanager
def _logged_in(db_settings: Settings, user: User):
    app = create_app(db_settings)
    with TestClient(app) as client:
        login = client.post(
            "/api/v1/auth/login",
            json={"login_identity": user.login_identity, "password": PASSWORD},
        )
        assert login.status_code == 200, login.text
        yield client, login.json()["csrf_token"]


def _assert_denied(response) -> dict:
    assert response.status_code == 403, response.text
    body = response.json()
    assert body["code"] == "iam.forbidden"
    return body


def _assert_problem_fingerprint(body: dict) -> tuple:
    return (body["status"], body["code"], body["title"], body.get("detail"))


@pytest.mark.db
def test_http_cross_branch_config_denied_without_inference(
    db_session, db_settings, iam_kit, iam_org_id
) -> None:
    branch_a = iam_kit.branch(iam_org_id)
    branch_b = iam_kit.branch(iam_org_id)
    actor_a, _, _ = _actor(
        iam_kit, iam_org_id, branches=[branch_a], org_codes=(ORG_READ, ORG_UPDATE)
    )
    actor_b, _, _ = _actor(iam_kit, iam_org_id, branches=[branch_b], org_codes=())

    # Branch B owns a protected value written by an actor with B authority.
    row_b = config_commands.handle_set_value(
        db_session,
        _branch_only_ctx(actor_b.id, iam_org_id),
        key="org.default_timezone",
        value="Asia/Karachi",
        scope=SCOPE_BRANCH,
        org_id=iam_org_id,
        branch_id=branch_b.id,
        expected_version=None,
    )
    assert row_b.version == 1

    other_org = Organization(id=uuid7(), code=f"other-{uuid7()}", name="Other", status="active")
    foreign_branch = Branch(
        id=uuid7(),
        organization_id=other_org.id,
        code=f"foreign-{uuid7()}",
        name="Foreign",
        status="active",
    )
    db_session.add(other_org)
    db_session.commit()
    db_session.add(foreign_branch)
    db_session.commit()

    with _logged_in(db_settings, actor_a) as (client, csrf):
        org = str(iam_org_id)
        headers = {"x-csrf-token": csrf}

        # Positive branch A path through the HTTP edge.
        created = client.put(
            "/api/v1/config/values",
            params={"org_id": org},
            json={
                "key": "org.default_timezone",
                "scope": "branch",
                "value": "Asia/Tokyo",
                "branch_id": str(branch_a.id),
            },
            headers=headers,
        )
        assert created.status_code == 200, created.text
        assert created.json()["branch_id"] == str(branch_a.id)

        resolved_a = client.get(
            "/api/v1/config/resolve",
            params={"org_id": org, "key": "org.default_timezone", "branch_id": str(branch_a.id)},
        )
        assert resolved_a.status_code == 200
        assert resolved_a.json()["value"] == "Asia/Tokyo"
        assert resolved_a.json()["source"] == SCOPE_BRANCH

        effective_a = client.get(
            "/api/v1/config/effective",
            params={"org_id": org, "branch_id": str(branch_a.id)},
        )
        assert effective_a.status_code == 200
        assert {r["key"]: r["value"] for r in effective_a.json()}["org.default_timezone"] == (
            "Asia/Tokyo"
        )

        listed_a = client.get(
            "/api/v1/config/values",
            params={"org_id": org, "scope": "branch", "branch_id": str(branch_a.id)},
        )
        assert listed_a.status_code == 200
        assert [r["branch_id"] for r in listed_a.json()] == [str(branch_a.id)]

        # Branch B reads are denied and never reveal the value.
        for response in (
            client.get(
                "/api/v1/config/resolve",
                params={
                    "org_id": org,
                    "key": "org.default_timezone",
                    "branch_id": str(branch_b.id),
                },
            ),
            client.get(
                "/api/v1/config/effective",
                params={"org_id": org, "branch_id": str(branch_b.id)},
            ),
            client.get(
                "/api/v1/config/values",
                params={"org_id": org, "scope": "branch", "branch_id": str(branch_b.id)},
            ),
        ):
            body = _assert_denied(response)
            assert "Asia/Karachi" not in response.text
            assert str(row_b.id) not in response.text

        # Branch B mutations are denied and leave the row untouched.
        denied_put = client.put(
            "/api/v1/config/values",
            params={"org_id": org},
            json={
                "key": "org.default_timezone",
                "scope": "branch",
                "value": "Europe/London",
                "branch_id": str(branch_b.id),
            },
            headers=headers,
        )
        _assert_denied(denied_put)
        denied_delete = client.request(
            "DELETE",
            "/api/v1/config/values",
            params={"org_id": org},
            json={
                "key": "org.default_timezone",
                "scope": "branch",
                "branch_id": str(branch_b.id),
                "expected_version": 1,
            },
            headers=headers,
        )
        _assert_denied(denied_delete)

        db_session.expire_all()
        stored_b = ConfigValueRepository(db_session).get(
            "org.default_timezone", SCOPE_BRANCH, iam_org_id, branch_b.id
        )
        assert stored_b is not None
        assert stored_b.id == row_b.id
        assert stored_b.value == "Asia/Karachi"
        assert stored_b.version == 1
        db_session.expire_all()
        assert (
            db_session.execute(
                select(func.count())
                .select_from(SettingValue)
                .where(
                    SettingValue.organization_id == iam_org_id, SettingValue.scope == SCOPE_BRANCH
                )
            ).scalar_one()
            == 2
        )

        # Changing branch_id to an unknown or foreign branch yields the same
        # generic denial as an existing unassigned branch (no existence oracle).
        fingerprint = _assert_problem_fingerprint(
            _assert_denied(
                client.get(
                    "/api/v1/config/resolve",
                    params={
                        "org_id": org,
                        "key": "org.default_timezone",
                        "branch_id": str(branch_b.id),
                    },
                )
            )
        )
        for probe in (str(uuid7()), str(foreign_branch.id)):
            body = _assert_denied(
                client.get(
                    "/api/v1/config/resolve",
                    params={"org_id": org, "key": "org.default_timezone", "branch_id": probe},
                )
            )
            assert _assert_problem_fingerprint(body) == fingerprint

        # Missing branch_id is rejected for explicit branch requests and org
        # resolve falls back to default, never an inferred branch value.
        missing_value = client.get(
            "/api/v1/config/values",
            params={"org_id": org, "scope": "branch"},
        )
        assert missing_value.status_code == 422
        assert missing_value.json()["code"] == "validation.invalid_field"
        missing_put = client.put(
            "/api/v1/config/values",
            params={"org_id": org},
            json={
                "key": "org.default_timezone",
                "scope": "branch",
                "value": "Europe/London",
            },
            headers=headers,
        )
        assert missing_put.status_code == 422
        missing_org = client.get(
            "/api/v1/config/resolve",
            params={"org_id": org, "key": "org.default_timezone"},
        )
        assert missing_org.status_code == 200
        assert missing_org.json()["source"] in ("system", "default")
        assert missing_org.json()["value"] not in ("Asia/Tokyo", "Asia/Karachi")


@pytest.mark.db
def test_http_branch_only_and_org_only_actors_cannot_cross_scope(
    db_session, db_settings, iam_kit, iam_org_id
) -> None:
    branch_a = iam_kit.branch(iam_org_id)
    branch_only, _, _ = _actor(iam_kit, iam_org_id, branches=[branch_a], org_codes=())
    org_only, _, _ = _actor(iam_kit, iam_org_id, branches=[], org_codes=(ORG_READ, ORG_UPDATE))

    # Branch-only actor has no organization edge capability (ADR-029 section 4:
    # config routes remain organization-gated in B1-B3; stricter, not wider).
    with _logged_in(db_settings, branch_only) as (client, csrf):
        org = str(iam_org_id)
        _assert_denied(
            client.get(
                "/api/v1/config/resolve",
                params={
                    "org_id": org,
                    "key": "org.default_timezone",
                    "branch_id": str(branch_a.id),
                },
            )
        )
        _assert_denied(
            client.put(
                "/api/v1/config/values",
                params={"org_id": org},
                json={
                    "key": "org.default_timezone",
                    "scope": "branch",
                    "value": "Asia/Dubai",
                    "branch_id": str(branch_a.id),
                },
                headers={"x-csrf-token": csrf},
            )
        )

    # Org-scoped grant of config capabilities with no assignment must not confer
    # branch authority, while organization-scope operations keep working.
    with _logged_in(db_settings, org_only) as (client, csrf):
        org = str(iam_org_id)
        headers = {"x-csrf-token": csrf}
        org_set = client.put(
            "/api/v1/config/values",
            params={"org_id": org},
            json={
                "key": "org.default_timezone",
                "scope": "organization",
                "value": "Asia/Dubai",
            },
            headers=headers,
        )
        assert org_set.status_code == 200, org_set.text

        _assert_denied(
            client.get(
                "/api/v1/config/resolve",
                params={
                    "org_id": org,
                    "key": "org.default_timezone",
                    "branch_id": str(branch_a.id),
                },
            )
        )
        _assert_denied(
            client.put(
                "/api/v1/config/values",
                params={"org_id": org},
                json={
                    "key": "org.default_timezone",
                    "scope": "branch",
                    "value": "Asia/Karachi",
                    "branch_id": str(branch_a.id),
                },
                headers=headers,
            )
        )
        _assert_denied(
            client.get(
                "/api/v1/config/values",
                params={"org_id": org, "scope": "branch", "branch_id": str(branch_a.id)},
            )
        )

    db_session.expire_all()
    assert (
        ConfigValueRepository(db_session).get(
            "org.default_timezone", SCOPE_BRANCH, iam_org_id, branch_a.id
        )
        is None
    )
    org_row = ConfigValueRepository(db_session).get(
        "org.default_timezone", SCOPE_ORGANIZATION, iam_org_id, None
    )
    assert org_row is not None and org_row.value == "Asia/Dubai"


@pytest.mark.db
def test_nested_warehouse_in_foreign_branch_denied_to_branch_only_actor(
    db_session, db_settings, iam_kit, iam_org_id
) -> None:
    branch_a = iam_kit.branch(iam_org_id)
    branch_b = iam_kit.branch(iam_org_id)
    branch_only, _, _ = _actor(iam_kit, iam_org_id, branches=[branch_a], org_codes=())

    warehouse_b = Warehouse(
        id=uuid7(),
        organization_id=iam_org_id,
        branch_id=branch_b.id,
        code=f"wh-{uuid7()}",
        name="Branch B warehouse",
        status="active",
    )
    db_session.add(warehouse_b)
    db_session.commit()

    with _logged_in(db_settings, branch_only) as (client, csrf):
        org = str(iam_org_id)
        headers = {"x-csrf-token": csrf}
        _assert_denied(
            client.get(
                "/api/v1/org/warehouses",
                params={"org_id": org, "branch_id": str(branch_b.id)},
            )
        )
        _assert_denied(
            client.post(
                "/api/v1/org/warehouses",
                params={"org_id": org},
                json={
                    "branch_id": str(branch_b.id),
                    "code": f"new-{uuid7()}",
                    "name": "Should not exist",
                },
                headers=headers,
            )
        )
        _assert_denied(
            client.post(
                f"/api/v1/org/warehouses/{warehouse_b.id}/deactivate",
                params={"org_id": org},
                headers=headers,
            )
        )

    # Direct application-handler invocation behaves the same: the branch-only
    # actor's resolved organization permissions are empty.
    ctx = AuthorizationContext(
        user_id=branch_only.id,
        org_id=iam_org_id,
        permissions=resolve_permissions(db_session, branch_only.id, iam_org_id),
    )
    assert ctx.permissions == frozenset()
    with pytest.raises(AuthorizationDeniedError):
        warehouse_commands.handle_create_warehouse(
            db_session,
            ctx,
            branch_id=branch_b.id,
            code=f"new-{uuid7()}",
            name="Denied",
        )
    with pytest.raises(AuthorizationDeniedError):
        warehouse_commands.handle_deactivate_warehouse(db_session, ctx, warehouse_id=warehouse_b.id)
    # Branch capability codes do not satisfy org warehouse authority either.
    forged = AuthorizationContext(
        user_id=branch_only.id,
        org_id=iam_org_id,
        permissions=frozenset({BRANCH_READ, BRANCH_UPDATE}),
    )
    with pytest.raises(AuthorizationDeniedError):
        warehouse_commands.handle_deactivate_warehouse(
            db_session, forged, warehouse_id=warehouse_b.id
        )

    db_session.expire_all()
    refreshed = db_session.get(Warehouse, warehouse_b.id)
    assert refreshed is not None and refreshed.status == "active"
    assert (
        db_session.execute(
            select(func.count())
            .select_from(Warehouse)
            .where(Warehouse.organization_id == iam_org_id)
        ).scalar_one()
        == 1
    )


@pytest.mark.db
def test_org_warehouse_authority_remains_org_scoped_per_adr029_3_5(
    db_session, db_settings, iam_kit, iam_org_id
) -> None:
    branch_a = iam_kit.branch(iam_org_id)
    branch_b = iam_kit.branch(iam_org_id)
    warehouse_b = Warehouse(
        id=uuid7(),
        organization_id=iam_org_id,
        branch_id=branch_b.id,
        code=f"wh-{uuid7()}",
        name="Branch B warehouse",
        status="active",
    )
    db_session.add(warehouse_b)
    db_session.commit()

    org_manager, _, _ = _actor(
        iam_kit,
        iam_org_id,
        branches=[],
        org_codes=(org_perms.WAREHOUSES_READ,),
        branch_codes=(),
    )
    # No branch assignment exists, yet org warehouse read works by design: the
    # approved model keeps warehouse management organization-scoped (§3.5),
    # while branch-only authority (previous test) cannot reach it.
    with _logged_in(db_settings, org_manager) as (client, _csrf):
        response = client.get(
            "/api/v1/org/warehouses",
            params={"org_id": str(iam_org_id), "branch_id": str(branch_b.id)},
        )
        assert response.status_code == 200, response.text
        assert [w["id"] for w in response.json()] == [str(warehouse_b.id)]
    # Branch A remains visible to org listing too; no branch isolation is claimed
    # for org-scoped warehouse queries.
    assert str(branch_a.id) != str(branch_b.id)


@pytest.mark.db
def test_branch_scoped_high_privilege_role_cannot_escalate_to_org_commands(
    db_session, iam_kit, iam_org_id
) -> None:
    branch_a = iam_kit.branch(iam_org_id)
    actor, membership, _grants = _actor(
        iam_kit,
        iam_org_id,
        branches=[branch_a],
        org_codes=(),
        branch_codes=(
            BRANCH_READ,
            BRANCH_UPDATE,
            iam_perms.USERS_CREATE,
            iam_perms.ROLES_CREATE,
            iam_perms.ROLE_PERMISSIONS_ASSIGN,
            iam_perms.USER_ROLES_GRANT,
            iam_perms.MEMBERSHIPS_GRANT,
        ),
    )
    target = iam_kit.user()

    # Branch-scoped grants never enter the organization resolver.
    org_permissions = resolve_permissions(db_session, actor.id, iam_org_id)
    assert org_permissions == frozenset()
    ctx = AuthorizationContext(user_id=actor.id, org_id=iam_org_id, permissions=org_permissions)

    identity = f"escalated-{uuid7()}@example.com"
    with pytest.raises(AuthorizationDeniedError):
        users.handle_create_user(
            db_session,
            ctx,
            login_identity=identity,
            password="escalation-password",
            display_name="Escalated",
        )
    db_session.rollback()
    assert (
        db_session.execute(
            select(User.id).where(User.login_identity == identity)
        ).scalar_one_or_none()
        is None
    )

    role_name = f"escalated-role-{uuid7()}"
    with pytest.raises(AuthorizationDeniedError):
        roles.handle_create_role(
            db_session,
            ctx,
            name=role_name,
            description="",
            permission_codes=frozenset({BRANCH_READ}),
        )
    db_session.rollback()
    assert (
        db_session.execute(select(Role.id).where(Role.name == role_name)).scalar_one_or_none()
        is None
    )

    target_membership = iam_kit.membership(target, iam_org_id)
    existing_role = iam_kit.role(iam_org_id, codes=(BRANCH_READ, BRANCH_UPDATE))
    with pytest.raises(AuthorizationDeniedError):
        grants.handle_grant_role(db_session, ctx, user_id=target.id, role_id=existing_role.id)
    with pytest.raises(AuthorizationDeniedError):
        grants.handle_grant_membership(db_session, ctx, user_id=target.id)
    db_session.rollback()
    assert resolve_permissions(db_session, target.id, iam_org_id) == frozenset()
    assert membership.is_active is True
    assert target_membership.is_active is True


@pytest.mark.db
def test_direct_config_handlers_ignore_supplied_permission_claims(
    db_session, iam_kit, iam_org_id
) -> None:
    branch_a = iam_kit.branch(iam_org_id)
    branch_b = iam_kit.branch(iam_org_id)
    actor_a, _, _ = _actor(iam_kit, iam_org_id, branches=[branch_a], org_codes=())
    actor_b, _, _ = _actor(iam_kit, iam_org_id, branches=[branch_b], org_codes=())
    row_b = config_commands.handle_set_value(
        db_session,
        _branch_only_ctx(actor_b.id, iam_org_id),
        key="org.default_timezone",
        value="Asia/Karachi",
        scope=SCOPE_BRANCH,
        org_id=iam_org_id,
        branch_id=branch_b.id,
        expected_version=None,
    )

    other_org = Organization(id=uuid7(), code=f"other-{uuid7()}", name="Other", status="active")
    foreign_branch = Branch(
        id=uuid7(),
        organization_id=other_org.id,
        code=f"foreign-{uuid7()}",
        name="Foreign",
        status="active",
    )
    db_session.add(other_org)
    db_session.commit()
    db_session.add(foreign_branch)
    db_session.commit()

    # Even a caller claiming every config capability cannot bypass the database
    # branch-assignment/grant check by invoking handlers directly.
    forged = AuthorizationContext(
        user_id=actor_a.id,
        org_id=iam_org_id,
        permissions=frozenset({ORG_READ, ORG_UPDATE, BRANCH_READ, BRANCH_UPDATE}),
    )

    with pytest.raises(AuthorizationDeniedError):
        config_commands.handle_set_value(
            db_session,
            forged,
            key="org.default_timezone",
            value="Asia/Dubai",
            scope=SCOPE_BRANCH,
            org_id=iam_org_id,
            branch_id=branch_b.id,
            expected_version=1,
        )
    db_session.rollback()
    with pytest.raises(AuthorizationDeniedError):
        config_commands.handle_reset_value(
            db_session,
            forged,
            key="org.default_timezone",
            scope=SCOPE_BRANCH,
            org_id=iam_org_id,
            branch_id=branch_b.id,
            expected_version=1,
        )
    db_session.rollback()
    with pytest.raises(AuthorizationDeniedError):
        resolve_effective(db_session, forged, key="org.default_timezone", branch_id=branch_b.id)
    with pytest.raises(AuthorizationDeniedError):
        list_effective_authorized(db_session, forged, branch_id=branch_b.id)
    with pytest.raises(AuthorizationDeniedError):
        list_stored_authorized(db_session, forged, scope=SCOPE_BRANCH, branch_id=branch_b.id)

    # Unknown or foreign branch IDs are denied identically through handlers.
    for probe in (uuid7(), foreign_branch.id):
        with pytest.raises(AuthorizationDeniedError):
            config_commands.handle_set_value(
                db_session,
                forged,
                key="org.default_timezone",
                value="Asia/Dubai",
                scope=SCOPE_BRANCH,
                org_id=iam_org_id,
                branch_id=probe,
                expected_version=None,
            )
        db_session.rollback()

    # Mismatched org parameter vs authenticated context is rejected before any write.
    with pytest.raises(AuthorizationDeniedError):
        config_commands.handle_set_value(
            db_session,
            forged,
            key="org.default_timezone",
            value="Asia/Dubai",
            scope=SCOPE_BRANCH,
            org_id=other_org.id,
            branch_id=branch_a.id,
            expected_version=None,
        )
    db_session.rollback()
    with pytest.raises(MembershipRequiredError):
        resolve_effective(
            db_session,
            AuthorizationContext(
                user_id=actor_a.id, org_id=other_org.id, permissions=forged.permissions
            ),
            key="org.default_timezone",
            branch_id=foreign_branch.id,
        )

    db_session.expire_all()
    stored_b = ConfigValueRepository(db_session).get(
        "org.default_timezone", SCOPE_BRANCH, iam_org_id, branch_b.id
    )
    assert stored_b is not None
    assert stored_b.id == row_b.id
    assert stored_b.value == "Asia/Karachi"
    assert stored_b.version == 1
    assert (
        db_session.execute(
            select(func.count())
            .select_from(SettingValue)
            .where(SettingValue.organization_id == other_org.id)
        ).scalar_one()
        == 0
    )
