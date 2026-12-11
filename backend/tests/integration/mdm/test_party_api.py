# P2.1 HTTP contract: auth, CSRF, IDOR, mass assignment, pagination, errors.
# Re-audited (P21-13): the mass-assignment test previously compared created_by_id
# against an absent response field's "" default, which was always true and proved
# nothing. It now asserts the persisted actor equals the authenticated actor.
from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from pyrb.config import Settings
from pyrb.main import create_app
from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.infrastructure.authorization_repositories import PermissionRepository
from pyrb.modules.iam.infrastructure.models import Grant, Membership, Role, RolePermission, User
from pyrb.modules.mdm.application import permissions as perms
from pyrb.modules.mdm.infrastructure.models import Party
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = [pytest.mark.db, pytest.mark.security]
PASSWORD = "p21-api-password"
ALL = frozenset(code for code, _ in perms.PERMISSIONS)


def _user_with_role(s, org_id, codes):
    user = User(
        id=uuid7(),
        login_identity=f"api-{uuid7()}@example.com",
        password_hash=hash_password(PASSWORD),
        display_name="API",
        is_active=True,
    )
    s.add(user)
    s.flush()
    role = Role(
        id=uuid7(),
        org_id=org_id,
        name=f"r-{uuid7()}",
        description="",
        is_system=False,
        is_active=True,
    )
    s.add(role)
    s.flush()
    for p in PermissionRepository(s).by_codes(frozenset(codes)):
        s.add(RolePermission(id=uuid7(), role_id=role.id, permission_id=p.id))
    m = Membership(id=uuid7(), user_id=user.id, org_id=org_id, is_active=True)
    s.add(m)
    s.flush()
    s.add(Grant(id=uuid7(), org_id=org_id, membership_id=m.id, role_id=role.id))
    s.commit()
    return user


def _seed(db_engine):
    factory = create_session_factory(db_engine)
    s = factory()
    try:
        a = Organization(id=uuid7(), code=f"ap-{uuid7()}", name="API A", status="active")
        b = Organization(id=uuid7(), code=f"ap-{uuid7()}", name="API B", status="active")
        s.add_all([a, b])
        s.commit()
        admin = _user_with_role(s, a.id, ALL)
        reader = _user_with_role(s, a.id, {perms.PARTIES_READ})
        return factory, a.id, b.id, admin.login_identity, reader.login_identity, admin.id
    finally:
        s.close()


def _client(db_settings: Settings, login: str):
    app = create_app(db_settings)
    client = TestClient(app)
    client.__enter__()
    r = client.post("/api/v1/auth/login", json={"login_identity": login, "password": PASSWORD})
    assert r.status_code == 200, r.text
    client.headers["x-csrf-token"] = r.json()["csrf_token"]
    return client


def test_full_happy_path_and_contract(db_settings, db_engine) -> None:
    _factory, org_a, _org_b, admin, _reader, _admin_id = _seed(db_engine)
    client = _client(db_settings, admin)
    try:
        params = {"org_id": str(org_a)}
        r = client.post(
            "/api/v1/mdm/parties",
            params=params,
            json={"party_type": "individual", "display_name": "  Ali   Farmer "},
        )
        assert r.status_code == 201, r.text
        body = r.json()
        pid = body["party"]["id"]
        assert body["party"]["display_name"] == "Ali Farmer"
        assert body["duplicate_warnings"] == []
        r = client.get(f"/api/v1/mdm/parties/{pid}", params=params)
        assert r.status_code == 200 and r.json()["roles"] == []
        r = client.patch(
            f"/api/v1/mdm/parties/{pid}", params=params, json={"trading_name": "Ali & Sons"}
        )
        assert r.status_code == 200 and r.json()["trading_name"] == "Ali & Sons"
        r = client.post(
            f"/api/v1/mdm/parties/{pid}/roles", params=params, json={"role_code": "farmer"}
        )
        assert r.status_code == 200
        aid = r.json()["id"]
        r = client.post(f"/api/v1/mdm/parties/{pid}/roles/{aid}/deactivate", params=params)
        assert r.status_code == 200 and r.json()["is_active"] is False
        r = client.post(
            f"/api/v1/mdm/parties/{pid}/contacts",
            params=params,
            json={"purpose": "general", "phone": "+92 300 1234567"},
        )
        assert r.status_code == 201
        cid = r.json()["contact"]["id"]
        assert r.json()["contact"]["is_primary"] is True
        r = client.post(f"/api/v1/mdm/parties/{pid}/contacts/{cid}/deactivate", params=params)
        assert r.status_code == 200 and r.json()["is_active"] is False
        r = client.post(
            f"/api/v1/mdm/parties/{pid}/addresses",
            params=params,
            json={
                "purpose": "registered",
                "address_line1": "12 Mill Road",
                "country_code": "pk",
            },
        )
        assert r.status_code == 201 and r.json()["country_code"] == "PK"
        aid2 = r.json()["id"]
        r = client.post(f"/api/v1/mdm/parties/{pid}/addresses/{aid2}/deactivate", params=params)
        assert r.status_code == 200
        r = client.post(f"/api/v1/mdm/parties/{pid}/deactivate", params=params)
        assert r.status_code == 200 and r.json()["status"] == "inactive"
        r = client.post(f"/api/v1/mdm/parties/{pid}/activate", params=params)
        assert r.status_code == 200 and r.json()["status"] == "active"
    finally:
        client.__exit__(None, None, None)


def test_pagination_sorting_filters_and_like_escaping(db_settings, db_engine) -> None:
    _factory, org_a, _org_b, admin, _reader, _admin_id = _seed(db_engine)
    client = _client(db_settings, admin)
    try:
        params = {"org_id": str(org_a)}
        names = ["P5", "P4", "P3", "P2", "100%_Rice"]
        for n in names:
            assert (
                client.post(
                    "/api/v1/mdm/parties",
                    params=params,
                    json={"party_type": "individual", "display_name": n},
                ).status_code
                == 201
            )
        p1 = client.get("/api/v1/mdm/parties", params={**params, "limit": 2, "offset": 0}).json()
        p2 = client.get("/api/v1/mdm/parties", params={**params, "limit": 2, "offset": 2}).json()
        ids = [x["id"] for x in p1 + p2]
        assert len(ids) == 4 and len(set(ids)) == 4
        asc = client.get("/api/v1/mdm/parties", params={**params, "limit": 200}).json()
        desc = client.get(
            "/api/v1/mdm/parties", params={**params, "limit": 200, "order": "desc"}
        ).json()
        assert [x["display_name"] for x in asc] == sorted(names)
        assert [x["display_name"] for x in desc] == sorted(names, reverse=True)
        hit = client.get("/api/v1/mdm/parties", params={**params, "q": "%"}).json()
        assert [x["display_name"] for x in hit] == ["100%_Rice"]
        bad = client.get("/api/v1/mdm/parties", params={**params, "role_code": "other"})
        assert bad.status_code == 400 and bad.json()["code"] == "mdm.role_invalid"
        bad_sort = client.get("/api/v1/mdm/parties", params={**params, "sort_by": "status"})
        assert bad_sort.status_code == 422
    finally:
        client.__exit__(None, None, None)


def test_authn_authz_csrf_idor_and_forged_org(db_settings, db_engine) -> None:
    _factory, org_a, org_b, admin, reader, _admin_id = _seed(db_engine)
    app = create_app(db_settings)
    with TestClient(app) as anon:
        r = anon.get("/api/v1/mdm/parties", params={"org_id": str(org_a)})
        assert r.status_code == 401 and r.json()["code"] == "iam.session_expired"
    client = _client(db_settings, admin)
    try:
        params = {"org_id": str(org_a)}
        created = client.post(
            "/api/v1/mdm/parties",
            params=params,
            json={"party_type": "individual", "display_name": "Victim"},
        )
        assert created.status_code == 201, created.text
        # Forged org: admin of A has no membership in B.
        r = client.get("/api/v1/mdm/parties", params={"org_id": str(org_b)})
        assert r.status_code == 403 and r.json()["code"] == "iam.membership_required"
        # CSRF missing on mutation.
        no_csrf = client.post(
            "/api/v1/mdm/parties",
            params=params,
            json={"party_type": "individual", "display_name": "X"},
            headers={"x-csrf-token": ""},
        )
        assert no_csrf.status_code == 403
        assert no_csrf.json()["code"] == "iam.csrf_invalid"
        assert no_csrf.headers["content-type"].startswith("application/problem+json")
    finally:
        client.__exit__(None, None, None)
    ro = _client(db_settings, reader)
    try:
        params = {"org_id": str(org_a)}
        assert ro.get("/api/v1/mdm/parties", params=params).status_code == 200
        r = ro.post(
            "/api/v1/mdm/parties",
            params=params,
            json={"party_type": "individual", "display_name": "Nope"},
        )
        assert r.status_code == 403 and r.json()["code"] == "iam.forbidden"
    finally:
        ro.__exit__(None, None, None)


def test_mass_assignment_and_validation_errors(db_settings, db_engine) -> None:
    factory, org_a, org_b, admin, _reader, admin_id = _seed(db_engine)
    client = _client(db_settings, admin)
    s = factory()
    try:
        params = {"org_id": str(org_a)}
        forged_id = str(uuid7())
        r = client.post(
            "/api/v1/mdm/parties",
            params=params,
            json={
                "party_type": "individual",
                "display_name": "Guarded",
                "status": "inactive",
                "organization_id": str(org_b),
                "created_by_id": forged_id,
                "updated_by_id": forged_id,
                "id": forged_id,
            },
        )
        assert r.status_code == 201, r.text
        body = r.json()["party"]
        # Protected fields are not even representable in the response contract.
        for absent in (
            "organization_id",
            "created_by_id",
            "updated_by_id",
            "display_name_normalized",
        ):
            assert absent not in body, absent
        row = s.get(Party, uuid.UUID(body["id"]))
        assert row is not None
        assert row.id != uuid.UUID(forged_id)
        assert row.status == "active"
        assert row.organization_id == org_a
        assert row.created_by_id == admin_id
        assert row.updated_by_id == admin_id
        r = client.post(
            "/api/v1/mdm/parties",
            params=params,
            json={"party_type": "individual", "display_name": "   "},
        )
        assert r.status_code == 422 and r.json()["code"] == "mdm.party_invalid"
        r = client.post(
            "/api/v1/mdm/parties",
            params=params,
            json={"party_type": "individual", "display_name": ""},
        )
        assert r.status_code == 422 and r.json()["code"] == "validation.invalid_field"
        r = client.get(f"/api/v1/mdm/parties/{uuid7()}", params=params)
        assert r.status_code == 404 and r.json()["code"] == "mdm.party_not_found"
    finally:
        client.__exit__(None, None, None)
        s.close()
