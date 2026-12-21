"""procurement contracts and purchase orders (P3.1)

Revision ID: 0036
Revises: 0035
Create Date: 2026-12-21

Creates the procurement schema for commercial commitments only: contracts,
contract lines/revisions, purchase orders, purchase order lines, concurrency-safe
document numbering, and procurement-scoped create idempotency records.

No receipts, inventory movements, weighbridge tickets, or accounting postings are
created here. All SQL is a single assigned literal with lines <= 100 chars.
Permission seeds are frozen literals (no runtime imports, no ids generator) and
grant nothing to roles; org_admin receives them through the non-platform prefix.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0036"
down_revision: str | None = "0035"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CONTRACT = """
CREATE TABLE procurement.contract (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    branch_id UUID NOT NULL,
    contract_number VARCHAR(64) NOT NULL,
    supplier_party_id UUID NOT NULL,
    contract_date DATE NOT NULL,
    effective_date DATE NOT NULL,
    expiry_date DATE NOT NULL,
    currency VARCHAR(3) NOT NULL,
    status VARCHAR(24) NOT NULL DEFAULT 'draft',
    external_ref VARCHAR(64),
    notes TEXT,
    delivery_terms TEXT,
    payment_terms TEXT,
    commercial_terms TEXT,
    revision INTEGER NOT NULL DEFAULT 1,
    version INTEGER NOT NULL DEFAULT 0,
    total_amount NUMERIC(18,2) NOT NULL DEFAULT 0,
    submitted_at TIMESTAMPTZ,
    submitted_by_id UUID,
    approved_at TIMESTAMPTZ,
    approved_by_id UUID,
    cancelled_at TIMESTAMPTZ,
    cancelled_by_id UUID,
    cancel_reason TEXT,
    closed_at TIMESTAMPTZ,
    closed_by_id UUID,
    close_reason TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_by_id UUID NOT NULL,
    updated_by_id UUID NOT NULL,
    CONSTRAINT pk_contract PRIMARY KEY (id),
    CONSTRAINT uq_contract_org_id UNIQUE (organization_id, id),
    CONSTRAINT uq_contract_org_number UNIQUE (organization_id, contract_number),
    CONSTRAINT ck_contract_status_allowed
        CHECK (status IN ('draft','pending_approval','approved','closed','cancelled')),
    CONSTRAINT ck_contract_currency_format CHECK (currency ~ '^[A-Z]{3}$'),
    CONSTRAINT ck_contract_dates_order CHECK (effective_date <= expiry_date),
    CONSTRAINT ck_contract_total_non_negative CHECK (total_amount >= 0),
    CONSTRAINT ck_contract_revision_positive CHECK (revision >= 1),
    CONSTRAINT ck_contract_version_non_negative CHECK (version >= 0),
    CONSTRAINT fk_contract_organization FOREIGN KEY (organization_id)
        REFERENCES org.organization (id) ON DELETE RESTRICT,
    CONSTRAINT fk_contract_branch_org FOREIGN KEY (organization_id, branch_id)
        REFERENCES org.branch (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_contract_supplier_org FOREIGN KEY (organization_id, supplier_party_id)
        REFERENCES mdm.party (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_contract_created_by FOREIGN KEY (created_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_contract_updated_by FOREIGN KEY (updated_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_contract_submitted_by FOREIGN KEY (submitted_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_contract_approved_by FOREIGN KEY (approved_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_contract_cancelled_by FOREIGN KEY (cancelled_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_contract_closed_by FOREIGN KEY (closed_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT
)
"""

_CONTRACT_LINE = """
CREATE TABLE procurement.contract_line (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    contract_id UUID NOT NULL,
    line_number INTEGER NOT NULL,
    product_id UUID NOT NULL,
    product_variant_id UUID,
    contracted_quantity NUMERIC(18,3) NOT NULL,
    unit_id UUID NOT NULL,
    unit_code_snapshot VARCHAR(20) NOT NULL,
    unit_factor_snapshot NUMERIC(24,12) NOT NULL,
    price_basis_quantity NUMERIC(18,3) NOT NULL,
    price_basis_unit_id UUID NOT NULL,
    price_basis_unit_code_snapshot VARCHAR(20) NOT NULL,
    price_basis_unit_factor_snapshot NUMERIC(24,12) NOT NULL,
    dimension_code VARCHAR(20) NOT NULL,
    unit_price NUMERIC(18,6) NOT NULL,
    quantity_tolerance_percent NUMERIC(9,6),
    delivery_window_start_date DATE,
    delivery_window_end_date DATE,
    commercial_notes TEXT,
    line_amount NUMERIC(18,2) NOT NULL,
    calculation_trace JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_by_id UUID NOT NULL,
    updated_by_id UUID NOT NULL,
    CONSTRAINT pk_contract_line PRIMARY KEY (id),
    CONSTRAINT uq_contract_line_org_id UNIQUE (organization_id, id),
    CONSTRAINT uq_contract_line_number UNIQUE (contract_id, line_number),
    CONSTRAINT ck_contract_line_line_number_positive CHECK (line_number >= 1),
    CONSTRAINT ck_contract_line_quantity_positive CHECK (contracted_quantity > 0),
    CONSTRAINT ck_contract_line_basis_quantity_positive CHECK (price_basis_quantity > 0),
    CONSTRAINT ck_contract_line_price_positive CHECK (unit_price > 0),
    CONSTRAINT ck_contract_line_amount_positive CHECK (line_amount > 0),
    CONSTRAINT ck_contract_line_unit_factor_positive CHECK (unit_factor_snapshot > 0),
    CONSTRAINT ck_contract_line_basis_factor_positive
        CHECK (price_basis_unit_factor_snapshot > 0),
    CONSTRAINT ck_contract_line_tolerance_allowed
        CHECK (quantity_tolerance_percent IS NULL OR
               (quantity_tolerance_percent >= 0 AND quantity_tolerance_percent <= 100)),
    CONSTRAINT ck_contract_line_delivery_window_order
        CHECK (delivery_window_start_date IS NULL OR delivery_window_end_date IS NULL
               OR delivery_window_start_date <= delivery_window_end_date),
    CONSTRAINT fk_contract_line_contract_org
        FOREIGN KEY (organization_id, contract_id)
        REFERENCES procurement.contract (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_contract_line_product_org
        FOREIGN KEY (organization_id, product_id)
        REFERENCES mdm.product (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_contract_line_variant_org
        FOREIGN KEY (organization_id, product_variant_id)
        REFERENCES mdm.product_variant (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_contract_line_unit_org
        FOREIGN KEY (organization_id, unit_id)
        REFERENCES mdm.unit_of_measure (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_contract_line_basis_unit_org
        FOREIGN KEY (organization_id, price_basis_unit_id)
        REFERENCES mdm.unit_of_measure (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_contract_line_created_by FOREIGN KEY (created_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_contract_line_updated_by FOREIGN KEY (updated_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT
)
"""

_CONTRACT_REVISION = """
CREATE TABLE procurement.contract_revision (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    contract_id UUID NOT NULL,
    revision_no INTEGER NOT NULL,
    snapshot JSONB NOT NULL,
    reason TEXT,
    created_by_id UUID NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT pk_contract_revision PRIMARY KEY (id),
    CONSTRAINT uq_contract_revision_org_id UNIQUE (organization_id, id),
    CONSTRAINT uq_contract_revision_number UNIQUE (contract_id, revision_no),
    CONSTRAINT ck_contract_revision_revision_positive CHECK (revision_no >= 1),
    CONSTRAINT ck_contract_revision_snapshot_object
        CHECK (jsonb_typeof(snapshot) = 'object'),
    CONSTRAINT fk_contract_revision_contract_org
        FOREIGN KEY (organization_id, contract_id)
        REFERENCES procurement.contract (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_contract_revision_organization FOREIGN KEY (organization_id)
        REFERENCES org.organization (id) ON DELETE RESTRICT,
    CONSTRAINT fk_contract_revision_created_by FOREIGN KEY (created_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT
)
"""

_PURCHASE_ORDER = """
CREATE TABLE procurement.purchase_order (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    branch_id UUID NOT NULL,
    order_number VARCHAR(64) NOT NULL,
    supplier_party_id UUID NOT NULL,
    contract_id UUID,
    order_date DATE NOT NULL,
    expected_delivery_date DATE,
    delivery_window_start_date DATE,
    delivery_window_end_date DATE,
    currency VARCHAR(3) NOT NULL,
    status VARCHAR(24) NOT NULL DEFAULT 'draft',
    external_ref VARCHAR(64),
    notes TEXT,
    delivery_terms TEXT,
    payment_terms TEXT,
    commercial_terms TEXT,
    version INTEGER NOT NULL DEFAULT 0,
    total_amount NUMERIC(18,2) NOT NULL DEFAULT 0,
    submitted_at TIMESTAMPTZ,
    submitted_by_id UUID,
    approved_at TIMESTAMPTZ,
    approved_by_id UUID,
    cancelled_at TIMESTAMPTZ,
    cancelled_by_id UUID,
    cancel_reason TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_by_id UUID NOT NULL,
    updated_by_id UUID NOT NULL,
    CONSTRAINT pk_purchase_order PRIMARY KEY (id),
    CONSTRAINT uq_purchase_order_org_id UNIQUE (organization_id, id),
    CONSTRAINT uq_purchase_order_org_number UNIQUE (organization_id, order_number),
    CONSTRAINT ck_purchase_order_status_allowed
        CHECK (status IN ('draft','pending_approval','approved','issued','cancelled')),
    CONSTRAINT ck_purchase_order_currency_format CHECK (currency ~ '^[A-Z]{3}$'),
    CONSTRAINT ck_purchase_order_total_non_negative CHECK (total_amount >= 0),
    CONSTRAINT ck_purchase_order_version_non_negative CHECK (version >= 0),
    CONSTRAINT ck_purchase_order_delivery_window_order
        CHECK (delivery_window_start_date IS NULL OR delivery_window_end_date IS NULL
               OR delivery_window_start_date <= delivery_window_end_date),
    CONSTRAINT fk_purchase_order_organization FOREIGN KEY (organization_id)
        REFERENCES org.organization (id) ON DELETE RESTRICT,
    CONSTRAINT fk_purchase_order_branch_org FOREIGN KEY (organization_id, branch_id)
        REFERENCES org.branch (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_purchase_order_supplier_org
        FOREIGN KEY (organization_id, supplier_party_id)
        REFERENCES mdm.party (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_purchase_order_contract_org FOREIGN KEY (organization_id, contract_id)
        REFERENCES procurement.contract (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_purchase_order_created_by FOREIGN KEY (created_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_purchase_order_updated_by FOREIGN KEY (updated_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_purchase_order_submitted_by FOREIGN KEY (submitted_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_purchase_order_approved_by FOREIGN KEY (approved_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_purchase_order_cancelled_by FOREIGN KEY (cancelled_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT
)
"""

_PURCHASE_ORDER_LINE = """
CREATE TABLE procurement.purchase_order_line (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    purchase_order_id UUID NOT NULL,
    line_number INTEGER NOT NULL,
    product_id UUID NOT NULL,
    product_variant_id UUID,
    contract_line_id UUID,
    ordered_quantity NUMERIC(18,3) NOT NULL,
    unit_id UUID NOT NULL,
    unit_code_snapshot VARCHAR(20) NOT NULL,
    unit_factor_snapshot NUMERIC(24,12) NOT NULL,
    price_basis_quantity NUMERIC(18,3) NOT NULL,
    price_basis_unit_id UUID NOT NULL,
    price_basis_unit_code_snapshot VARCHAR(20) NOT NULL,
    price_basis_unit_factor_snapshot NUMERIC(24,12) NOT NULL,
    dimension_code VARCHAR(20) NOT NULL,
    unit_price NUMERIC(18,6) NOT NULL,
    line_amount NUMERIC(18,2) NOT NULL,
    calculation_trace JSONB NOT NULL,
    expected_delivery_date DATE,
    commercial_terms TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_by_id UUID NOT NULL,
    updated_by_id UUID NOT NULL,
    CONSTRAINT pk_purchase_order_line PRIMARY KEY (id),
    CONSTRAINT uq_purchase_order_line_org_id UNIQUE (organization_id, id),
    CONSTRAINT uq_purchase_order_line_number UNIQUE (purchase_order_id, line_number),
    CONSTRAINT ck_purchase_order_line_line_number_positive CHECK (line_number >= 1),
    CONSTRAINT ck_purchase_order_line_quantity_positive CHECK (ordered_quantity > 0),
    CONSTRAINT ck_purchase_order_line_basis_quantity_positive
        CHECK (price_basis_quantity > 0),
    CONSTRAINT ck_purchase_order_line_price_positive CHECK (unit_price > 0),
    CONSTRAINT ck_purchase_order_line_amount_positive CHECK (line_amount > 0),
    CONSTRAINT ck_purchase_order_line_unit_factor_positive
        CHECK (unit_factor_snapshot > 0),
    CONSTRAINT ck_purchase_order_line_basis_factor_positive
        CHECK (price_basis_unit_factor_snapshot > 0),
    CONSTRAINT fk_po_line_order_org
        FOREIGN KEY (organization_id, purchase_order_id)
        REFERENCES procurement.purchase_order (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_po_line_contract_line_org
        FOREIGN KEY (organization_id, contract_line_id)
        REFERENCES procurement.contract_line (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_po_line_product_org
        FOREIGN KEY (organization_id, product_id)
        REFERENCES mdm.product (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_po_line_variant_org
        FOREIGN KEY (organization_id, product_variant_id)
        REFERENCES mdm.product_variant (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_po_line_unit_org
        FOREIGN KEY (organization_id, unit_id)
        REFERENCES mdm.unit_of_measure (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_po_line_basis_unit_org
        FOREIGN KEY (organization_id, price_basis_unit_id)
        REFERENCES mdm.unit_of_measure (organization_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_po_line_created_by FOREIGN KEY (created_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT,
    CONSTRAINT fk_po_line_updated_by FOREIGN KEY (updated_by_id)
        REFERENCES iam.user (id) ON DELETE RESTRICT
)
"""

_DOCUMENT_SEQUENCE = """
CREATE TABLE procurement.document_sequence (
    organization_id UUID NOT NULL,
    document_type VARCHAR(24) NOT NULL,
    period_key VARCHAR(10) NOT NULL,
    next_value BIGINT NOT NULL,
    CONSTRAINT pk_document_sequence
        PRIMARY KEY (organization_id, document_type, period_key),
    CONSTRAINT ck_document_sequence_document_type_allowed
        CHECK (document_type IN ('contract','purchase_order')),
    CONSTRAINT ck_document_sequence_next_value_positive CHECK (next_value >= 1),
    CONSTRAINT fk_document_sequence_organization FOREIGN KEY (organization_id)
        REFERENCES org.organization (id) ON DELETE RESTRICT
)
"""

_IDEMPOTENCY_RECORD = """
CREATE TABLE procurement.idempotency_record (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    operation VARCHAR(64) NOT NULL,
    idempotency_key VARCHAR(128) NOT NULL,
    request_hash VARCHAR(64) NOT NULL,
    resource_id UUID NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT pk_idempotency_record PRIMARY KEY (id),
    CONSTRAINT uq_procurement_idempotency_key
        UNIQUE (organization_id, operation, idempotency_key),
    CONSTRAINT ck_idempotency_record_key_not_empty CHECK (length(idempotency_key) > 0),
    CONSTRAINT ck_idempotency_record_hash_length CHECK (length(request_hash) = 64),
    CONSTRAINT fk_procurement_idempotency_organization FOREIGN KEY (organization_id)
        REFERENCES org.organization (id) ON DELETE RESTRICT
)
"""

_INDEXES = (
    """CREATE INDEX ix_contract_org_status ON procurement.contract
       (organization_id, status)""",
    """CREATE INDEX ix_contract_org_supplier ON procurement.contract
       (organization_id, supplier_party_id)""",
    """CREATE INDEX ix_contract_org_branch ON procurement.contract
       (organization_id, branch_id)""",
    """CREATE INDEX ix_contract_org_date ON procurement.contract
       (organization_id, contract_date)""",
    """CREATE UNIQUE INDEX uq_contract_org_external_ref ON procurement.contract
       (organization_id, external_ref) WHERE external_ref IS NOT NULL""",
    """CREATE INDEX ix_contract_line_contract_id ON procurement.contract_line
       (contract_id)""",
    """CREATE INDEX ix_contract_line_organization_id ON procurement.contract_line
       (organization_id)""",
    """CREATE INDEX ix_contract_line_product_id ON procurement.contract_line
       (product_id)""",
    """CREATE INDEX ix_contract_line_unit_id ON procurement.contract_line
       (unit_id)""",
    """CREATE INDEX ix_contract_line_basis_unit_id ON procurement.contract_line
       (price_basis_unit_id)""",
    """CREATE INDEX ix_contract_line_variant_id ON procurement.contract_line
       (product_variant_id)""",
    """CREATE INDEX ix_contract_revision_contract_id ON procurement.contract_revision
       (contract_id)""",
    """CREATE INDEX ix_contract_revision_organization_id ON procurement.contract_revision
       (organization_id)""",
    """CREATE INDEX ix_purchase_order_org_status ON procurement.purchase_order
       (organization_id, status)""",
    """CREATE INDEX ix_purchase_order_org_supplier ON procurement.purchase_order
       (organization_id, supplier_party_id)""",
    """CREATE INDEX ix_purchase_order_org_branch ON procurement.purchase_order
       (organization_id, branch_id)""",
    """CREATE INDEX ix_purchase_order_contract_id ON procurement.purchase_order
       (contract_id)""",
    """CREATE INDEX ix_purchase_order_org_date ON procurement.purchase_order
       (organization_id, order_date)""",
    """CREATE UNIQUE INDEX uq_purchase_order_org_external_ref ON procurement.purchase_order
       (organization_id, external_ref) WHERE external_ref IS NOT NULL""",
    """CREATE INDEX ix_purchase_order_line_order_id ON procurement.purchase_order_line
       (purchase_order_id)""",
    """CREATE INDEX ix_purchase_order_line_organization_id ON procurement.purchase_order_line
       (organization_id)""",
    """CREATE INDEX ix_purchase_order_line_product_id ON procurement.purchase_order_line
       (product_id)""",
    """CREATE INDEX ix_purchase_order_line_contract_line_id ON procurement.purchase_order_line
       (contract_line_id)""",
    """CREATE INDEX ix_purchase_order_line_unit_id ON procurement.purchase_order_line
       (unit_id)""",
    """CREATE INDEX ix_purchase_order_line_basis_unit_id ON procurement.purchase_order_line
       (price_basis_unit_id)""",
    """CREATE INDEX ix_purchase_order_line_variant_id ON procurement.purchase_order_line
       (product_variant_id)""",
    """CREATE INDEX ix_procurement_idempotency_org_op ON procurement.idempotency_record
       (organization_id, operation)""",
)

# Frozen RFC 9562 v7-shaped constants. Descriptions MUST match
# procurement/application/permissions.py (contract test pins both).
_PERMISSIONS: tuple[tuple[str, str, str], ...] = (
    (
        "01936f00-0000-7000-8000-0000000004d1",
        "procurement:contracts.read",
        "List and view procurement contracts and their lines.",
    ),
    (
        "01936f00-0000-7000-8000-0000000004d2",
        "procurement:contracts.create",
        "Create procurement contracts and draft lines.",
    ),
    (
        "01936f00-0000-7000-8000-0000000004d3",
        "procurement:contracts.update",
        "Update draft procurement contract headers and lines.",
    ),
    (
        "01936f00-0000-7000-8000-0000000004d4",
        "procurement:contracts.submit",
        "Submit a draft procurement contract for approval.",
    ),
    (
        "01936f00-0000-7000-8000-0000000004d5",
        "procurement:contracts.approve",
        "Approve a pending procurement contract.",
    ),
    (
        "01936f00-0000-7000-8000-0000000004d6",
        "procurement:contracts.amend",
        "Amend an approved procurement contract with a recorded revision.",
    ),
    (
        "01936f00-0000-7000-8000-0000000004d7",
        "procurement:contracts.cancel",
        "Cancel a procurement contract.",
    ),
    (
        "01936f00-0000-7000-8000-0000000004d8",
        "procurement:contracts.close",
        "Close an approved procurement contract.",
    ),
    (
        "01936f00-0000-7000-8000-0000000004d9",
        "procurement:purchase_orders.read",
        "List and view purchase orders and their lines.",
    ),
    (
        "01936f00-0000-7000-8000-0000000004da",
        "procurement:purchase_orders.create",
        "Create purchase orders and draft lines.",
    ),
    (
        "01936f00-0000-7000-8000-0000000004db",
        "procurement:purchase_orders.update",
        "Update draft purchase order headers and lines.",
    ),
    (
        "01936f00-0000-7000-8000-0000000004dc",
        "procurement:purchase_orders.submit",
        "Submit a draft purchase order for approval.",
    ),
    (
        "01936f00-0000-7000-8000-0000000004dd",
        "procurement:purchase_orders.approve",
        "Approve a pending purchase order and consume contract allocation.",
    ),
    (
        "01936f00-0000-7000-8000-0000000004de",
        "procurement:purchase_orders.issue",
        "Issue an approved purchase order to the supplier.",
    ),
    (
        "01936f00-0000-7000-8000-0000000004df",
        "procurement:purchase_orders.cancel",
        "Cancel a purchase order and release contract allocation.",
    ),
)


def upgrade() -> None:
    op.execute(sa.text("CREATE SCHEMA IF NOT EXISTS procurement"))
    op.execute(sa.text(_CONTRACT))
    op.execute(sa.text(_CONTRACT_LINE))
    op.execute(sa.text(_CONTRACT_REVISION))
    op.execute(sa.text(_PURCHASE_ORDER))
    op.execute(sa.text(_PURCHASE_ORDER_LINE))
    op.execute(sa.text(_DOCUMENT_SEQUENCE))
    op.execute(sa.text(_IDEMPOTENCY_RECORD))
    for statement in _INDEXES:
        op.execute(sa.text(statement))
    bind = op.get_bind()
    stmt = sa.text(
        """INSERT INTO iam.permission (id, code, module, description)
           VALUES (:id, :code, :module, :description)
           ON CONFLICT (code) DO NOTHING"""
    )
    for identifier, code, description in _PERMISSIONS:
        bind.execute(
            stmt,
            {
                "id": identifier,
                "code": code,
                "module": "procurement",
                "description": description,
            },
        )


def downgrade() -> None:
    bind = op.get_bind()
    for _, code, _ in _PERMISSIONS:
        bind.execute(sa.text("DELETE FROM iam.permission WHERE code = :code"), {"code": code})
    op.execute(sa.text("DROP TABLE procurement.purchase_order_line"))
    op.execute(sa.text("DROP TABLE procurement.purchase_order"))
    op.execute(sa.text("DROP TABLE procurement.contract_revision"))
    op.execute(sa.text("DROP TABLE procurement.contract_line"))
    op.execute(sa.text("DROP TABLE procurement.contract"))
    op.execute(sa.text("DROP TABLE procurement.document_sequence"))
    op.execute(sa.text("DROP TABLE procurement.idempotency_record"))
    op.execute(sa.text("DROP SCHEMA IF EXISTS procurement"))
