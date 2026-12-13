# P2.3 unit lifecycle: provisioning, custom units, immutability, canonical
# protection, in-use deactivation guard. Real PostgreSQL.
from __future__ import annotations

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError, ProgrammingError

from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.mdm.application import uom_permissions as perms
from pyrb.modules.mdm.application.commands import units
from pyrb.modules.mdm.application.uom_catalogue import STANDARD_UNITS
from pyrb.modules.mdm.application.uom_errors import (
    UnitCanonicalError,
    UnitConflictError,
    UnitInvalidError,
)
from pyrb.modules.mdm.infrastructure.uom_models import UnitOfMeasure
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.audit.catalogue import (
    MDM_UNIT_CREATED,
    MDM_UNIT_DEACTIVATED,
    MDM_UNIT_REACTIVATED,
    MDM_UNITS_PROVISIONED,
)
from pyrb.platform.audit.models import AuditEvent
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = pytest.mark.db
ALL = frozenset(code for code, _ in perms.PERMISSIONS)
MAUND_FACTOR = "37.32417216"  # explicit policy fixture (P23-02)


def _seed(db_engine):
    factory = create_session_factory(db_engine)
    s = factory()
    try:
        org = Organization(id=uuid7(), code=f"p23-{uuid7()}", name="P23", status="active")
        s.add(org)
        s.commit()
        actor = User(
            id=uuid7(),
            login_identity=f"p23-{uuid7()}@example.com",
            password_hash=hash_password("p23-password"),
            display_name="P23",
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


def _count(s, org_id, action):
    return s.execute(
        select(func.count())
        .select_from(AuditEvent)
        .where(AuditEvent.org_id == org_id, AuditEvent.action == action)
    ).scalar_one()


def test_provision_is_idempotent_and_audited_once(db_engine) -> None:
    factory, org_id, ctx = _seed(db_engine)
    s = factory()
    try:
        created = units.handle_provision_standard_units(s, ctx)
        assert len(created) == len(STANDARD_UNITS)
        assert units.handle_provision_standard_units(s, ctx) == []
        assert _count(s, org_id, MDM_UNITS_PROVISIONED) == 1
        rows = (
            s.execute(select(UnitOfMeasure).where(UnitOfMeasure.organization_id == org_id))
            .scalars()
            .all()
        )
        assert len(rows) == len(STANDARD_UNITS)
        canonical = [r for r in rows if r.is_canonical]
        assert len(canonical) == 6
        assert all(r.factor_to_canonical == 1 for r in canonical)
    finally:
        s.close()


def test_custom_maund_and_code_conflict(db_engine) -> None:
    factory, org_id, ctx = _seed(db_engine)
    s = factory()
    try:
        units.handle_provision_standard_units(s, ctx)
        maund = units.handle_create_unit(
            s,
            ctx,
            code="maund",
            name="Maund (org definition)",
            dimension_code="mass",
            factor_to_canonical=MAUND_FACTOR,
            symbol="md",
        )
        assert maund.code == "MAUND"
        assert str(maund.factor_to_canonical).startswith("37.32417216")
        assert maund.is_system_defined is False and maund.is_canonical is False
        assert _count(s, org_id, MDM_UNIT_CREATED) == 1
        with pytest.raises(UnitConflictError):
            units.handle_create_unit(
                s,
                ctx,
                code="MAUND",
                name="Dup",
                dimension_code="mass",
                factor_to_canonical="40",
            )
        with pytest.raises(UnitInvalidError):
            units.handle_create_unit(
                s,
                ctx,
                code="KG",
                name="Reserved",
                dimension_code="mass",
                factor_to_canonical="2",
            )
        s.rollback()
    finally:
        s.close()


def test_canonical_cannot_deactivate_and_definition_is_immutable(db_engine) -> None:
    factory, _org_id, ctx = _seed(db_engine)
    s = factory()
    try:
        created = units.handle_provision_standard_units(s, ctx)
        kg = next(u for u in created if u.code == "KG")
        with pytest.raises(UnitCanonicalError):
            units.handle_set_unit_active(s, ctx, unit_id=kg.id, active=False)
        s.rollback()
        for stmt, params in (
            ("UPDATE mdm.unit_of_measure SET factor_to_canonical = 2 WHERE id = :u", {"u": kg.id}),
            (
                "UPDATE mdm.unit_of_measure SET dimension_code = 'volume' WHERE id = :u",
                {"u": kg.id},
            ),
            ("UPDATE mdm.unit_of_measure SET is_active = false WHERE id = :u", {"u": kg.id}),
        ):
            with pytest.raises((IntegrityError, ProgrammingError)) as caught:
                s.execute(text(stmt), params)
                s.flush()
            s.rollback()
            assert getattr(caught.value.orig, "sqlstate", None) == "23514"
    finally:
        s.close()


def test_noncanonical_deactivate_reactivate_idempotent(db_engine) -> None:
    factory, org_id, ctx = _seed(db_engine)
    s = factory()
    try:
        created = units.handle_provision_standard_units(s, ctx)
        gram = next(u for u in created if u.code == "G")
        off = units.handle_set_unit_active(s, ctx, unit_id=gram.id, active=False)
        assert off.is_active is False and off.deactivated_at is not None
        units.handle_set_unit_active(s, ctx, unit_id=gram.id, active=False)
        assert _count(s, org_id, MDM_UNIT_DEACTIVATED) == 1
        on = units.handle_set_unit_active(s, ctx, unit_id=gram.id, active=True)
        assert on.is_active is True
        assert _count(s, org_id, MDM_UNIT_REACTIVATED) == 1
    finally:
        s.close()
