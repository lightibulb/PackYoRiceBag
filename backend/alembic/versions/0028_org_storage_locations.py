"""org storage locations (P2.4)

Revision ID: 0028
Revises: 0027
Create Date: 2026-12-11

Extends the accepted P1.3 hierarchy Organization -> Branch -> Warehouse with a
configurable physical storage-location tree. Warehouse columns, commands, DTOs
and APIs are NOT changed (P24-04); only a composite-FK target unique is added.

Formatting rule (0026/0027 lesson): every SQL statement is a SINGLE literal and
every physical line stays within 100 characters, so no noqa is needed and no
implicit concatenation can glue SQL tokens together.

Hierarchy: adjacency list. Two composite self-FKs enforce same-organization AND
same-warehouse parents at the database layer. A BEFORE trigger enforces scope /
type immutability, active warehouse on insert/reactivation, active parent,
non-leaf parent, self-parent, cycles and a depth cap (7 ancestors = 8 levels).
Application hierarchy mutations serialize on an organization-scoped advisory
transaction lock; the trigger is the backstop.

Physical location is NOT inventory: no quantity, ownership, custody, reservation,
valuation or process stage is stored here (P0.1 D7). Capacity is deliberately
absent (P24-03): a capacity unit FK would create an org -> mdm module cycle.

Permission seed is FROZEN literals (R6). Grants NOTHING to any role.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0028"
down_revision: str | None = "0027"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_WAREHOUSE_UNIQUE = """
ALTER TABLE org.warehouse
    ADD CONSTRAINT uq_warehouse_org_id UNIQUE (organization_id, id)
"""

_LOCATION = """
CREATE TABLE org.storage_location (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    warehouse_id UUID NOT NULL,
    parent_id UUID,
    code VARCHAR(64) NOT NULL,
    name VARCHAR(255) NOT NULL,
    location_type VARCHAR(24) NOT NULL,
    purpose VARCHAR(24) NOT NULL,
    floor_level INTEGER,
    status VARCHAR(20) NOT NULL DEFAULT 'active',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deactivated_at TIMESTAMPTZ,
    created_by_id UUID NOT NULL,
    updated_by_id UUID NOT NULL,
    CONSTRAINT pk_storage_location PRIMARY KEY (id),
    CONSTRAINT uq_storage_location_org_id UNIQUE (organization_id, id),
    CONSTRAINT uq_storage_location_warehouse_id UNIQUE (warehouse_id, id),
    CONSTRAINT uq_storage_location_warehouse_code UNIQUE (warehouse_id, code),
    CONSTRAINT ck_storage_location_type_allowed
        CHECK (location_type IN
               ('zone','area','section','room','rack','shelf','bin',
                'floor_location')),
    CONSTRAINT ck_storage_location_purpose_allowed
        CHECK (purpose IN
               ('storage','receiving','dispatch','staging','quality_hold',
                'production_feed','production_output','damaged_goods','other')),
    CONSTRAINT ck_storage_location_status_allowed
        CHECK (status IN ('active','inactive')),
    CONSTRAINT ck_storage_location_code_format
        CHECK (code ~ '^[A-Z0-9][A-Z0-9._/-]*$'),
    CONSTRAINT ck_storage_location_name_not_empty CHECK (length(name) > 0),
    CONSTRAINT ck_storage_location_not_self_parent
        CHECK (parent_id IS NULL OR parent_id <> id),
    CONSTRAINT ck_storage_location_floor_level_range
        CHECK (floor_level IS NULL OR (floor_level >= -20 AND floor_level <= 200)),
    CONSTRAINT fk_storage_location_organization FOREIGN KEY (organization_id)
        REFERENCES org.organization (id) ON DELETE RESTRICT,
    CONSTRAINT fk_storage_location_warehouse_org
        FOREIGN KEY (organization_id, warehouse_id)
        REFERENCES org.warehouse (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_storage_location_parent_org
        FOREIGN KEY (organization_id, parent_id)
        REFERENCES org.storage_location (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_storage_location_parent_warehouse
        FOREIGN KEY (warehouse_id, parent_id)
        REFERENCES org.storage_location (warehouse_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_storage_location_created_by FOREIGN KEY (created_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_storage_location_updated_by FOREIGN KEY (updated_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT
)
"""

_INDEXES = (
    """
CREATE INDEX ix_storage_location_organization_id
    ON org.storage_location (organization_id)
""",
    """
CREATE INDEX ix_storage_location_parent_id
    ON org.storage_location (parent_id)
""",
    """
CREATE INDEX ix_storage_location_warehouse_type
    ON org.storage_location (warehouse_id, location_type)
""",
    """
CREATE INDEX ix_storage_location_warehouse_purpose
    ON org.storage_location (warehouse_id, purpose)
""",
)

_GUARD = """
CREATE FUNCTION org.fn_storage_location_guard() RETURNS trigger AS $fn$
DECLARE
    p record;
    w_status text;
    cursor_id uuid;
    depth integer := 0;
    reactivating boolean := false;
    reparenting boolean := false;
BEGIN
    IF TG_OP = 'UPDATE' THEN
        IF NEW.organization_id IS DISTINCT FROM OLD.organization_id
           OR NEW.warehouse_id IS DISTINCT FROM OLD.warehouse_id THEN
            RAISE EXCEPTION 'org.storage_location_scope_immutable'
                USING ERRCODE = '23514';
        END IF;
        IF NEW.location_type IS DISTINCT FROM OLD.location_type THEN
            RAISE EXCEPTION 'org.storage_location_type_immutable'
                USING ERRCODE = '23514';
        END IF;
        reactivating := OLD.status = 'inactive' AND NEW.status = 'active';
        reparenting := NEW.parent_id IS DISTINCT FROM OLD.parent_id;
    END IF;

    IF TG_OP = 'INSERT' OR reactivating THEN
        SELECT status INTO w_status FROM org.warehouse
            WHERE id = NEW.warehouse_id;
        IF w_status IS DISTINCT FROM 'active' THEN
            RAISE EXCEPTION 'org.storage_location_warehouse_inactive'
                USING ERRCODE = '23514';
        END IF;
    END IF;

    IF NEW.parent_id IS NOT NULL THEN
        IF NEW.parent_id = NEW.id THEN
            RAISE EXCEPTION 'org.storage_location_cycle'
                USING ERRCODE = '23514';
        END IF;
        SELECT id, parent_id, location_type, status INTO p
            FROM org.storage_location WHERE id = NEW.parent_id;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'org.storage_location_parent_missing'
                USING ERRCODE = '23514';
        END IF;
        IF p.location_type IN ('bin','floor_location') THEN
            RAISE EXCEPTION 'org.storage_location_leaf_parent'
                USING ERRCODE = '23514';
        END IF;
        IF (TG_OP = 'INSERT' OR reparenting OR reactivating)
           AND p.status <> 'active' THEN
            RAISE EXCEPTION 'org.storage_location_parent_inactive'
                USING ERRCODE = '23514';
        END IF;
        cursor_id := NEW.parent_id;
        WHILE cursor_id IS NOT NULL LOOP
            depth := depth + 1;
            IF depth > 7 THEN
                RAISE EXCEPTION 'org.storage_location_depth_exceeded'
                    USING ERRCODE = '23514';
            END IF;
            IF cursor_id = NEW.id THEN
                RAISE EXCEPTION 'org.storage_location_cycle'
                    USING ERRCODE = '23514';
            END IF;
            SELECT parent_id INTO cursor_id
                FROM org.storage_location WHERE id = cursor_id;
        END LOOP;
    END IF;
    RETURN NEW;
END
$fn$ LANGUAGE plpgsql;
"""

_TRIGGERS = (
    """
CREATE TRIGGER tg_storage_location_guard
BEFORE INSERT OR UPDATE ON org.storage_location
FOR EACH ROW EXECUTE FUNCTION org.fn_storage_location_guard()
""",
)

_DROP_TRIGGERS = ("DROP TRIGGER IF EXISTS tg_storage_location_guard ON org.storage_location",)
_DROP_FUNCTIONS = ("DROP FUNCTION IF EXISTS org.fn_storage_location_guard()",)
_DROP_TABLES = ("DROP TABLE org.storage_location",)
_DROP_WAREHOUSE_UNIQUE = """
ALTER TABLE org.warehouse DROP CONSTRAINT IF EXISTS uq_warehouse_org_id
"""

# Frozen RFC 9562 version-7 shaped constants. Descriptions MUST match
# org/application/location_permissions.py (contract test pins both).
_PERMISSIONS: tuple[tuple[str, str, str], ...] = (
    (
        "01936f00-0000-7000-8000-0000000001e1",
        "org:locations.read",
        "List and view storage locations and their hierarchy.",
    ),
    (
        "01936f00-0000-7000-8000-0000000001e2",
        "org:locations.create",
        "Create a storage location within a warehouse.",
    ),
    (
        "01936f00-0000-7000-8000-0000000001e3",
        "org:locations.update",
        "Update storage location metadata and reactivate a location.",
    ),
    (
        "01936f00-0000-7000-8000-0000000001e4",
        "org:locations.reparent",
        "Move a childless storage location under a different parent.",
    ),
    (
        "01936f00-0000-7000-8000-0000000001e5",
        "org:locations.deactivate",
        "Deactivate a storage location.",
    ),
)


def upgrade() -> None:
    op.execute(sa.text(_WAREHOUSE_UNIQUE))
    op.execute(sa.text(_LOCATION))
    for stmt in _INDEXES:
        op.execute(sa.text(stmt))
    op.execute(sa.text(_GUARD))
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
            {"id": identifier, "code": code, "module": "org", "description": description},
        )


def downgrade() -> None:
    bind = op.get_bind()
    # RESTRICT blocks while roles reference the capabilities (0004 pattern).
    for _, code, _ in _PERMISSIONS:
        bind.execute(
            sa.text("DELETE FROM iam.permission WHERE code = :code"),
            {"code": code},
        )
    for stmt in _DROP_TRIGGERS:
        op.execute(sa.text(stmt))
    for stmt in _DROP_FUNCTIONS:
        op.execute(sa.text(stmt))
    for stmt in _DROP_TABLES:
        op.execute(sa.text(stmt))
    op.execute(sa.text(_DROP_WAREHOUSE_UNIQUE))
    # org schema and warehouse table are NOT dropped: P1.3 owns them.
