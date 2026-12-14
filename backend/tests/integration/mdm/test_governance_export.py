# P2.5 governance scan + export round-trip. Real PostgreSQL.
from __future__ import annotations

import pytest
from sqlalchemy import select

from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.mdm.application import import_permissions as perms
from pyrb.modules.mdm.application import import_queries as queries
from pyrb.modules.mdm.application import permissions as party_perms
from pyrb.modules.mdm.application import product_permissions as product_perms
from pyrb.modules.mdm.application import uom_permissions as uom_perms
from pyrb.modules.mdm.application.commands import imports, parties, units
from pyrb.modules.mdm.infrastructure.models import Party
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = pytest.mark.db
ALL = (
    frozenset(code for code, _ in perms.PERMISSIONS)
    | frozenset(code for code, _ in product_perms.PERMISSIONS)
    | frozenset(code for code, _ in uom_perms.PERMISSIONS)
    | frozenset(code for code, _ in party_perms.PERMISSIONS)
)


def _uniq(prefix: str) -> str:
    """Random TAIL of UUIDv7, never the timestamp prefix (P24-13)."""
    return f"{prefix}{uuid7().hex[-16:].upper()}"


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
        elif name.endswith("_by_id"):
            kwargs[name] = actor_id
        elif name == "status":
            kwargs[name] = "active"
        elif name == "code":
            kwargs[name] = _uniq("C")
        elif name == "name":
            kwargs[name] = "Auto"
        else:
            raise AssertionError(f"unexpected required column {model.__name__}.{name}")
    row = model(**kwargs)
    session.add(row)
    session.commit()
    return row


def _seed(db_engine):
    factory = create_session_factory(db_engine)
    session = factory()
    try:
        actor = User(
            id=uuid7(),
            login_identity=f"g25-{uuid7()}@example.com",
            password_hash=hash_password("g25-password"),
            display_name="G25",
            is_active=True,
        )
        session.add(actor)
        session.commit()
        org = _insert(
            session,
            Organization,
            actor.id,
            id=uuid7(),
            code=_uniq("O"),
            name="G25",
            status="active",
        )
        ctx = AuthorizationContext(user_id=actor.id, org_id=org.id, permissions=ALL)
        return factory, org.id, ctx
    finally:
        session.close()


def test_governance_finds_duplicate_names_and_missing_role(db_engine) -> None:
    factory, org_id, ctx = _seed(db_engine)
    session = factory()
    try:
        parties.handle_create_party(
            session,
            ctx,
            party_type="individual",
            display_name="Ali Traders",
            external_ref="P-1",
        )
        parties.handle_create_party(
            session,
            ctx,
            party_type="individual",
            display_name="ALI  TRADERS",
            external_ref="P-2",
        )
        findings = queries.governance_findings(session, org_id)
        checks = {finding.check for finding in findings}
        assert "duplicate_name" in checks
        assert "missing_role" in checks
        # Read-only and deterministic: a second scan returns the same result.
        assert queries.governance_findings(session, org_id) == findings
    finally:
        session.close()


def test_export_round_trips_through_import_preview(db_engine) -> None:
    factory, org_id, ctx = _seed(db_engine)
    session = factory()
    try:
        units.handle_create_unit(
            session,
            ctx,
            code="MAUND",
            name="Maund (org)",
            dimension_code="mass",
            factor_to_canonical="37.32417216",
        )
        exported = queries.export_master_data(session, org_id, "unit", limit=100, offset=0)
        assert exported.row_count == 1
        assert "MAUND" in exported.csv_text
        job = imports.handle_create_import(
            session,
            ctx,
            entity_type="unit",
            file_name="round.csv",
            content=exported.csv_text.encode("utf-8"),
        )
        previewed = imports.handle_preview_import(session, ctx, job_id=job.id)
        assert previewed.status == "preview_ready"
        assert previewed.exists_count == 1
        assert previewed.blocked_count == 0
    finally:
        session.close()


def test_export_neutralizes_formula_injection(db_engine) -> None:
    factory, org_id, ctx = _seed(db_engine)
    session = factory()
    try:
        parties.handle_create_party(
            session,
            ctx,
            party_type="organization",
            display_name="=CMD|'/C calc'!A0",
            external_ref="EVIL-1",
        )
        exported = queries.export_master_data(session, org_id, "party", limit=100, offset=0)
        assert "'=CMD" in exported.csv_text
        stored = session.execute(
            select(Party.display_name).where(Party.organization_id == org_id)
        ).scalar_one()
        assert stored == "=CMD|'/C calc'!A0"
    finally:
        session.close()


def test_templates_describe_only_real_fields() -> None:
    templates = queries.list_templates()
    assert len(templates) == 7
    for template in templates:
        assert template.csv_header
        assert template.fields
        names = {field.name for field in template.fields}
        assert "organization_id" not in names
        assert "status" not in names
