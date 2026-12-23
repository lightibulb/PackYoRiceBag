"""Batch H4: ORM metadata vs the LIVE migrated schema.

Deliberately NOT alembic autogenerate: triggers, functions and partial indexes are
invisible to it and would produce false positives. This compares constraint and
index NAMES only, which is the drift class that actually occurred.

PostgreSQL 17 records NOT NULL as pg_constraint rows (contype 'n'); those are
filtered out because ORM models express nullability on the column, not as a named
constraint.
"""

from __future__ import annotations

import pytest
from sqlalchemy import Engine, text

from pyrb.modules.config.infrastructure import models as config_models
from pyrb.modules.fiscal.infrastructure import models as fiscal_models
from pyrb.modules.iam.infrastructure import models as iam_models
from pyrb.modules.inventory.infrastructure import models as inventory_models
from pyrb.modules.mdm.infrastructure import import_models as mdm_import_models
from pyrb.modules.mdm.infrastructure import models as mdm_models
from pyrb.modules.mdm.infrastructure import product_models as mdm_product_models
from pyrb.modules.mdm.infrastructure import uom_models as mdm_uom_models
from pyrb.modules.org.infrastructure import location_models as org_loc_models
from pyrb.modules.org.infrastructure import models as org_models
from pyrb.modules.procurement.infrastructure import models as procurement_models
from pyrb.modules.procurement.infrastructure import (
    quality_models as procurement_quality_models,
)
from pyrb.modules.procurement.infrastructure import (
    receipt_models as procurement_receipt_models,
)
from pyrb.modules.procurement.infrastructure import (
    reconciliation_models as procurement_reconciliation_models,
)
from pyrb.modules.procurement.infrastructure import (
    weighbridge_models as procurement_weighbridge_models,
)
from pyrb.platform.audit import models as audit_models

_TABLES = (
    iam_models.User.__table__,
    iam_models.LoginThrottle.__table__,
    iam_models.Session.__table__,
    iam_models.Permission.__table__,
    iam_models.Role.__table__,
    iam_models.RolePermission.__table__,
    iam_models.Membership.__table__,
    iam_models.Grant.__table__,
    iam_models.UserBranchAssignment.__table__,
    iam_models.InstallationState.__table__,
    org_models.Organization.__table__,
    org_models.Branch.__table__,
    org_models.Warehouse.__table__,
    audit_models.AuditEvent.__table__,
    fiscal_models.FiscalYear.__table__,
    fiscal_models.FiscalPeriod.__table__,
    config_models.SettingValue.__table__,
    mdm_models.Party.__table__,
    mdm_models.PartyRole.__table__,
    mdm_models.PartyContact.__table__,
    mdm_models.PartyAddress.__table__,
    mdm_product_models.ProductCategory.__table__,
    mdm_product_models.Product.__table__,
    mdm_product_models.ProductAttribute.__table__,
    mdm_product_models.ProductVariant.__table__,
    mdm_product_models.ProductVariantAttribute.__table__,
    mdm_uom_models.UnitOfMeasure.__table__,
    mdm_uom_models.ProductUnit.__table__,
    mdm_uom_models.ProductUnitConversion.__table__,
    org_loc_models.StorageLocation.__table__,
    mdm_import_models.ImportJob.__table__,
    mdm_import_models.ImportRow.__table__,
    procurement_models.Contract.__table__,
    procurement_models.ContractLine.__table__,
    procurement_models.ContractRevision.__table__,
    procurement_models.PurchaseOrder.__table__,
    procurement_models.PurchaseOrderLine.__table__,
    procurement_models.DocumentSequence.__table__,
    procurement_models.IdempotencyRecord.__table__,
    procurement_weighbridge_models.WeighbridgeStation.__table__,
    procurement_weighbridge_models.GateEntry.__table__,
    procurement_weighbridge_models.WeighbridgeTicket.__table__,
    procurement_weighbridge_models.WeighmentEvent.__table__,
    procurement_quality_models.QualityParameter.__table__,
    procurement_quality_models.DeductionPolicy.__table__,
    procurement_quality_models.QualitySpecification.__table__,
    procurement_quality_models.QualitySpecificationRequirement.__table__,
    procurement_quality_models.QualityInspection.__table__,
    procurement_quality_models.QualitySample.__table__,
    procurement_quality_models.QualityObservation.__table__,
    procurement_quality_models.QualityEvaluation.__table__,
    procurement_quality_models.QualityEvaluationDeduction.__table__,
    procurement_quality_models.QualityDecision.__table__,
    procurement_receipt_models.PurchaseReceipt.__table__,
    procurement_reconciliation_models.Reconciliation.__table__,
    procurement_reconciliation_models.ReconciliationCalculation.__table__,
    procurement_reconciliation_models.ReconciliationLine.__table__,
    procurement_reconciliation_models.ReconciliationReceipt.__table__,
    procurement_reconciliation_models.ReconciliationAdjustment.__table__,
    procurement_reconciliation_models.ReconciliationDiscrepancy.__table__,
    procurement_reconciliation_models.SettlementPreparation.__table__,
    inventory_models.InventoryLot.__table__,
    inventory_models.StockTransaction.__table__,
    inventory_models.StockMovement.__table__,
    inventory_models.StockBalance.__table__,
)

_CONSTRAINT_SQL = text(
    "SELECT c.conname FROM pg_constraint c "
    "JOIN pg_class t ON t.oid = c.conrelid "
    "JOIN pg_namespace n ON n.oid = t.relnamespace "
    "WHERE n.nspname = :schema AND t.relname = :table "
    "AND c.contype IN ('p','u','f','c')"
)

_INDEX_SQL = text(
    "SELECT indexname FROM pg_indexes WHERE schemaname = :schema AND tablename = :table"
)


@pytest.mark.db
def test_constraint_and_index_names_match_orm(db_engine: Engine) -> None:
    problems: list[str] = []
    with db_engine.connect() as conn:
        for table in _TABLES:
            schema = table.schema
            name = table.name
            params = {"schema": schema, "table": name}
            db_constraints = {r[0] for r in conn.execute(_CONSTRAINT_SQL, params).all()}
            orm_constraints = {c.name for c in table.constraints if c.name}
            missing = orm_constraints - db_constraints
            extra = db_constraints - orm_constraints
            if missing:
                problems.append(f"{schema}.{name} ORM-only constraints: {sorted(missing)}")
            if extra:
                problems.append(f"{schema}.{name} DB-only constraints: {sorted(extra)}")

            db_indexes = {r[0] for r in conn.execute(_INDEX_SQL, params).all()}
            # Unique constraints own a backing index of the same name.
            db_indexes -= db_constraints
            orm_indexes = {i.name for i in table.indexes if i.name}
            if orm_indexes != db_indexes:
                problems.append(
                    f"{schema}.{name} index mismatch: "
                    f"ORM-only {sorted(orm_indexes - db_indexes)}, "
                    f"DB-only {sorted(db_indexes - orm_indexes)}"
                )
    assert not problems, "ORM/schema drift:\n" + "\n".join(problems)
