from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from pyrb.config import Settings
from pyrb.main import create_app
from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.infrastructure.authorization_repositories import PermissionRepository
from pyrb.modules.iam.infrastructure.models import Grant, Membership, Role, RolePermission, User
from pyrb.modules.mdm.application import product_permissions as perms
from pyrb.modules.mdm.infrastructure.product_models import Product
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = [pytest.mark.db, pytest.mark.security]
PASSWORD = "p22-api-password"
ALL = frozenset(code for code, _ in perms.PERMISSIONS)


def _user_with_role(s, org_id, codes):
    user = User(
        id=uuid7(),
        login_identity=f"api22-{uuid7()}@example.com",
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
        a = Organization(id=uuid7(), code=f"ap22-{uuid7()}", name="A", status="active")
        b = Organization(id=uuid7(), code=f"ap22-{uuid7()}", name="B", status="active")
        s.add_all([a, b])
        s.commit()
        admin = _user_with_role(s, a.id, ALL)
        reader = _user_with_role(s, a.id, {perms.PRODUCTS_READ})
        return factory, a.id, b.id, admin.login_identity, reader.login_identity, admin.id
    finally:
        s.close()


def _client(db_settings: Settings, login: str):
    client = TestClient(create_app(db_settings))
    client.__enter__()
    r = client.post("/api/v1/auth/login", json={"login_identity": login, "password": PASSWORD})
    assert r.status_code == 200, r.text
    client.headers["x-csrf-token"] = r.json()["csrf_token"]
    return client


def test_full_catalogue_happy_path(db_settings, db_engine) -> None:
    _f, org_a, _b, admin, _r, _aid = _seed(db_engine)
    client = _client(db_settings, admin)
    try:
        p = {"org_id": str(org_a)}
        cat = client.post(
            "/api/v1/mdm/product-categories", params=p, json={"code": "PADDY", "name": "Paddy"}
        )
        assert cat.status_code == 201, cat.text
        cat_id = cat.json()["id"]
        attr = client.post(
            "/api/v1/mdm/product-attributes",
            params=p,
            json={
                "code": "process",
                "name": "Processing",
                "value_type": "enum",
                "is_variant_defining": True,
                "options": [{"code": "raw"}, {"code": "sella"}],
            },
        )
        assert attr.status_code == 201, attr.text
        attr_id = attr.json()["id"]
        prod = client.post(
            "/api/v1/mdm/products",
            params=p,
            json={
                "code": "RICE-01",
                "name": "  Super   Rice ",
                "product_type": "goods",
                "category_id": cat_id,
            },
        )
        assert prod.status_code == 201, prod.text
        pid = prod.json()["product"]["id"]
        assert prod.json()["product"]["code"] == "RICE-01"
        assert prod.json()["product"]["name"] == "Super Rice"
        detail = client.get(f"/api/v1/mdm/products/{pid}", params=p)
        assert detail.status_code == 200
        assert detail.json()["category"]["id"] == cat_id
        var = client.post(
            f"/api/v1/mdm/products/{pid}/variants",
            params=p,
            json={
                "code": "RICE-SELLA",
                "attributes": [{"attribute_id": attr_id, "value": "sella"}],
            },
        )
        assert var.status_code == 201, var.text
        vid = var.json()["id"]
        assert var.json()["combination_key"] == "process=sella"
        got = client.get(f"/api/v1/mdm/products/{pid}/variants/{vid}", params=p)
        assert got.status_code == 200
        assert got.json()["attributes"][0]["value_enum"] == "sella"
        dup = client.post(
            f"/api/v1/mdm/products/{pid}/variants",
            params=p,
            json={
                "code": "RICE-SELLA-2",
                "attributes": [{"attribute_id": attr_id, "value": "sella"}],
            },
        )
        assert dup.status_code == 409
        assert dup.json()["code"] == "mdm.variant_conflict"
        off = client.post(f"/api/v1/mdm/products/{pid}/deactivate", params=p)
        assert off.status_code == 200 and off.json()["status"] == "inactive"
        on = client.post(f"/api/v1/mdm/products/{pid}/activate", params=p)
        assert on.status_code == 200 and on.json()["status"] == "active"
    finally:
        client.__exit__(None, None, None)


def test_pagination_sorting_filter_and_errors(db_settings, db_engine) -> None:
    _f, org_a, _b, admin, _r, _aid = _seed(db_engine)
    client = _client(db_settings, admin)
    try:
        p = {"org_id": str(org_a)}
        entries = [
            ("P5", "P5"),
            ("P4", "P4"),
            ("P3", "P3"),
            ("P2", "P2"),
            ("PCT-R", "100%_Rice"),
        ]
        for code, name in entries:
            r = client.post(
                "/api/v1/mdm/products",
                params=p,
                json={
                    "code": code,
                    "name": name,
                    "product_type": "goods",
                },
            )
            assert r.status_code == 201, f"{code}: {r.text}"
        p1 = client.get("/api/v1/mdm/products", params={**p, "limit": 2, "offset": 0}).json()
        p2 = client.get("/api/v1/mdm/products", params={**p, "limit": 2, "offset": 2}).json()
        ids = [x["id"] for x in p1 + p2]
        assert len(ids) == 4 and len(set(ids)) == 4
        asc = client.get("/api/v1/mdm/products", params={**p, "limit": 200}).json()
        expected_codes = sorted(c for c, _ in entries)
        assert [x["code"] for x in asc] == expected_codes
        desc = client.get(
            "/api/v1/mdm/products", params={**p, "limit": 200, "order": "desc"}
        ).json()
        assert [x["code"] for x in desc] == list(reversed(expected_codes))
        hit = client.get("/api/v1/mdm/products", params={**p, "q": "%"}).json()
        assert [x["name"] for x in hit] == ["100%_Rice"]
        bad = client.get("/api/v1/mdm/products", params={**p, "sort_by": "status"})
        assert bad.status_code == 422
        svc = client.post(
            "/api/v1/mdm/products",
            params=p,
            json={
                "code": "TOLL",
                "name": "Toll milling",
                "product_type": "service",
            },
        )
        assert svc.status_code == 201
        only = client.get("/api/v1/mdm/products", params={**p, "product_type": "service"}).json()
        assert [x["code"] for x in only] == ["TOLL"]
        missing = client.get(f"/api/v1/mdm/products/{uuid7()}", params=p)
        assert missing.status_code == 404
        assert missing.json()["code"] == "mdm.product_not_found"
    finally:
        client.__exit__(None, None, None)


def test_authn_authz_csrf_forged_org_and_mass_assignment(db_settings, db_engine) -> None:
    factory, org_a, org_b, admin, reader, admin_id = _seed(db_engine)
    with TestClient(create_app(db_settings)) as anon:
        r = anon.get("/api/v1/mdm/products", params={"org_id": str(org_a)})
        assert r.status_code == 401 and r.json()["code"] == "iam.session_expired"
    client = _client(db_settings, admin)
    s = factory()
    try:
        p = {"org_id": str(org_a)}
        forged = str(uuid7())
        r = client.post(
            "/api/v1/mdm/products",
            params=p,
            json={
                "code": "GUARD",
                "name": "Guarded",
                "product_type": "goods",
                "status": "inactive",
                "organization_id": str(org_b),
                "created_by_id": forged,
                "updated_by_id": forged,
                "id": forged,
            },
        )
        assert r.status_code == 201, r.text
        body = r.json()["product"]
        for absent in ("organization_id", "created_by_id", "updated_by_id", "name_normalized"):
            assert absent not in body, absent
        row = s.get(Product, uuid.UUID(body["id"]))
        assert row is not None
        assert row.id != uuid.UUID(forged)
        assert row.status == "active"
        assert row.organization_id == org_a
        assert row.created_by_id == admin_id
        assert row.updated_by_id == admin_id
        forged_org = client.get("/api/v1/mdm/products", params={"org_id": str(org_b)})
        assert forged_org.status_code == 403
        assert forged_org.json()["code"] == "iam.membership_required"
        no_csrf = client.post(
            "/api/v1/mdm/products",
            params=p,
            json={"code": "X", "name": "X", "product_type": "goods"},
            headers={"x-csrf-token": ""},
        )
        assert no_csrf.status_code == 403
        assert no_csrf.json()["code"] == "iam.csrf_invalid"
        assert no_csrf.headers["content-type"].startswith("application/problem+json")
    finally:
        client.__exit__(None, None, None)
        s.close()
    ro = _client(db_settings, reader)
    try:
        p = {"org_id": str(org_a)}
        assert ro.get("/api/v1/mdm/products", params=p).status_code == 200
        denied = ro.post(
            "/api/v1/mdm/products",
            params=p,
            json={"code": "NO", "name": "No", "product_type": "goods"},
        )
        assert denied.status_code == 403
        assert denied.json()["code"] == "iam.forbidden"
        nested = ro.post(
            "/api/v1/mdm/product-categories", params=p, json={"code": "NO", "name": "No"}
        )
        assert nested.status_code == 403
    finally:
        ro.__exit__(None, None, None)
