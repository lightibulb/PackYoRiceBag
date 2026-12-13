# P2.3 conversion + unit API: exact decimals, flags, errors, auth, CSRF.
from __future__ import annotations

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from pyrb.config import Settings
from pyrb.main import create_app
from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.infrastructure.authorization_repositories import PermissionRepository
from pyrb.modules.iam.infrastructure.models import Grant, Membership, Role, RolePermission, User
from pyrb.modules.mdm.application import uom_permissions as perms
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = [pytest.mark.db, pytest.mark.security]
PASSWORD = "p23-api-password"
ALL = frozenset(code for code, _ in perms.PERMISSIONS)


def _user_with_role(s, org_id, codes):
    user = User(
        id=uuid7(),
        login_identity=f"u23-{uuid7()}@example.com",
        password_hash=hash_password(PASSWORD),
        display_name="U23",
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
        a = Organization(id=uuid7(), code=f"ua23-{uuid7()}", name="A", status="active")
        b = Organization(id=uuid7(), code=f"ub23-{uuid7()}", name="B", status="active")
        s.add_all([a, b])
        s.commit()
        admin = _user_with_role(s, a.id, ALL)
        reader = _user_with_role(s, a.id, {perms.UNITS_READ})
        return factory, a.id, b.id, admin.login_identity, reader.login_identity
    finally:
        s.close()


def _client(db_settings: Settings, login: str):
    client = TestClient(create_app(db_settings))
    client.__enter__()
    r = client.post("/api/v1/auth/login", json={"login_identity": login, "password": PASSWORD})
    assert r.status_code == 200, r.text
    client.headers["x-csrf-token"] = r.json()["csrf_token"]
    return client


def _units_by_code(client, params):
    rows = client.get("/api/v1/mdm/units", params={**params, "limit": 200}).json()
    return {r["code"]: r for r in rows}


def test_conversion_exact_and_rounded_flagged(db_settings, db_engine) -> None:
    _f, org_a, _b, admin, _r = _seed(db_engine)
    client = _client(db_settings, admin)
    try:
        p = {"org_id": str(org_a)}
        prov = client.post("/api/v1/mdm/units/provision-standard", params=p)
        assert prov.status_code == 200, prov.text
        assert prov.json()["created_count"] == 15
        again = client.post("/api/v1/mdm/units/provision-standard", params=p)
        assert again.json()["created_count"] == 0
        maund = client.post(
            "/api/v1/mdm/units",
            params=p,
            json={
                "code": "MAUND",
                "name": "Maund (org definition)",
                "dimension_code": "mass",
                "factor_to_canonical": "37.32417216",
            },
        )
        assert maund.status_code == 201, maund.text
        codes = _units_by_code(client, p)
        conv = client.get(
            "/api/v1/mdm/conversions",
            params={
                **p,
                "source_unit_id": codes["MAUND"]["id"],
                "target_unit_id": codes["KG"]["id"],
                "quantity": "1",
            },
        )
        assert conv.status_code == 200, conv.text
        body = conv.json()
        assert body["result"] == "37.324172160000"
        assert body["result_rounded"] is False
        assert body["rounding_mode"] == "half_even"
        assert body["scale"] == 12
        back = client.get(
            "/api/v1/mdm/conversions",
            params={
                **p,
                "source_unit_id": codes["KG"]["id"],
                "target_unit_id": codes["MAUND"]["id"],
                "quantity": "37.32417216",
            },
        )
        assert back.json()["result"] == "1.000000000000"
        assert back.json()["result_rounded"] is False
        rounded = client.get(
            "/api/v1/mdm/conversions",
            params={
                **p,
                "source_unit_id": codes["KG"]["id"],
                "target_unit_id": codes["MAUND"]["id"],
                "quantity": "1",
            },
        )
        assert rounded.json()["result_rounded"] is True
        bad = client.get(
            "/api/v1/mdm/conversions",
            params={
                **p,
                "source_unit_id": codes["KG"]["id"],
                "target_unit_id": codes["PC"]["id"],
                "quantity": "1",
            },
        )
        assert bad.status_code == 422
        assert bad.json()["code"] == "mdm.conversion_incompatible"
        under = client.get(
            "/api/v1/mdm/conversions",
            params={
                **p,
                "source_unit_id": codes["KG"]["id"],
                "target_unit_id": codes["TONNE"]["id"],
                "quantity": "0.000000000001",
            },
        )
        assert under.status_code == 422
        assert under.json()["code"] == "mdm.conversion_underflow"
        nan = client.get(
            "/api/v1/mdm/conversions",
            params={
                **p,
                "source_unit_id": codes["KG"]["id"],
                "target_unit_id": codes["G"]["id"],
                "quantity": "NaN",
            },
        )
        assert nan.status_code == 422
    finally:
        client.__exit__(None, None, None)


def test_authz_csrf_forged_org_and_mass_assignment(db_settings, db_engine) -> None:
    """Protected fields are absent from the request models, so extras are
    IGNORED (the P2.1/P2.2 convention). The proof is that persistence did not
    change — not a 422, which could be caused by anything."""
    _f, org_a, org_b, admin, reader = _seed(db_engine)
    with TestClient(create_app(db_settings)) as anon:
        assert anon.get("/api/v1/mdm/units", params={"org_id": str(org_a)}).status_code == 401
    client = _client(db_settings, admin)
    try:
        p = {"org_id": str(org_a)}
        client.post("/api/v1/mdm/units/provision-standard", params=p)
        forged = client.get("/api/v1/mdm/units", params={"org_id": str(org_b)})
        assert forged.status_code == 403
        assert forged.json()["code"] == "iam.membership_required"
        created = client.post(
            "/api/v1/mdm/units",
            params=p,
            json={
                "code": "LOCAL-SEER",
                "name": "Seer",
                "dimension_code": "mass",
                "factor_to_canonical": "0.933104304",
                "is_canonical": True,
                "is_system_defined": True,
                "organization_id": str(org_b),
            },
        )
        assert created.status_code == 201, created.text
        body = created.json()
        assert body["is_canonical"] is False
        assert body["is_system_defined"] is False
        assert "organization_id" not in body
        unit_id = body["id"]
        patch = client.patch(
            f"/api/v1/mdm/units/{unit_id}",
            params=p,
            json={
                "factor_to_canonical": "99",
                "dimension_code": "volume",
                "is_canonical": True,
                "name": "Seer (local)",
            },
        )
        assert patch.status_code == 200, patch.text
        after = client.get(f"/api/v1/mdm/units/{unit_id}", params=p).json()
        assert after["name"] == "Seer (local)"
        assert Decimal(after["factor_to_canonical"]) == Decimal("0.933104304")
        assert after["dimension_code"] == "mass"
        assert after["is_canonical"] is False
        assert after["is_system_defined"] is False
        no_csrf = client.post(
            "/api/v1/mdm/units",
            params=p,
            json={"code": "X1", "name": "X", "dimension_code": "mass", "factor_to_canonical": "1"},
            headers={"x-csrf-token": ""},
        )
        assert no_csrf.status_code == 403
        assert no_csrf.json()["code"] == "iam.csrf_invalid"
    finally:
        client.__exit__(None, None, None)
    ro = _client(db_settings, reader)
    try:
        p = {"org_id": str(org_a)}
        assert ro.get("/api/v1/mdm/units", params=p).status_code == 200
        assert ro.get("/api/v1/mdm/dimensions", params=p).status_code == 200
        denied = ro.post(
            "/api/v1/mdm/units",
            params=p,
            json={"code": "NO", "name": "No", "dimension_code": "mass", "factor_to_canonical": "1"},
        )
        assert denied.status_code == 403
        assert denied.json()["code"] == "iam.forbidden"
    finally:
        ro.__exit__(None, None, None)
