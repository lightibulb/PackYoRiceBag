# P2.3 audit atomicity + P7 precision + inactive-org policy. Real PostgreSQL.
from __future__ import annotations

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.mdm.application import uom_permissions as perms
from pyrb.modules.mdm.application import uom_queries as queries
from pyrb.modules.mdm.application.commands import units
from pyrb.modules.mdm.infrastructure.uom_models import UnitOfMeasure
from pyrb.modules.org.application.errors import OrganizationInactiveError
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.audit.models import AuditEvent
from pyrb.platform.audit.service import AuditRecorder, user_action_spec
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = pytest.mark.db
ALL = frozenset(code for code, _ in perms.PERMISSIONS)


def _seed(db_engine):
    factory = create_session_factory(db_engine)
    s = factory()
    try:
        org = Organization(id=uuid7(), code=f"ax23-{uuid7()}", name="AX", status="active")
        s.add(org)
        s.commit()
        actor = User(
            id=uuid7(),
            login_identity=f"ax23-{uuid7()}@example.com",
            password_hash=hash_password("ax23-password"),
            display_name="AX",
            is_active=True,
        )
        s.add(actor)
        s.commit()
        return (
            factory,
            org.id,
            AuthorizationContext(user_id=actor.id, org_id=org.id, permissions=ALL),
        )
    finally:
        s.close()


def _counts(s, org_id):
    return (
        s.execute(
            select(func.count())
            .select_from(UnitOfMeasure)
            .where(UnitOfMeasure.organization_id == org_id)
        ).scalar_one(),
        s.execute(
            select(func.count()).select_from(AuditEvent).where(AuditEvent.org_id == org_id)
        ).scalar_one(),
    )


def test_audit_failure_rolls_back_and_unknown_integrity_stays_observable(
    db_engine, monkeypatch
) -> None:
    factory, org_id, ctx = _seed(db_engine)
    s = factory()
    try:

        def boom(self, spec):
            raise RuntimeError("injected audit failure")

        monkeypatch.setattr(AuditRecorder, "record", boom)
        with pytest.raises(RuntimeError):
            units.handle_provision_standard_units(s, ctx)
        s.rollback()
        monkeypatch.undo()
        assert _counts(s, org_id) == (0, 0)

        import pyrb.modules.mdm.application.commands.units as mod

        def bad_spec(**kw):
            kw["category"] = "invalid_category"
            return user_action_spec(**kw)

        monkeypatch.setattr(mod, "user_action_spec", bad_spec)
        with pytest.raises(IntegrityError):
            units.handle_create_unit(
                s,
                ctx,
                code="SEER",
                name="Seer",
                dimension_code="mass",
                factor_to_canonical="0.933104304",
            )
        monkeypatch.undo()
        assert _counts(s, org_id) == (0, 0)
        units.handle_provision_standard_units(s, ctx)
        assert _counts(s, org_id) == (15, 1)
    finally:
        s.close()


def test_inactive_org_denies_writes_allows_reads(db_engine) -> None:
    factory, org_id, ctx = _seed(db_engine)
    s = factory()
    try:
        created = units.handle_provision_standard_units(s, ctx)
        kg = next(u for u in created if u.code == "KG")
        g = next(u for u in created if u.code == "G")
        s.execute(
            text("UPDATE org.organization SET status = 'inactive' WHERE id = :i"),
            {"i": org_id},
        )
        s.commit()
        for write in (
            lambda: units.handle_provision_standard_units(s, ctx),
            lambda: units.handle_create_unit(
                s,
                ctx,
                code="MAUND",
                name="M",
                dimension_code="mass",
                factor_to_canonical="37.32417216",
            ),
            lambda: units.handle_set_unit_active(s, ctx, unit_id=g.id, active=False),
        ):
            with pytest.raises(OrganizationInactiveError):
                write()
            s.rollback()
        assert queries.get_unit(s, kg.id, org_id) is not None
        view = queries.convert_quantity(
            s, org_id, source_unit_id=kg.id, target_unit_id=g.id, quantity="1"
        )
        assert view.result == 1000
    finally:
        s.close()
