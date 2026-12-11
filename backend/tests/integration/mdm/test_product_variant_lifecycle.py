# P2.2 attributes + variants: typing, immutability, duplicate combinations.
from __future__ import annotations

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError, ProgrammingError

from pyrb.modules.iam.application.auth_service import hash_password
from pyrb.modules.iam.application.authorization import AuthorizationContext
from pyrb.modules.iam.infrastructure.models import User
from pyrb.modules.mdm.application import product_permissions as perms
from pyrb.modules.mdm.application.commands import attributes, products, variants
from pyrb.modules.mdm.application.product_errors import (
    AttributeValueInvalidError,
    ProductInactiveError,
    VariantConflictError,
    VariantInvalidError,
)
from pyrb.modules.mdm.infrastructure.product_models import ProductVariant
from pyrb.modules.org.infrastructure.models import Organization
from pyrb.platform.audit.catalogue import MDM_PRODUCT_VARIANT_CREATED
from pyrb.platform.audit.models import AuditEvent
from pyrb.platform.db import create_session_factory
from pyrb.platform.ids import uuid7

pytestmark = pytest.mark.db
ALL = frozenset(code for code, _ in perms.PERMISSIONS)


def _seed(db_engine):
    factory = create_session_factory(db_engine)
    s = factory()
    try:
        org = Organization(id=uuid7(), code=f"pv-{uuid7()}", name="PV", status="active")
        s.add(org)
        s.commit()
        actor = User(
            id=uuid7(),
            login_identity=f"pv-{uuid7()}@example.com",
            password_hash=hash_password("pv-password"),
            display_name="PV",
            is_active=True,
        )
        s.add(actor)
        s.commit()
        ctx = AuthorizationContext(user_id=actor.id, org_id=org.id, permissions=ALL)
        product = products.handle_create_product(
            s, ctx, code="RICE", name="Rice", product_type="goods"
        )[0]
        process = attributes.handle_create_attribute(
            s,
            ctx,
            code="process",
            name="Processing",
            value_type="enum",
            is_variant_defining=True,
            options=[{"code": "raw"}, {"code": "steam"}, {"code": "sella"}],
        )
        grade = attributes.handle_create_attribute(
            s,
            ctx,
            code="grade",
            name="Grade",
            value_type="text",
            is_variant_defining=True,
        )
        broken = attributes.handle_create_attribute(
            s,
            ctx,
            code="broken_pct",
            name="Broken %",
            value_type="decimal",
            min_value="0",
            max_value="100",
        )
        note = attributes.handle_create_attribute(
            s, ctx, code="note", name="Note", value_type="text"
        )
        return factory, org.id, ctx, product.id, process.id, grade.id, broken.id, note.id
    finally:
        s.close()


def test_variant_creation_dedupe_and_immutability(db_engine) -> None:
    factory, org_id, ctx, pid, process, grade, broken, note = _seed(db_engine)
    s = factory()
    try:
        v = variants.handle_create_variant(
            s,
            ctx,
            product_id=pid,
            code="rice-sella-a",
            attributes=[
                {"attribute_id": process, "value": "sella"},
                {"attribute_id": grade, "value": "A"},
                {"attribute_id": broken, "value": "5.00"},
            ],
        )
        assert v.combination_key == "grade=a|process=sella"
        assert (
            s.execute(
                select(func.count())
                .select_from(AuditEvent)
                .where(
                    AuditEvent.org_id == org_id, AuditEvent.action == MDM_PRODUCT_VARIANT_CREATED
                )
            ).scalar_one()
            == 1
        )
        # Same combination, different code -> conflict (order-independent).
        with pytest.raises(VariantConflictError):
            variants.handle_create_variant(
                s,
                ctx,
                product_id=pid,
                code="rice-sella-a2",
                attributes=[
                    {"attribute_id": grade, "value": "a"},
                    {"attribute_id": process, "value": "SELLA"},
                ],
            )
        # Different combination -> allowed.
        other = variants.handle_create_variant(
            s,
            ctx,
            product_id=pid,
            code="rice-steam-a",
            attributes=[
                {"attribute_id": process, "value": "steam"},
                {"attribute_id": grade, "value": "A"},
            ],
        )
        assert other.id != v.id
        # Descriptive value may change; defining value may not.
        variants.handle_update_variant(
            s,
            ctx,
            product_id=pid,
            variant_id=v.id,
            changes={"attributes": [{"attribute_id": note, "value": "batch note"}]},
        )
        with pytest.raises(VariantInvalidError):
            variants.handle_update_variant(
                s,
                ctx,
                product_id=pid,
                variant_id=v.id,
                changes={"attributes": [{"attribute_id": process, "value": "raw"}]},
            )
        s.rollback()
        # No defining attribute -> not a variant.
        with pytest.raises(VariantInvalidError):
            variants.handle_create_variant(
                s,
                ctx,
                product_id=pid,
                code="rice-nodef",
                attributes=[{"attribute_id": note, "value": "x"}],
            )
        s.rollback()
    finally:
        s.close()


def test_attribute_value_typing_and_range_are_enforced(db_engine) -> None:
    factory, org_id, ctx, pid, process, grade, broken, _note = _seed(db_engine)
    s = factory()
    try:
        with pytest.raises(AttributeValueInvalidError):
            variants.handle_create_variant(
                s,
                ctx,
                product_id=pid,
                code="bad-enum",
                attributes=[{"attribute_id": process, "value": "golden"}],
            )
        s.rollback()
        with pytest.raises(AttributeValueInvalidError):
            variants.handle_create_variant(
                s,
                ctx,
                product_id=pid,
                code="bad-range",
                attributes=[
                    {"attribute_id": grade, "value": "A"},
                    {"attribute_id": broken, "value": "101"},
                ],
            )
        s.rollback()
        assert (
            s.execute(
                select(func.count())
                .select_from(ProductVariant)
                .where(ProductVariant.organization_id == org_id)
            ).scalar_one()
            == 0
        )
    finally:
        s.close()


def test_option_append_only_and_type_immutability_at_db_layer(db_engine) -> None:
    factory, _org_id, ctx, _pid, process, _grade, _broken, _note = _seed(db_engine)
    s = factory()
    try:
        attributes.handle_update_attribute(
            s, ctx, attribute_id=process, changes={"options": [{"code": "golden"}]}
        )
        with pytest.raises((IntegrityError, ProgrammingError)):
            s.execute(
                text("UPDATE mdm.product_attribute SET options = '[]'::jsonb WHERE id = :i"),
                {"i": process},
            )
        s.rollback()
        with pytest.raises((IntegrityError, ProgrammingError)):
            s.execute(
                text("UPDATE mdm.product_attribute SET value_type = 'text' WHERE id = :i"),
                {"i": process},
            )
        s.rollback()
        with pytest.raises((IntegrityError, ProgrammingError)):
            s.execute(
                text("UPDATE mdm.product_attribute SET is_variant_defining = false WHERE id = :i"),
                {"i": process},
            )
        s.rollback()
    finally:
        s.close()


def test_inactive_product_blocks_variant_operations(db_engine) -> None:
    factory, _org_id, ctx, pid, _process, grade, _broken, _note = _seed(db_engine)
    s = factory()
    try:
        v = variants.handle_create_variant(
            s,
            ctx,
            product_id=pid,
            code="v1",
            attributes=[{"attribute_id": grade, "value": "A"}],
        )
        products.handle_set_product_active(s, ctx, product_id=pid, active=False)
        with pytest.raises(ProductInactiveError):
            variants.handle_create_variant(
                s,
                ctx,
                product_id=pid,
                code="v2",
                attributes=[{"attribute_id": grade, "value": "B"}],
            )
        s.rollback()
        with pytest.raises(ProductInactiveError):
            variants.handle_set_variant_active(
                s, ctx, product_id=pid, variant_id=v.id, active=False
            )
        s.rollback()
    finally:
        s.close()
