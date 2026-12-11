"""mdm party master data (P2.1)

Revision ID: 0025
Revises: 0024
Create Date: 2026-12-11

Organization-owned Party identity, business roles, contacts, addresses
(ADR-014 / ADR-026). Raw SQL so constraint names land exactly as ORM metadata
expects (0022/0023/0024 lesson). Permission seed is FROZEN literals (R6):
no runtime catalogue import, no runtime id generator. Grants NOTHING to roles.

Tenant isolation: composite child FKs (organization_id, party_id) ->
mdm.party(organization_id, id); scope/type/role-code immutability triggers.

Operator note: after upgrading an existing deployment, re-run
scripts/provision_ci_roles.py as owner (mdm grants) and re-run the org-admin
bootstrap so org_admin attaches the new mdm:* capabilities.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0025"
down_revision: str | None = "0024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_PARTY = """
CREATE TABLE mdm.party (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    party_type VARCHAR(20) NOT NULL,
    display_name VARCHAR(255) NOT NULL,
    display_name_normalized VARCHAR(255) NOT NULL,
    legal_name VARCHAR(255),
    trading_name VARCHAR(255),
    registration_number VARCHAR(64),
    external_ref VARCHAR(64),
    status VARCHAR(20) NOT NULL DEFAULT 'active',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deactivated_at TIMESTAMPTZ,
    created_by_id UUID NOT NULL,
    updated_by_id UUID NOT NULL,
    CONSTRAINT pk_party PRIMARY KEY (id),
    CONSTRAINT uq_party_org_id UNIQUE (organization_id, id),
    CONSTRAINT ck_party_type_allowed CHECK (party_type IN ('individual','organization')),
    CONSTRAINT ck_party_status_allowed CHECK (status IN ('active','inactive')),
    CONSTRAINT ck_party_display_name_not_empty CHECK (length(display_name) > 0),
    CONSTRAINT ck_party_normalized_name_not_empty CHECK (length(display_name_normalized) > 0),
    CONSTRAINT ck_party_registration_org_only
        CHECK (party_type = 'organization' OR registration_number IS NULL),
    CONSTRAINT fk_party_organization FOREIGN KEY (organization_id)
        REFERENCES org.organization (id) ON DELETE RESTRICT,
    CONSTRAINT fk_party_created_by FOREIGN KEY (created_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_party_updated_by FOREIGN KEY (updated_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT
)
"""

_PARTY_ROLE = """
CREATE TABLE mdm.party_role (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    party_id UUID NOT NULL,
    role_code VARCHAR(32) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deactivated_at TIMESTAMPTZ,
    reactivated_at TIMESTAMPTZ,
    assigned_by_id UUID NOT NULL,
    deactivated_by_id UUID,
    reactivated_by_id UUID,
    CONSTRAINT pk_party_role PRIMARY KEY (id),
    CONSTRAINT uq_party_role_party_code UNIQUE (party_id, role_code),
    CONSTRAINT ck_party_role_role_code_allowed CHECK (
        role_code IN ('customer','supplier','farmer','broker','transporter','service_provider')
    ),
    CONSTRAINT fk_party_role_party_org FOREIGN KEY (organization_id, party_id)
        REFERENCES mdm.party (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_party_role_organization FOREIGN KEY (organization_id)
        REFERENCES org.organization (id) ON DELETE RESTRICT,
    CONSTRAINT fk_party_role_assigned_by FOREIGN KEY (assigned_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_party_role_deactivated_by FOREIGN KEY (deactivated_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_party_role_reactivated_by FOREIGN KEY (reactivated_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT
)
"""

_PARTY_CONTACT = """
CREATE TABLE mdm.party_contact (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    party_id UUID NOT NULL,
    purpose VARCHAR(20) NOT NULL,
    contact_name VARCHAR(255),
    phone VARCHAR(32),
    phone_normalized VARCHAR(32),
    email VARCHAR(254),
    is_primary BOOLEAN NOT NULL DEFAULT false,
    is_active BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_by_id UUID NOT NULL,
    updated_by_id UUID NOT NULL,
    CONSTRAINT pk_party_contact PRIMARY KEY (id),
    CONSTRAINT ck_party_contact_purpose_allowed CHECK (
        purpose IN ('general','billing','sales','procurement','logistics')
    ),
    CONSTRAINT ck_party_contact_channel_present CHECK (phone IS NOT NULL OR email IS NOT NULL),
    CONSTRAINT ck_party_contact_primary_active CHECK (NOT is_primary OR is_active),
    CONSTRAINT fk_party_contact_party_org FOREIGN KEY (organization_id, party_id)
        REFERENCES mdm.party (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_party_contact_organization FOREIGN KEY (organization_id)
        REFERENCES org.organization (id) ON DELETE RESTRICT,
    CONSTRAINT fk_party_contact_created_by FOREIGN KEY (created_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_party_contact_updated_by FOREIGN KEY (updated_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT
)
"""

_PARTY_ADDRESS = """
CREATE TABLE mdm.party_address (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    party_id UUID NOT NULL,
    purpose VARCHAR(20) NOT NULL,
    address_line1 VARCHAR(255) NOT NULL,
    address_line2 VARCHAR(255),
    locality VARCHAR(120),
    district VARCHAR(120),
    region VARCHAR(120),
    postal_code VARCHAR(16),
    country_code VARCHAR(2) NOT NULL,
    is_primary BOOLEAN NOT NULL DEFAULT false,
    is_active BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_by_id UUID NOT NULL,
    updated_by_id UUID NOT NULL,
    CONSTRAINT pk_party_address PRIMARY KEY (id),
    CONSTRAINT ck_party_address_purpose_allowed CHECK (
        purpose IN ('registered','residential','mailing','delivery')
    ),
    CONSTRAINT ck_party_address_primary_active CHECK (NOT is_primary OR is_active),
    CONSTRAINT ck_party_address_country_format CHECK (country_code ~ '^[A-Z]{2}$'),
    CONSTRAINT ck_party_address_line1_not_empty CHECK (length(address_line1) > 0),
    CONSTRAINT fk_party_address_party_org FOREIGN KEY (organization_id, party_id)
        REFERENCES mdm.party (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_party_address_organization FOREIGN KEY (organization_id)
        REFERENCES org.organization (id) ON DELETE RESTRICT,
    CONSTRAINT fk_party_address_created_by FOREIGN KEY (created_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_party_address_updated_by FOREIGN KEY (updated_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT
)
"""

_INDEXES = (
    "CREATE UNIQUE INDEX uq_party_org_external_ref ON mdm.party"
    " (organization_id, external_ref) WHERE external_ref IS NOT NULL",
    "CREATE INDEX ix_party_org_name ON mdm.party (organization_id, display_name)",
    "CREATE INDEX ix_party_org_normalized_name ON mdm.party"
    " (organization_id, display_name_normalized)",
    "CREATE INDEX ix_party_role_party_id ON mdm.party_role (party_id)",
    "CREATE INDEX ix_party_role_organization_id ON mdm.party_role (organization_id)",
    "CREATE INDEX ix_party_contact_party_id ON mdm.party_contact (party_id)",
    "CREATE INDEX ix_party_contact_organization_id ON mdm.party_contact (organization_id)",
    "CREATE UNIQUE INDEX uq_party_contact_primary ON mdm.party_contact (party_id)"
    " WHERE is_primary AND is_active",
    "CREATE INDEX ix_party_contact_org_phone ON mdm.party_contact"
    " (organization_id, phone_normalized) WHERE phone_normalized IS NOT NULL",
    "CREATE INDEX ix_party_contact_org_email ON mdm.party_contact"
    " (organization_id, email) WHERE email IS NOT NULL",
    "CREATE INDEX ix_party_address_party_id ON mdm.party_address (party_id)",
    "CREATE INDEX ix_party_address_organization_id ON mdm.party_address (organization_id)",
    "CREATE UNIQUE INDEX uq_party_address_primary ON mdm.party_address (party_id)"
    " WHERE is_primary AND is_active",
)

_PARTY_IMMUTABLE = """
CREATE FUNCTION mdm.fn_party_immutable() RETURNS trigger AS $fn$
BEGIN
    IF NEW.organization_id IS DISTINCT FROM OLD.organization_id THEN
        RAISE EXCEPTION 'mdm.party_organization_immutable' USING ERRCODE = '23514';
    END IF;
    IF NEW.party_type IS DISTINCT FROM OLD.party_type THEN
        RAISE EXCEPTION 'mdm.party_type_immutable' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END
$fn$ LANGUAGE plpgsql;
"""

_ROLE_IMMUTABLE = """
CREATE FUNCTION mdm.fn_party_role_immutable() RETURNS trigger AS $fn$
BEGIN
    IF NEW.organization_id IS DISTINCT FROM OLD.organization_id
       OR NEW.party_id IS DISTINCT FROM OLD.party_id THEN
        RAISE EXCEPTION 'mdm.party_role_scope_immutable' USING ERRCODE = '23514';
    END IF;
    IF NEW.role_code IS DISTINCT FROM OLD.role_code THEN
        RAISE EXCEPTION 'mdm.party_role_code_immutable' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END
$fn$ LANGUAGE plpgsql;
"""

_CHILD_IMMUTABLE = """
CREATE FUNCTION mdm.fn_party_child_immutable() RETURNS trigger AS $fn$
BEGIN
    IF NEW.organization_id IS DISTINCT FROM OLD.organization_id
       OR NEW.party_id IS DISTINCT FROM OLD.party_id THEN
        RAISE EXCEPTION 'mdm.party_child_scope_immutable' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END
$fn$ LANGUAGE plpgsql;
"""

# Frozen RFC 9562 v7-shaped constants. Descriptions MUST match
# mdm/application/permissions.py (contract test pins both).
_PERMISSIONS: tuple[tuple[str, str, str], ...] = (
    (
        "01936f00-0000-7000-8000-0000000001b1",
        "mdm:parties.read",
        "List and view parties within an organization.",
    ),
    ("01936f00-0000-7000-8000-0000000001b2", "mdm:parties.create", "Create a party record."),
    (
        "01936f00-0000-7000-8000-0000000001b3",
        "mdm:parties.update",
        "Update party identity fields and reactivate a party.",
    ),
    ("01936f00-0000-7000-8000-0000000001b4", "mdm:parties.deactivate", "Deactivate a party."),
    (
        "01936f00-0000-7000-8000-0000000001b5",
        "mdm:party_roles.assign",
        "Assign or reactivate a business role for a party.",
    ),
    (
        "01936f00-0000-7000-8000-0000000001b6",
        "mdm:party_roles.revoke",
        "Deactivate a party business role assignment.",
    ),
    (
        "01936f00-0000-7000-8000-0000000001b7",
        "mdm:party_contacts.manage",
        "Create and manage party contacts.",
    ),
    (
        "01936f00-0000-7000-8000-0000000001b8",
        "mdm:party_addresses.manage",
        "Create and manage party addresses.",
    ),
)


def upgrade() -> None:
    op.execute(sa.text("CREATE SCHEMA IF NOT EXISTS mdm"))
    op.execute(sa.text(_PARTY))
    op.execute(sa.text(_PARTY_ROLE))
    op.execute(sa.text(_PARTY_CONTACT))
    op.execute(sa.text(_PARTY_ADDRESS))
    for stmt in _INDEXES:
        op.execute(sa.text(stmt))
    op.execute(sa.text(_PARTY_IMMUTABLE))
    op.execute(
        sa.text(
            "CREATE TRIGGER tg_party_immutable BEFORE UPDATE ON mdm.party "
            "FOR EACH ROW EXECUTE FUNCTION mdm.fn_party_immutable()"
        )
    )
    op.execute(sa.text(_ROLE_IMMUTABLE))
    op.execute(
        sa.text(
            "CREATE TRIGGER tg_party_role_immutable BEFORE UPDATE ON mdm.party_role "
            "FOR EACH ROW EXECUTE FUNCTION mdm.fn_party_role_immutable()"
        )
    )
    op.execute(sa.text(_CHILD_IMMUTABLE))
    op.execute(
        sa.text(
            "CREATE TRIGGER tg_party_contact_immutable BEFORE UPDATE ON mdm.party_contact "
            "FOR EACH ROW EXECUTE FUNCTION mdm.fn_party_child_immutable()"
        )
    )
    op.execute(
        sa.text(
            "CREATE TRIGGER tg_party_address_immutable BEFORE UPDATE ON mdm.party_address "
            "FOR EACH ROW EXECUTE FUNCTION mdm.fn_party_child_immutable()"
        )
    )
    bind = op.get_bind()
    stmt = sa.text(
        "INSERT INTO iam.permission (id, code, module, description) "
        "VALUES (:id, :code, :module, :description) ON CONFLICT (code) DO NOTHING"
    )
    for identifier, code, description in _PERMISSIONS:
        bind.execute(
            stmt,
            {"id": identifier, "code": code, "module": "mdm", "description": description},
        )


def downgrade() -> None:
    bind = op.get_bind()
    # RESTRICT on fk_role_permission_permission blocks this while roles still
    # reference the capabilities. Intentional: remove grants first (0004 pattern).
    for _, code, _ in _PERMISSIONS:
        bind.execute(sa.text("DELETE FROM iam.permission WHERE code = :code"), {"code": code})
    op.execute(sa.text("DROP TRIGGER IF EXISTS tg_party_address_immutable ON mdm.party_address"))
    op.execute(sa.text("DROP TRIGGER IF EXISTS tg_party_contact_immutable ON mdm.party_contact"))
    op.execute(sa.text("DROP FUNCTION IF EXISTS mdm.fn_party_child_immutable()"))
    op.execute(sa.text("DROP TRIGGER IF EXISTS tg_party_role_immutable ON mdm.party_role"))
    op.execute(sa.text("DROP FUNCTION IF EXISTS mdm.fn_party_role_immutable()"))
    op.execute(sa.text("DROP TRIGGER IF EXISTS tg_party_immutable ON mdm.party"))
    op.execute(sa.text("DROP FUNCTION IF EXISTS mdm.fn_party_immutable()"))
    op.execute(sa.text("DROP TABLE mdm.party_address"))
    op.execute(sa.text("DROP TABLE mdm.party_contact"))
    op.execute(sa.text("DROP TABLE mdm.party_role"))
    op.execute(sa.text("DROP TABLE mdm.party"))
    op.execute(sa.text("DROP SCHEMA IF EXISTS mdm"))
