# P2.4 HTTP contract: auth, CSRF, IDOR, mass assignment, pagination, hierarchy.
from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from pyrb.config import Settings
from pyrb.main import create_app
from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.infrastructure.authorization_repositories import PermissionRepository
from pyrb.modules.iam.infrastructure.models import Grant, Membership, Role, RolePermission, User
from pyrb.modules.org.application import location_permissions as perms
from pyrb.modules.org.infrastructure.location_models import StorageLocation
from pyrb.modules.org.infrastructure.models import Branch, Organization, Warehouse
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = [pytest.mark.db, pytest.mark.security]
PASSWORD = "p24-api-password"
ALL = frozenset(code for code, _ in perms.PERMISSIONS)


def _insert(session, model, actor_id, **provided):
    kwargs = dict(provided)
    for column in model.__table__.columns:
        if column.name in kwargs or column.nullable:
            continue
        if column.default is not None or column.server_default is not None:
            continue
        name = column.name
        if column.primary_key:
            kwargs[name] = uuid7()
        elif name == "organization_id":
            kwargs[name] = provided["organization_id"]
        elif name == "branch_id":
            kwargs[name] = provided["branch_id"]
        elif name.endswith("_by_id"):
            kwargs[name] = actor_id
        elif name == "status":
            kwargs[name] = "active"
        elif name == "code":
            kwargs[name] = f"C{uuid7().hex[-16:].upper()}"
        elif name == "name":
            kwargs[name] = "Auto"
        else:
            raise AssertionError(f"unexpected required column {model.__name__}.{name}")
    row = model(**kwargs)
    session.add(row)
    session.commit()
    return row


def _user_with_role(session, org_id, codes):
    user = User(
        id=uuid7(),
        login_identity=f"api24-{uuid7()}@example.com",
        password_hash=hash_password(PASSWORD),
        display_name="API",
        is_active=True,
    )
    session.add(user)
    session.flush()
    role = Role(
        id=uuid7(),
        org_id=org_id,
        name=f"r-{uuid7()}",
        description="",
        is_system=False,
        is_active=True,
    )
    session.add(role)
    session.flush()
    for permission in PermissionRepository(session).by_codes(frozenset(codes)):
        session.add(RolePermission(id=uuid7(), role_id=role.id, permission_id=permission.id))
    membership = Membership(id=uuid7(), user_id=user.id, org_id=org_id, is_active=True)
    session.add(membership)
    session.flush()
    session.add(Grant(id=uuid7(), org_id=org_id, membership_id=membership.id, role_id=role.id))
    session.commit()
    return user


def _seed(db_engine):
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        admin_seed = User(
            id=uuid7(),
            login_identity=f"seed24-{uuid7()}@example.com",
            password_hash=hash_password(PASSWORD),
            display_name="Seed",
            is_active=True,
        )
        session.add(admin_seed)
        session.commit()
        org_a = _insert(
            session,
            Organization,
            admin_seed.id,
            id=uuid7(),
            code=f"O{uuid7().hex[-16:].upper()}",
            name="A",
            status="active",
        )
        org_b = _insert(
            session,
            Organization,
            admin_seed.id,
            id=uuid7(),
            code=f"O{uuid7().hex[-16:].upper()}",
            name="B",
            status="active",
        )
        branch_a = _insert(
            session,
            Branch,
            admin_seed.id,
            id=uuid7(),
            organization_id=org_a.id,
            code=f"B{uuid7().hex[-16:].upper()}",
            name="Main",
            status="active",
        )
        wh_a = _insert(
            session,
            Warehouse,
            admin_seed.id,
            id=uuid7(),
            organization_id=org_a.id,
            branch_id=branch_a.id,
            code="WH01",
            name="WH01",
            status="active",
        )
        admin = _user_with_role(session, org_a.id, ALL)
        reader = _user_with_role(session, org_a.id, {perms.LOCATIONS_READ})
        return (
            factory,
            org_a.id,
            org_b.id,
            wh_a.id,
            admin.login_identity,
            reader.login_identity,
            admin.id,
        )
    finally:
        session.close()


def _client(db_settings: Settings, login: str):
    client = TestClient(create_app(db_settings))
    client.__enter__()
    response = client.post(
        "/api/v1/auth/login", json={"login_identity": login, "password": PASSWORD}
    )
    assert response.status_code == 200, response.text
    client.headers["x-csrf-token"] = response.json()["csrf_token"]
    return client


def test_location_happy_path_and_hierarchy(db_settings, db_engine) -> None:
    _f, org_a, _ob, wh_a, admin, _r, _aid = _seed(db_engine)
    client = _client(db_settings, admin)
    try:
        params = {"org_id": str(org_a)}
        url = f"/api/v1/org/warehouses/{wh_a}/locations"
        zone = client.post(
            url,
            params=params,
            json={
                "code": " z01 ",
                "name": "  Paddy   Zone ",
                "location_type": "zone",
                "purpose": "storage",
            },
        )
        assert zone.status_code == 201, zone.text
        zone_id = zone.json()["id"]
        assert zone.json()["code"] == "Z01"
        assert zone.json()["name"] == "Paddy Zone"
        rack = client.post(
            url,
            params=params,
            json={
                "code": "R01",
                "name": "Rack",
                "location_type": "rack",
                "purpose": "storage",
                "parent_id": zone_id,
                "floor_level": 1,
            },
        )
        assert rack.status_code == 201, rack.text
        rack_id = rack.json()["id"]
        bin_resp = client.post(
            url,
            params=params,
            json={
                "code": "B01",
                "name": "Bin",
                "location_type": "bin",
                "purpose": "storage",
                "parent_id": rack_id,
            },
        )
        assert bin_resp.status_code == 201, bin_resp.text
        bin_id = bin_resp.json()["id"]
        detail = client.get(f"/api/v1/org/locations/{bin_id}", params=params)
        assert detail.status_code == 200
        ancestors = client.get(f"/api/v1/org/locations/{bin_id}/ancestors", params=params)
        assert [a["code"] for a in ancestors.json()] == ["R01", "Z01"]
        subtree = client.get(f"/api/v1/org/locations/{zone_id}/subtree", params=params)
        assert subtree.status_code == 200
        assert [n["location"]["code"] for n in subtree.json()] == ["Z01", "R01", "B01"]
        assert [n["depth"] for n in subtree.json()] == [0, 1, 2]
        patched = client.patch(
            f"/api/v1/org/locations/{bin_id}",
            params=params,
            json={"name": "Bin 01", "purpose": "damaged_goods"},
        )
        assert patched.status_code == 200
        assert patched.json()["purpose"] == "damaged_goods"
        moved = client.post(
            f"/api/v1/org/locations/{bin_id}/reparent",
            params=params,
            json={"parent_id": zone_id},
        )
        assert moved.status_code == 200 and moved.json()["parent_id"] == zone_id
        off = client.post(f"/api/v1/org/locations/{bin_id}/deactivate", params=params)
        assert off.status_code == 200 and off.json()["status"] == "inactive"
        on = client.post(f"/api/v1/org/locations/{bin_id}/activate", params=params)
        assert on.status_code == 200 and on.json()["status"] == "active"
        dup = client.post(
            url,
            params=params,
            json={
                "code": "Z01",
                "name": "Dup",
                "location_type": "zone",
                "purpose": "storage",
            },
        )
        assert dup.status_code == 409 and dup.json()["code"] == "org.location_conflict"
        leaf_parent = client.post(
            url,
            params=params,
            json={
                "code": "B02",
                "name": "Sub",
                "location_type": "bin",
                "purpose": "storage",
                "parent_id": bin_id,
            },
        )
        assert leaf_parent.status_code == 422
        assert leaf_parent.json()["code"] == "org.location_leaf_parent"
    finally:
        client.__exit__(None, None, None)


def test_pagination_sorting_filters_and_like_escaping(db_settings, db_engine) -> None:
    _f, org_a, _ob, wh_a, admin, _r, _aid = _seed(db_engine)
    client = _client(db_settings, admin)
    try:
        params = {"org_id": str(org_a)}
        url = f"/api/v1/org/warehouses/{wh_a}/locations"
        entries = [("Z5", "Z5"), ("Z4", "Z4"), ("Z3", "Z3"), ("Z2", "Z2"), ("PCT-R", "100%_Zone")]
        for code, name in entries:
            response = client.post(
                url,
                params=params,
                json={
                    "code": code,
                    "name": name,
                    "location_type": "zone",
                    "purpose": "storage",
                },
            )
            assert response.status_code == 201, response.text
        page1 = client.get(url, params={**params, "limit": 2, "offset": 0}).json()
        page2 = client.get(url, params={**params, "limit": 2, "offset": 2}).json()
        ids = [row["id"] for row in page1 + page2]
        assert len(ids) == 4 and len(set(ids)) == 4
        ascending = client.get(url, params={**params, "limit": 200}).json()
        assert [r["code"] for r in ascending] == sorted(c for c, _ in entries)
        descending = client.get(url, params={**params, "limit": 200, "order": "desc"}).json()
        assert [r["code"] for r in descending] == sorted((c for c, _ in entries), reverse=True)
        hit = client.get(url, params={**params, "q": "%"}).json()
        assert [r["name"] for r in hit] == ["100%_Zone"]
        typed = client.get(url, params={**params, "purpose": "storage"}).json()
        assert len(typed) == 5
        bad_sort = client.get(url, params={**params, "sort_by": "status"})
        assert bad_sort.status_code == 422
        missing = client.get(f"/api/v1/org/locations/{uuid7()}", params=params)
        assert missing.status_code == 404
        assert missing.json()["code"] == "org.location_not_found"
    finally:
        client.__exit__(None, None, None)


def test_authn_authz_csrf_forged_org_and_mass_assignment(db_settings, db_engine) -> None:
    factory, org_a, org_b, wh_a, admin, reader, admin_id = _seed(db_engine)
    with TestClient(create_app(db_settings)) as anon:
        response = anon.get(
            f"/api/v1/org/warehouses/{wh_a}/locations",
            params={"org_id": str(org_a)},
        )
        assert response.status_code == 401
    client = _client(db_settings, admin)
    session = factory()
    try:
        params = {"org_id": str(org_a)}
        url = f"/api/v1/org/warehouses/{wh_a}/locations"
        forged = str(uuid7())
        created = client.post(
            url,
            params=params,
            json={
                "code": "GUARD",
                "name": "Guarded",
                "location_type": "zone",
                "purpose": "storage",
                "status": "inactive",
                "organization_id": str(org_b),
                "warehouse_id": forged,
                "created_by_id": forged,
                "updated_by_id": forged,
                "id": forged,
            },
        )
        assert created.status_code == 201, created.text
        body = created.json()
        for absent in ("organization_id", "created_by_id", "updated_by_id"):
            assert absent not in body, absent
        row = session.get(StorageLocation, uuid.UUID(body["id"]))
        assert row is not None
        assert row.id != uuid.UUID(forged)
        assert row.status == "active"
        assert row.organization_id == org_a
        assert row.warehouse_id == wh_a
        assert row.created_by_id == admin_id
        assert row.updated_by_id == admin_id
        # Protected fields on PATCH are IGNORED (P2.1/P2.2 convention); the
        # proof is that persistence did not change, not a 422.
        patched = client.patch(
            f"/api/v1/org/locations/{body['id']}",
            params=params,
            json={
                "name": "Renamed",
                "location_type": "bin",
                "parent_id": forged,
                "status": "inactive",
            },
        )
        assert patched.status_code == 200, patched.text
        session.expire_all()
        row = session.get(StorageLocation, uuid.UUID(body["id"]))
        assert row.name == "Renamed"
        assert row.location_type == "zone"
        assert row.status == "active"
        forged_org = client.get(url, params={"org_id": str(org_b)})
        assert forged_org.status_code == 403
        assert forged_org.json()["code"] == "iam.membership_required"
        no_csrf = client.post(
            url,
            params=params,
            json={
                "code": "X1",
                "name": "X",
                "location_type": "zone",
                "purpose": "storage",
            },
            headers={"x-csrf-token": ""},
        )
        assert no_csrf.status_code == 403
        assert no_csrf.json()["code"] == "iam.csrf_invalid"
        assert no_csrf.headers["content-type"].startswith("application/problem+json")
    finally:
        client.__exit__(None, None, None)
        session.close()
    readonly = _client(db_settings, reader)
    try:
        params = {"org_id": str(org_a)}
        url = f"/api/v1/org/warehouses/{wh_a}/locations"
        assert readonly.get(url, params=params).status_code == 200
        denied = readonly.post(
            url,
            params=params,
            json={
                "code": "NO",
                "name": "No",
                "location_type": "zone",
                "purpose": "storage",
            },
        )
        assert denied.status_code == 403
        assert denied.json()["code"] == "iam.forbidden"
    finally:
        readonly.__exit__(None, None, None)
