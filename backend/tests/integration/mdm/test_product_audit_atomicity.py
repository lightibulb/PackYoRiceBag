# P2.2 audit atomicity + P7 precision + inactive-org policy. Real PostgreSQL.
from __future__ import annotations

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.mdm.application import product_permissions as perms
from pyrb.modules.mdm.application import product_queries as queries
from pyrb.modules.mdm.application.commands import products
from pyrb.modules.mdm.infrastructure.product_models import Product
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
        org = Organization(id=uuid7(), code=f"ax22-{uuid7()}", name="AX", status="active")
        s.add(org)
        s.commit()
        actor = User(
            id=uuid7(),
            login_identity=f"ax22-{uuid7()}@example.com",
            password_hash=hash_password("ax22-password"),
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
            select(func.count()).select_from(Product).where(Product.organization_id == org_id)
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
            products.handle_create_product(s, ctx, code="DOOM", name="Doomed", product_type="goods")
        s.rollback()
        monkeypatch.undo()
        assert _counts(s, org_id) == (0, 0)

        import pyrb.modules.mdm.application.commands.products as mod

        def bad_spec(**kw):
            kw["category"] = "invalid_category"
            return user_action_spec(**kw)

        monkeypatch.setattr(mod, "user_action_spec", bad_spec)
        with pytest.raises(IntegrityError):
            products.handle_create_product(
                s, ctx, code="BAD", name="Bad audit", product_type="goods"
            )
        monkeypatch.undo()
        assert _counts(s, org_id) == (0, 0)
        products.handle_create_product(s, ctx, code="OK", name="Ok", product_type="goods")
        assert _counts(s, org_id) == (1, 1)
    finally:
        s.close()


def test_inactive_org_denies_writes_but_allows_reads(db_engine) -> None:
    factory, org_id, ctx = _seed(db_engine)
    s = factory()
    try:
        p = products.handle_create_product(s, ctx, code="IO", name="IO", product_type="goods")[0]
        s.execute(
            text("UPDATE org.organization SET status = 'inactive' WHERE id = :i"), {"i": org_id}
        )
        s.commit()
        for write in (
            lambda: products.handle_create_product(
                s, ctx, code="NEW", name="New", product_type="goods"
            ),
            lambda: products.handle_update_product(s, ctx, product_id=p.id, changes={"name": "X"}),
            lambda: products.handle_set_product_active(s, ctx, product_id=p.id, active=False),
        ):
            with pytest.raises(OrganizationInactiveError):
                write()
            s.rollback()
        assert queries.get_product(s, p.id, org_id) is not None
        assert len(queries.list_products(s, org_id)) == 1
    finally:
        s.close()
