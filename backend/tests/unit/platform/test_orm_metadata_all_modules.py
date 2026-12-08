# Batch H4: ORM constraint/index names must equal what the migrations create.
# No database. The ck convention prefixes the table name, so ORM CheckConstraint
# names MUST be suffixes; explicit uq/ix/fk names pass through unchanged.
from __future__ import annotations

from pyrb.modules.config.infrastructure import models as config_models
from pyrb.modules.org.infrastructure import models as org_models
from pyrb.platform.audit import models as audit_models


def _constraints(table) -> set[str]:
    return {c.name for c in table.constraints if c.name}


def _indexes(table) -> set[str]:
    return {i.name for i in table.indexes if i.name}


def test_organization_metadata() -> None:
    names = _constraints(org_models.Organization.__table__)
    assert "uq_organization_code" in names
    assert "ck_organization_code_not_empty" in names
    assert "ck_organization_status_allowed" in names
    assert "pk_organization" in names


def test_branch_metadata() -> None:
    names = _constraints(org_models.Branch.__table__)
    assert "uq_branch_org_code" in names
    assert "uq_branch_org_id" in names
    assert "fk_branch_organization" in names
    assert "ck_branch_status_allowed" in names
    assert "ix_branch_organization_id" in _indexes(org_models.Branch.__table__)


def test_warehouse_metadata() -> None:
    names = _constraints(org_models.Warehouse.__table__)
    assert "uq_warehouse_org_code" in names
    assert "fk_warehouse_organization" in names
    assert "fk_warehouse_branch_org" in names
    assert "ck_warehouse_status_allowed" in names


def test_config_setting_value_metadata() -> None:
    names = _constraints(config_models.SettingValue.__table__)
    assert "uq_config_setting_value_scope" in names
    assert "ck_setting_value_scope" in names
    assert "ck_setting_value_scope_shape" in names
    assert "ck_setting_value_version" in names
    assert "ck_setting_value_key" in names
    assert "fk_config_setting_value_branch_org" in names
    assert "fk_config_setting_value_updated_by" in names


def test_audit_event_metadata() -> None:
    names = _constraints(audit_models.AuditEvent.__table__)
    assert "ck_event_actor_type" in names
    assert "ck_event_outcome" in names
    assert "ck_event_category" in names
    assert "ck_event_severity" in names
    assert "ck_event_schema_version" in names
    assert "ck_event_actor_consistency" in names
    assert "fk_audit_event_actor_user" in names


def test_role_organization_integrity() -> None:
    names = _constraints(
        __import__("pyrb.modules.iam.infrastructure.models", fromlist=["Role"]).Role.__table__
    )
    assert "fk_role_organization" in names
    assert "ck_role_system_scope" in names


def test_no_double_prefixed_check_constraints_anywhere() -> None:
    for table in (
        org_models.Organization.__table__,
        org_models.Branch.__table__,
        org_models.Warehouse.__table__,
        config_models.SettingValue.__table__,
        audit_models.AuditEvent.__table__,
    ):
        for name in _constraints(table):
            assert name.count("ck_") <= 1, f"double prefix: {name}"
