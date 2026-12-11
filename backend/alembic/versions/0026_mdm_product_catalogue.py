"""mdm product catalogue (P2.2)

Revision ID: 0026
Revises: 0025
Create Date: 2026-12-11

Product identity, hierarchical categories, typed attribute definitions, variants
and typed variant attribute values.

Formatting rule for this file: EVERY SQL statement is a single literal (a
triple-quoted block, or one complete line inside _INDEXES). Implicit string
concatenation is forbidden here because it silently glues tokens together
("...product_attribute" + "FOR EACH ROW" becomes product_attributeFOR), which is
exactly the defect that broke the first revision of this migration. Names are
written out in full so they match the ORM metadata exactly (0022-0025 lesson).

Tenant isolation: composite child FKs (organization_id, parent_id) ->
parent(organization_id, id) for category/product/variant/attribute/value, plus
scope-immutability triggers. Permission seed is FROZEN literals (R6): no runtime
catalogue import, no runtime id generator. Grants NOTHING to any role.

Identity vs operations: product_type is goods|service ONLY. Process stage,
inventory condition, ownership, reservation and valuation are NOT product states
(P0.1 D7). Units of measurement are deliberately absent: P2.3 owns UoM (P22-01).

Operator note: after upgrading an existing deployment, re-run the org-admin
bootstrap so org_admin attaches the new mdm:product* capabilities.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0026"
down_revision: str | None = "0025"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CATEGORY = """
CREATE TABLE mdm.product_category (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    code VARCHAR(40) NOT NULL,
    name VARCHAR(255) NOT NULL,
    parent_id UUID,
    status VARCHAR(20) NOT NULL DEFAULT 'active',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deactivated_at TIMESTAMPTZ,
    created_by_id UUID NOT NULL,
    updated_by_id UUID NOT NULL,
    CONSTRAINT pk_product_category PRIMARY KEY (id),
    CONSTRAINT uq_product_category_org_code UNIQUE (organization_id, code),
    CONSTRAINT uq_product_category_org_id UNIQUE (organization_id, id),
    CONSTRAINT ck_product_category_status_allowed CHECK (status IN ('active','inactive')),
    CONSTRAINT ck_product_category_code_format CHECK (code ~ '^[A-Z0-9][A-Z0-9._/-]*$'),
    CONSTRAINT ck_product_category_name_not_empty CHECK (length(name) > 0),
    CONSTRAINT ck_product_category_not_self_parent CHECK (parent_id IS NULL OR parent_id <> id),
    CONSTRAINT fk_product_category_organization FOREIGN KEY (organization_id)
        REFERENCES org.organization (id) ON DELETE RESTRICT,
    CONSTRAINT fk_product_category_parent_org FOREIGN KEY (organization_id, parent_id)
        REFERENCES mdm.product_category (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_product_category_created_by FOREIGN KEY (created_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_product_category_updated_by FOREIGN KEY (updated_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT
)
"""

_PRODUCT = """
CREATE TABLE mdm.product (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    code VARCHAR(40) NOT NULL,
    name VARCHAR(255) NOT NULL,
    name_normalized VARCHAR(255) NOT NULL,
    description VARCHAR(2000),
    product_type VARCHAR(20) NOT NULL,
    category_id UUID,
    brand_name VARCHAR(255),
    barcode VARCHAR(64),
    external_ref VARCHAR(64),
    status VARCHAR(20) NOT NULL DEFAULT 'active',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deactivated_at TIMESTAMPTZ,
    created_by_id UUID NOT NULL,
    updated_by_id UUID NOT NULL,
    CONSTRAINT pk_product PRIMARY KEY (id),
    CONSTRAINT uq_product_org_code UNIQUE (organization_id, code),
    CONSTRAINT uq_product_org_id UNIQUE (organization_id, id),
    CONSTRAINT ck_product_type_allowed CHECK (product_type IN ('goods','service')),
    CONSTRAINT ck_product_status_allowed CHECK (status IN ('active','inactive')),
    CONSTRAINT ck_product_code_format CHECK (code ~ '^[A-Z0-9][A-Z0-9._/-]*$'),
    CONSTRAINT ck_product_name_not_empty CHECK (length(name) > 0),
    CONSTRAINT ck_product_normalized_name_not_empty CHECK (length(name_normalized) > 0),
    CONSTRAINT fk_product_organization FOREIGN KEY (organization_id)
        REFERENCES org.organization (id) ON DELETE RESTRICT,
    CONSTRAINT fk_product_category_org FOREIGN KEY (organization_id, category_id)
        REFERENCES mdm.product_category (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_product_created_by FOREIGN KEY (created_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_product_updated_by FOREIGN KEY (updated_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT
)
"""

_ATTRIBUTE = """
CREATE TABLE mdm.product_attribute (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    code VARCHAR(40) NOT NULL,
    name VARCHAR(255) NOT NULL,
    value_type VARCHAR(20) NOT NULL,
    is_variant_defining BOOLEAN NOT NULL DEFAULT false,
    options JSONB,
    min_value NUMERIC(18,6),
    max_value NUMERIC(18,6),
    is_active BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deactivated_at TIMESTAMPTZ,
    created_by_id UUID NOT NULL,
    updated_by_id UUID NOT NULL,
    CONSTRAINT pk_product_attribute PRIMARY KEY (id),
    CONSTRAINT uq_product_attribute_org_code UNIQUE (organization_id, code),
    CONSTRAINT uq_product_attribute_org_id UNIQUE (organization_id, id),
    CONSTRAINT ck_product_attribute_value_type_allowed
        CHECK (value_type IN ('text','decimal','integer','boolean','enum')),
    CONSTRAINT ck_product_attribute_code_format CHECK (code ~ '^[a-z][a-z0-9_]*$'),
    CONSTRAINT ck_product_attribute_name_not_empty CHECK (length(name) > 0),
    CONSTRAINT ck_product_attribute_options_shape
        CHECK ((value_type = 'enum' AND options IS NOT NULL)
               OR (value_type <> 'enum' AND options IS NULL)),
    CONSTRAINT ck_product_attribute_range_shape
        CHECK (value_type IN ('decimal','integer')
               OR (min_value IS NULL AND max_value IS NULL)),
    CONSTRAINT ck_product_attribute_range_order
        CHECK (min_value IS NULL OR max_value IS NULL OR min_value <= max_value),
    CONSTRAINT fk_product_attribute_organization FOREIGN KEY (organization_id)
        REFERENCES org.organization (id) ON DELETE RESTRICT,
    CONSTRAINT fk_product_attribute_created_by FOREIGN KEY (created_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_product_attribute_updated_by FOREIGN KEY (updated_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT
)
"""

_VARIANT = """
CREATE TABLE mdm.product_variant (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    product_id UUID NOT NULL,
    code VARCHAR(64) NOT NULL,
    name VARCHAR(255),
    combination_key VARCHAR(1000) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deactivated_at TIMESTAMPTZ,
    created_by_id UUID NOT NULL,
    updated_by_id UUID NOT NULL,
    CONSTRAINT pk_product_variant PRIMARY KEY (id),
    CONSTRAINT uq_product_variant_org_code UNIQUE (organization_id, code),
    CONSTRAINT uq_product_variant_org_id UNIQUE (organization_id, id),
    CONSTRAINT uq_product_variant_combination UNIQUE (product_id, combination_key),
    CONSTRAINT ck_product_variant_code_format CHECK (code ~ '^[A-Z0-9][A-Z0-9._/-]*$'),
    CONSTRAINT ck_product_variant_combination_not_empty
        CHECK (length(combination_key) > 0),
    CONSTRAINT fk_product_variant_product_org FOREIGN KEY (organization_id, product_id)
        REFERENCES mdm.product (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_product_variant_organization FOREIGN KEY (organization_id)
        REFERENCES org.organization (id) ON DELETE RESTRICT,
    CONSTRAINT fk_product_variant_created_by FOREIGN KEY (created_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_product_variant_updated_by FOREIGN KEY (updated_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT
)
"""

_VARIANT_ATTRIBUTE = """
CREATE TABLE mdm.product_variant_attribute (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    variant_id UUID NOT NULL,
    attribute_id UUID NOT NULL,
    value_text VARCHAR(255),
    value_decimal NUMERIC(18,6),
    value_integer BIGINT,
    value_boolean BOOLEAN,
    value_enum VARCHAR(40),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_by_id UUID NOT NULL,
    updated_by_id UUID NOT NULL,
    CONSTRAINT pk_product_variant_attribute PRIMARY KEY (id),
    CONSTRAINT uq_product_variant_attribute UNIQUE (variant_id, attribute_id),
    CONSTRAINT ck_product_variant_attribute_single_value
        CHECK ((CASE WHEN value_text IS NOT NULL THEN 1 ELSE 0 END
                + CASE WHEN value_decimal IS NOT NULL THEN 1 ELSE 0 END
                + CASE WHEN value_integer IS NOT NULL THEN 1 ELSE 0 END
                + CASE WHEN value_boolean IS NOT NULL THEN 1 ELSE 0 END
                + CASE WHEN value_enum IS NOT NULL THEN 1 ELSE 0 END) = 1),
    CONSTRAINT fk_product_variant_attribute_variant_org
        FOREIGN KEY (organization_id, variant_id)
        REFERENCES mdm.product_variant (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_product_variant_attribute_attribute_org
        FOREIGN KEY (organization_id, attribute_id)
        REFERENCES mdm.product_attribute (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_product_variant_attribute_organization FOREIGN KEY (organization_id)
        REFERENCES org.organization (id) ON DELETE RESTRICT,
    CONSTRAINT fk_product_variant_attribute_created_by FOREIGN KEY (created_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_product_variant_attribute_updated_by FOREIGN KEY (updated_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT
)
"""

# One complete statement per line. Never split these across lines.
_INDEXES = (
    "CREATE INDEX ix_product_category_organization_id ON mdm.product_category (organization_id)",
    "CREATE INDEX ix_product_category_parent_id ON mdm.product_category (parent_id)",
    "CREATE INDEX ix_product_org_name ON mdm.product (organization_id, name)",
    "CREATE INDEX ix_product_org_normalized_name ON mdm.product (organization_id, name_normalized)",
    "CREATE INDEX ix_product_category_id ON mdm.product (category_id)",
    "CREATE UNIQUE INDEX uq_product_org_external_ref ON mdm.product (organization_id, external_ref) WHERE external_ref IS NOT NULL",  # noqa: E501
    "CREATE INDEX ix_product_org_barcode ON mdm.product (organization_id, barcode) WHERE barcode IS NOT NULL",  # noqa: E501
    "CREATE INDEX ix_product_attribute_organization_id ON mdm.product_attribute (organization_id)",
    "CREATE INDEX ix_product_variant_product_id ON mdm.product_variant (product_id)",
    "CREATE INDEX ix_product_variant_organization_id ON mdm.product_variant (organization_id)",
    "CREATE INDEX ix_product_variant_attribute_variant_id ON mdm.product_variant_attribute (variant_id)",  # noqa: E501
    "CREATE INDEX ix_product_variant_attribute_attribute_id ON mdm.product_variant_attribute (attribute_id)",  # noqa: E501
)

_PRODUCT_IMMUTABLE = """
CREATE FUNCTION mdm.fn_product_immutable() RETURNS trigger AS $fn$
BEGIN
    IF NEW.organization_id IS DISTINCT FROM OLD.organization_id THEN
        RAISE EXCEPTION 'mdm.product_organization_immutable' USING ERRCODE = '23514';
    END IF;
    IF NEW.product_type IS DISTINCT FROM OLD.product_type THEN
        RAISE EXCEPTION 'mdm.product_type_immutable' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END
$fn$ LANGUAGE plpgsql;
"""

# Cycle + depth backstop. Hierarchy mutations serialize on an organization-scoped
# advisory lock in the application layer (ADR-022 D5 precedent), so this walk
# observes a stable chain. max 7 ancestors => 8 levels including the node.
_CATEGORY_GUARD = """
CREATE FUNCTION mdm.fn_product_category_guard() RETURNS trigger AS $fn$
DECLARE
    cursor_id uuid;
    depth integer := 0;
BEGIN
    IF TG_OP = 'UPDATE' AND NEW.organization_id IS DISTINCT FROM OLD.organization_id THEN
        RAISE EXCEPTION 'mdm.product_category_organization_immutable' USING ERRCODE = '23514';
    END IF;
    IF NEW.parent_id IS NOT NULL THEN
        IF NEW.parent_id = NEW.id THEN
            RAISE EXCEPTION 'mdm.product_category_cycle' USING ERRCODE = '23514';
        END IF;
        cursor_id := NEW.parent_id;
        WHILE cursor_id IS NOT NULL LOOP
            depth := depth + 1;
            IF depth > 7 THEN
                RAISE EXCEPTION 'mdm.product_category_depth_exceeded' USING ERRCODE = '23514';
            END IF;
            IF cursor_id = NEW.id THEN
                RAISE EXCEPTION 'mdm.product_category_cycle' USING ERRCODE = '23514';
            END IF;
            SELECT parent_id INTO cursor_id
                FROM mdm.product_category
                WHERE id = cursor_id AND organization_id = NEW.organization_id;
        END LOOP;
    END IF;
    RETURN NEW;
END
$fn$ LANGUAGE plpgsql;
"""

# Attribute identity is immutable because combination_key embeds code, and stored
# values depend on value_type / is_variant_defining. Enum options are APPEND-ONLY
# so persisted values can never be invalidated.
_ATTRIBUTE_GUARD = """
CREATE FUNCTION mdm.fn_product_attribute_guard() RETURNS trigger AS $fn$
DECLARE
    old_code text;
BEGIN
    IF TG_OP = 'UPDATE' THEN
        IF NEW.organization_id IS DISTINCT FROM OLD.organization_id
           OR NEW.code IS DISTINCT FROM OLD.code
           OR NEW.value_type IS DISTINCT FROM OLD.value_type
           OR NEW.is_variant_defining IS DISTINCT FROM OLD.is_variant_defining THEN
            RAISE EXCEPTION 'mdm.product_attribute_identity_immutable' USING ERRCODE = '23514';
        END IF;
        IF OLD.options IS NOT NULL THEN
            FOR old_code IN SELECT o->>'code' FROM jsonb_array_elements(OLD.options) o LOOP
                IF NOT EXISTS (
                    SELECT 1 FROM jsonb_array_elements(NEW.options) n
                    WHERE n->>'code' = old_code
                ) THEN
                    RAISE EXCEPTION 'mdm.product_attribute_option_removed' USING ERRCODE = '23514';
                END IF;
            END LOOP;
        END IF;
    END IF;
    RETURN NEW;
END
$fn$ LANGUAGE plpgsql;
"""

_VARIANT_IMMUTABLE = """
CREATE FUNCTION mdm.fn_product_variant_immutable() RETURNS trigger AS $fn$
BEGIN
    IF NEW.organization_id IS DISTINCT FROM OLD.organization_id
       OR NEW.product_id IS DISTINCT FROM OLD.product_id THEN
        RAISE EXCEPTION 'mdm.product_variant_scope_immutable' USING ERRCODE = '23514';
    END IF;
    IF NEW.combination_key IS DISTINCT FROM OLD.combination_key THEN
        RAISE EXCEPTION 'mdm.product_variant_combination_immutable' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END
$fn$ LANGUAGE plpgsql;
"""

# Typed-value enforcement + defining-attribute immutability. The definition read
# needs no row lock: value_type / is_variant_defining / code are immutable and
# options only widen, both enforced by fn_product_attribute_guard.
_VALUE_GUARD = """
CREATE FUNCTION mdm.fn_product_variant_attribute_guard() RETURNS trigger AS $fn$
DECLARE
    d record;
BEGIN
    IF TG_OP = 'DELETE' THEN
        SELECT value_type, is_variant_defining INTO d
            FROM mdm.product_attribute WHERE id = OLD.attribute_id;
        IF FOUND AND d.is_variant_defining THEN
            RAISE EXCEPTION 'mdm.variant_defining_attribute_immutable' USING ERRCODE = '23514';
        END IF;
        RETURN OLD;
    END IF;
    IF TG_OP = 'UPDATE' THEN
        IF NEW.organization_id IS DISTINCT FROM OLD.organization_id
           OR NEW.variant_id IS DISTINCT FROM OLD.variant_id
           OR NEW.attribute_id IS DISTINCT FROM OLD.attribute_id THEN
            RAISE EXCEPTION 'mdm.variant_attribute_scope_immutable' USING ERRCODE = '23514';
        END IF;
    END IF;
    SELECT value_type, is_variant_defining, options INTO d
        FROM mdm.product_attribute WHERE id = NEW.attribute_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'mdm.variant_attribute_definition_missing' USING ERRCODE = '23514';
    END IF;
    IF TG_OP = 'UPDATE' AND d.is_variant_defining THEN
        IF NEW.value_text IS DISTINCT FROM OLD.value_text
           OR NEW.value_decimal IS DISTINCT FROM OLD.value_decimal
           OR NEW.value_integer IS DISTINCT FROM OLD.value_integer
           OR NEW.value_boolean IS DISTINCT FROM OLD.value_boolean
           OR NEW.value_enum IS DISTINCT FROM OLD.value_enum THEN
            RAISE EXCEPTION 'mdm.variant_defining_attribute_immutable' USING ERRCODE = '23514';
        END IF;
    END IF;
    IF (d.value_type = 'text' AND NEW.value_text IS NULL)
       OR (d.value_type = 'decimal' AND NEW.value_decimal IS NULL)
       OR (d.value_type = 'integer' AND NEW.value_integer IS NULL)
       OR (d.value_type = 'boolean' AND NEW.value_boolean IS NULL)
       OR (d.value_type = 'enum' AND NEW.value_enum IS NULL) THEN
        RAISE EXCEPTION 'mdm.variant_attribute_type_mismatch' USING ERRCODE = '23514';
    END IF;
    IF d.value_type = 'enum' AND NOT EXISTS (
        SELECT 1 FROM jsonb_array_elements(d.options) o WHERE o->>'code' = NEW.value_enum
    ) THEN
        RAISE EXCEPTION 'mdm.variant_attribute_option_invalid' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END
$fn$ LANGUAGE plpgsql;
"""

# Each trigger statement is its own literal. This is the shape that broke the
# previous revision when it was written as two adjacent string fragments.
_TRIGGERS = (
    """
CREATE TRIGGER tg_product_immutable BEFORE UPDATE ON mdm.product
FOR EACH ROW EXECUTE FUNCTION mdm.fn_product_immutable()
""",
    """
CREATE TRIGGER tg_product_category_guard BEFORE INSERT OR UPDATE ON mdm.product_category
FOR EACH ROW EXECUTE FUNCTION mdm.fn_product_category_guard()
""",
    """
CREATE TRIGGER tg_product_attribute_guard BEFORE INSERT OR UPDATE ON mdm.product_attribute
FOR EACH ROW EXECUTE FUNCTION mdm.fn_product_attribute_guard()
""",
    """
CREATE TRIGGER tg_product_variant_immutable BEFORE UPDATE ON mdm.product_variant
FOR EACH ROW EXECUTE FUNCTION mdm.fn_product_variant_immutable()
""",
    """
CREATE TRIGGER tg_product_variant_attribute_guard
BEFORE INSERT OR UPDATE OR DELETE ON mdm.product_variant_attribute
FOR EACH ROW EXECUTE FUNCTION mdm.fn_product_variant_attribute_guard()
""",
)

# Frozen RFC 9562 version-7 shaped constants. Descriptions MUST match
# mdm/application/product_permissions.py (contract test pins both).
_PERMISSIONS: tuple[tuple[str, str, str], ...] = (
    (
        "01936f00-0000-7000-8000-0000000001c1",
        "mdm:products.read",
        "List and view products, categories, attributes and variants.",
    ),
    ("01936f00-0000-7000-8000-0000000001c2", "mdm:products.create", "Create a product record."),
    (
        "01936f00-0000-7000-8000-0000000001c3",
        "mdm:products.update",
        "Update product fields and reactivate a product.",
    ),
    ("01936f00-0000-7000-8000-0000000001c4", "mdm:products.deactivate", "Deactivate a product."),
    (
        "01936f00-0000-7000-8000-0000000001c5",
        "mdm:product_categories.manage",
        "Create and manage product categories and their hierarchy.",
    ),
    (
        "01936f00-0000-7000-8000-0000000001c6",
        "mdm:product_variants.manage",
        "Create and manage product variants.",
    ),
    (
        "01936f00-0000-7000-8000-0000000001c7",
        "mdm:product_attributes.manage",
        "Create and manage product attribute definitions.",
    ),
)


def upgrade() -> None:
    op.execute(sa.text(_CATEGORY))
    op.execute(sa.text(_PRODUCT))
    op.execute(sa.text(_ATTRIBUTE))
    op.execute(sa.text(_VARIANT))
    op.execute(sa.text(_VARIANT_ATTRIBUTE))
    for stmt in _INDEXES:
        op.execute(sa.text(stmt))
    op.execute(sa.text(_PRODUCT_IMMUTABLE))
    op.execute(sa.text(_CATEGORY_GUARD))
    op.execute(sa.text(_ATTRIBUTE_GUARD))
    op.execute(sa.text(_VARIANT_IMMUTABLE))
    op.execute(sa.text(_VALUE_GUARD))
    for stmt in _TRIGGERS:
        op.execute(sa.text(stmt))
    bind = op.get_bind()
    insert = sa.text("""
    INSERT INTO iam.permission (id, code, module, description)
    VALUES (:id, :code, :module, :description) ON CONFLICT (code) DO NOTHING
    """)
    for identifier, code, description in _PERMISSIONS:
        bind.execute(
            insert,
            {"id": identifier, "code": code, "module": "mdm", "description": description},
        )


def downgrade() -> None:
    bind = op.get_bind()
    # RESTRICT on fk_role_permission_permission blocks this while roles still
    # reference the capabilities. Intentional: remove grants first (0004 pattern).
    for _, code, _ in _PERMISSIONS:
        bind.execute(sa.text("DELETE FROM iam.permission WHERE code = :code"), {"code": code})
    op.execute(
        sa.text(
            "DROP TRIGGER IF EXISTS tg_product_variant_attribute_guard ON mdm.product_variant_attribute"  # noqa: E501
        )
    )
    op.execute(sa.text("DROP FUNCTION IF EXISTS mdm.fn_product_variant_attribute_guard()"))
    op.execute(
        sa.text("DROP TRIGGER IF EXISTS tg_product_variant_immutable ON mdm.product_variant")
    )
    op.execute(sa.text("DROP FUNCTION IF EXISTS mdm.fn_product_variant_immutable()"))
    op.execute(
        sa.text("DROP TRIGGER IF EXISTS tg_product_attribute_guard ON mdm.product_attribute")
    )
    op.execute(sa.text("DROP FUNCTION IF EXISTS mdm.fn_product_attribute_guard()"))
    op.execute(sa.text("DROP TRIGGER IF EXISTS tg_product_category_guard ON mdm.product_category"))
    op.execute(sa.text("DROP FUNCTION IF EXISTS mdm.fn_product_category_guard()"))
    op.execute(sa.text("DROP TRIGGER IF EXISTS tg_product_immutable ON mdm.product"))
    op.execute(sa.text("DROP FUNCTION IF EXISTS mdm.fn_product_immutable()"))
    op.execute(sa.text("DROP TABLE mdm.product_variant_attribute"))
    op.execute(sa.text("DROP TABLE mdm.product_variant"))
    op.execute(sa.text("DROP TABLE mdm.product_attribute"))
    op.execute(sa.text("DROP TABLE mdm.product"))
    op.execute(sa.text("DROP TABLE mdm.product_category"))
    # The mdm schema is NOT dropped: migration 0025 owns it and still holds the
    # party tables. Dropping it here would destroy P2.1 on downgrade.
