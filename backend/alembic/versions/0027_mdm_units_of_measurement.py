"""mdm units of measurement and conversions (P2.3)

Revision ID: 0027
Revises: 0026
Create Date: 2026-12-11

Formatting rule (0026 lesson): every SQL statement is a SINGLE literal.
Implicit string concatenation is forbidden in this file. Physical Python
lines are kept within 100 characters so ruff E501 passes without noqa
comments inside SQL strings.

Design: organization-owned units only (ADR-014 tenancy; no shared rows).
The standard SI catalogue lives in application code and is materialized per
organization by an explicit idempotent provisioning command. MAUND is NOT
seeded: its factor is an [O] business decision each organization records
explicitly (P0.1 rule 26). Factors are NUMERIC(24,12) (P23-01 deviation from
the (18,6) rate ladder: definitional constants must hold the exact historical
maund 37.32417216 and SI micro prefixes without truncation).

Immutability: unit code/dimension/factor/canonical/system flags are immutable
forever; canonical units cannot be deactivated; packaging factors are
immutable with history preserved via soft-deactivation plus a partial unique
active-pair index. Permission seed is FROZEN literals (R6). Grants NOTHING.

Operator note: after upgrade, re-run scripts/provision_ci_roles.py (mdm
grants already listed) and the org-admin bootstrap; then an org admin calls
POST /api/v1/mdm/units/provision-standard to materialize the SI catalogue.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0027"
down_revision: str | None = "0026"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_UNIT = """
CREATE TABLE mdm.unit_of_measure (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    code VARCHAR(20) NOT NULL,
    name VARCHAR(255) NOT NULL,
    symbol VARCHAR(12),
    dimension_code VARCHAR(20) NOT NULL,
    factor_to_canonical NUMERIC(24,12) NOT NULL,
    is_canonical BOOLEAN NOT NULL DEFAULT false,
    is_system_defined BOOLEAN NOT NULL DEFAULT false,
    is_active BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deactivated_at TIMESTAMPTZ,
    created_by_id UUID NOT NULL,
    updated_by_id UUID NOT NULL,
    CONSTRAINT pk_unit_of_measure PRIMARY KEY (id),
    CONSTRAINT uq_unit_org_code UNIQUE (organization_id, code),
    CONSTRAINT uq_unit_org_id UNIQUE (organization_id, id),
    CONSTRAINT ck_unit_of_measure_dimension_allowed
        CHECK (dimension_code IN
               ('mass','length','area','volume','count','time')),
    CONSTRAINT ck_unit_of_measure_code_format
        CHECK (code ~ '^[A-Z0-9][A-Z0-9._/-]*$'),
    CONSTRAINT ck_unit_of_measure_name_not_empty
        CHECK (length(name) > 0),
    CONSTRAINT ck_unit_of_measure_factor_positive
        CHECK (factor_to_canonical > 0
               AND factor_to_canonical < 1000000000000),
    CONSTRAINT ck_unit_of_measure_canonical_factor
        CHECK (NOT is_canonical OR factor_to_canonical = 1),
    CONSTRAINT ck_unit_of_measure_canonical_system
        CHECK (NOT is_canonical OR is_system_defined),
    CONSTRAINT fk_unit_organization FOREIGN KEY (organization_id)
        REFERENCES org.organization (id) ON DELETE RESTRICT,
    CONSTRAINT fk_unit_created_by FOREIGN KEY (created_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_unit_updated_by FOREIGN KEY (updated_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT
)
"""

_PRODUCT_UNIT = """
CREATE TABLE mdm.product_unit (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    product_id UUID NOT NULL,
    unit_id UUID NOT NULL,
    is_base BOOLEAN NOT NULL DEFAULT false,
    is_active BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deactivated_at TIMESTAMPTZ,
    created_by_id UUID NOT NULL,
    updated_by_id UUID NOT NULL,
    CONSTRAINT pk_product_unit PRIMARY KEY (id),
    CONSTRAINT uq_product_unit_pair UNIQUE (product_id, unit_id),
    CONSTRAINT ck_product_unit_base_active CHECK (NOT is_base OR is_active),
    CONSTRAINT fk_product_unit_product_org
        FOREIGN KEY (organization_id, product_id)
        REFERENCES mdm.product (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_product_unit_unit_org
        FOREIGN KEY (organization_id, unit_id)
        REFERENCES mdm.unit_of_measure (organization_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_product_unit_organization FOREIGN KEY (organization_id)
        REFERENCES org.organization (id) ON DELETE RESTRICT,
    CONSTRAINT fk_product_unit_created_by FOREIGN KEY (created_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_product_unit_updated_by FOREIGN KEY (updated_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT
)
"""

_PRODUCT_CONVERSION = """
CREATE TABLE mdm.product_unit_conversion (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    product_id UUID NOT NULL,
    from_unit_id UUID NOT NULL,
    to_unit_id UUID NOT NULL,
    factor NUMERIC(24,12) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deactivated_at TIMESTAMPTZ,
    created_by_id UUID NOT NULL,
    updated_by_id UUID NOT NULL,
    CONSTRAINT pk_product_unit_conversion PRIMARY KEY (id),
    CONSTRAINT ck_product_unit_conversion_distinct
        CHECK (from_unit_id <> to_unit_id),
    CONSTRAINT ck_product_unit_conversion_factor_positive
        CHECK (factor > 0 AND factor < 1000000000000),
    CONSTRAINT fk_product_unit_conversion_product_org
        FOREIGN KEY (organization_id, product_id)
        REFERENCES mdm.product (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_product_unit_conversion_from_org
        FOREIGN KEY (organization_id, from_unit_id)
        REFERENCES mdm.unit_of_measure (organization_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_product_unit_conversion_to_org
        FOREIGN KEY (organization_id, to_unit_id)
        REFERENCES mdm.unit_of_measure (organization_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_product_unit_conversion_organization
        FOREIGN KEY (organization_id)
        REFERENCES org.organization (id) ON DELETE RESTRICT,
    CONSTRAINT fk_product_unit_conversion_created_by
        FOREIGN KEY (created_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_product_unit_conversion_updated_by
        FOREIGN KEY (updated_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT
)
"""

_INDEXES = (
    """
CREATE INDEX ix_unit_org_dimension
    ON mdm.unit_of_measure (organization_id, dimension_code)
""",
    """
CREATE UNIQUE INDEX uq_unit_canonical_per_dimension
    ON mdm.unit_of_measure (organization_id, dimension_code)
    WHERE is_canonical
""",
    """
CREATE INDEX ix_product_unit_organization_id
    ON mdm.product_unit (organization_id)
""",
    """
CREATE INDEX ix_product_unit_product_id
    ON mdm.product_unit (product_id)
""",
    """
CREATE INDEX ix_product_unit_unit_id
    ON mdm.product_unit (unit_id)
""",
    """
CREATE UNIQUE INDEX uq_product_unit_active_base
    ON mdm.product_unit (product_id)
    WHERE is_base AND is_active
""",
    """
CREATE INDEX ix_product_unit_conversion_organization_id
    ON mdm.product_unit_conversion (organization_id)
""",
    """
CREATE INDEX ix_product_unit_conversion_product_id
    ON mdm.product_unit_conversion (product_id)
""",
    """
CREATE INDEX ix_product_unit_conversion_from_unit_id
    ON mdm.product_unit_conversion (from_unit_id)
""",
    """
CREATE INDEX ix_product_unit_conversion_to_unit_id
    ON mdm.product_unit_conversion (to_unit_id)
""",
    """
CREATE UNIQUE INDEX uq_product_unit_conversion_active_pair
    ON mdm.product_unit_conversion (product_id, from_unit_id, to_unit_id)
    WHERE is_active
""",
)

_UNIT_GUARD = """
CREATE FUNCTION mdm.fn_unit_guard() RETURNS trigger AS $fn$
BEGIN
    IF TG_OP = 'UPDATE' THEN
        IF NEW.organization_id IS DISTINCT FROM OLD.organization_id
           OR NEW.code IS DISTINCT FROM OLD.code
           OR NEW.dimension_code IS DISTINCT FROM OLD.dimension_code
           OR NEW.factor_to_canonical IS DISTINCT FROM OLD.factor_to_canonical
           OR NEW.is_canonical IS DISTINCT FROM OLD.is_canonical
           OR NEW.is_system_defined IS DISTINCT FROM OLD.is_system_defined THEN
            RAISE EXCEPTION 'mdm.unit_definition_immutable'
                USING ERRCODE = '23514';
        END IF;
        IF OLD.is_canonical AND NOT NEW.is_active THEN
            RAISE EXCEPTION 'mdm.unit_canonical_protected'
                USING ERRCODE = '23514';
        END IF;
    END IF;
    RETURN NEW;
END
$fn$ LANGUAGE plpgsql;
"""

_PRODUCT_UNIT_GUARD = """
CREATE FUNCTION mdm.fn_product_unit_guard() RETURNS trigger AS $fn$
DECLARE
    base_dim text;
    new_dim text;
BEGIN
    IF TG_OP = 'UPDATE' THEN
        IF NEW.organization_id IS DISTINCT FROM OLD.organization_id
           OR NEW.product_id IS DISTINCT FROM OLD.product_id
           OR NEW.unit_id IS DISTINCT FROM OLD.unit_id THEN
            RAISE EXCEPTION 'mdm.product_unit_scope_immutable'
                USING ERRCODE = '23514';
        END IF;
    END IF;

    IF NEW.is_active THEN
        SELECT u.dimension_code INTO new_dim
            FROM mdm.unit_of_measure u
            WHERE u.id = NEW.unit_id;

        SELECT u.dimension_code INTO base_dim
            FROM mdm.product_unit pu
            JOIN mdm.unit_of_measure u ON u.id = pu.unit_id
            WHERE pu.product_id = NEW.product_id
              AND pu.is_base AND pu.is_active
              AND pu.id <> NEW.id;

        IF base_dim IS NOT NULL AND new_dim IS DISTINCT FROM base_dim THEN
            RAISE EXCEPTION 'mdm.product_unit_dimension_mismatch'
                USING ERRCODE = '23514';
        END IF;

        IF NEW.is_base AND EXISTS (
            SELECT 1
                FROM mdm.product_unit pu
                JOIN mdm.unit_of_measure u ON u.id = pu.unit_id
                WHERE pu.product_id = NEW.product_id
                  AND pu.is_active
                  AND u.dimension_code IS DISTINCT FROM new_dim
        ) THEN
            RAISE EXCEPTION 'mdm.product_unit_dimension_mismatch'
                USING ERRCODE = '23514';
        END IF;
    END IF;

    RETURN NEW;
END
$fn$ LANGUAGE plpgsql;
"""

_CONVERSION_GUARD = """
CREATE FUNCTION mdm.fn_product_unit_conversion_guard() RETURNS trigger AS $fn$
BEGIN
    IF TG_OP = 'UPDATE' THEN
        IF NEW.organization_id IS DISTINCT FROM OLD.organization_id
           OR NEW.product_id IS DISTINCT FROM OLD.product_id
           OR NEW.from_unit_id IS DISTINCT FROM OLD.from_unit_id
           OR NEW.to_unit_id IS DISTINCT FROM OLD.to_unit_id
           OR NEW.factor IS DISTINCT FROM OLD.factor THEN
            RAISE EXCEPTION 'mdm.product_conversion_definition_immutable'
                USING ERRCODE = '23514';
        END IF;
    END IF;
    RETURN NEW;
END
$fn$ LANGUAGE plpgsql;
"""

_TRIGGERS = (
    """
CREATE TRIGGER tg_unit_guard BEFORE INSERT OR UPDATE ON mdm.unit_of_measure
FOR EACH ROW EXECUTE FUNCTION mdm.fn_unit_guard()
""",
    """
CREATE TRIGGER tg_product_unit_guard
BEFORE INSERT OR UPDATE ON mdm.product_unit
FOR EACH ROW EXECUTE FUNCTION mdm.fn_product_unit_guard()
""",
    """
CREATE TRIGGER tg_product_unit_conversion_guard
BEFORE INSERT OR UPDATE ON mdm.product_unit_conversion
FOR EACH ROW EXECUTE FUNCTION mdm.fn_product_unit_conversion_guard()
""",
)

_DROP_TRIGGERS = (
    """
DROP TRIGGER IF EXISTS tg_product_unit_conversion_guard
ON mdm.product_unit_conversion
""",
    """
DROP TRIGGER IF EXISTS tg_product_unit_guard
ON mdm.product_unit
""",
    """
DROP TRIGGER IF EXISTS tg_unit_guard
ON mdm.unit_of_measure
""",
)

_DROP_FUNCTIONS = (
    "DROP FUNCTION IF EXISTS mdm.fn_product_unit_conversion_guard()",
    "DROP FUNCTION IF EXISTS mdm.fn_product_unit_guard()",
    "DROP FUNCTION IF EXISTS mdm.fn_unit_guard()",
)

_DROP_TABLES = (
    "DROP TABLE mdm.product_unit_conversion",
    "DROP TABLE mdm.product_unit",
    "DROP TABLE mdm.unit_of_measure",
)

# Frozen RFC 9562 version-7 shaped constants. Descriptions MUST match
# mdm/application/uom_permissions.py (contract test pins both).
_PERMISSIONS: tuple[tuple[str, str, str], ...] = (
    (
        "01936f00-0000-7000-8000-0000000001d1",
        "mdm:units.read",
        "List dimensions and units and perform unit conversions.",
    ),
    (
        "01936f00-0000-7000-8000-0000000001d2",
        "mdm:units.manage",
        "Provision standard units and manage organization-defined units.",
    ),
    (
        "01936f00-0000-7000-8000-0000000001d3",
        "mdm:product_units.manage",
        "Manage product unit assignments and the product base unit.",
    ),
    (
        "01936f00-0000-7000-8000-0000000001d4",
        "mdm:product_conversions.manage",
        "Manage product-specific packaging conversions.",
    ),
)


def upgrade() -> None:
    op.execute(sa.text(_UNIT))
    op.execute(sa.text(_PRODUCT_UNIT))
    op.execute(sa.text(_PRODUCT_CONVERSION))
    for stmt in _INDEXES:
        op.execute(sa.text(stmt))
    op.execute(sa.text(_UNIT_GUARD))
    op.execute(sa.text(_PRODUCT_UNIT_GUARD))
    op.execute(sa.text(_CONVERSION_GUARD))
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
    # RESTRICT blocks while roles reference the capabilities (0004 pattern).
    for _, code, _ in _PERMISSIONS:
        bind.execute(sa.text("DELETE FROM iam.permission WHERE code = :code"), {"code": code})

    for stmt in _DROP_TRIGGERS:
        op.execute(sa.text(stmt))
    for stmt in _DROP_FUNCTIONS:
        op.execute(sa.text(stmt))
    for stmt in _DROP_TABLES:
        op.execute(sa.text(stmt))
    # The mdm schema is NOT dropped: 0025/0026 own party/product tables.
