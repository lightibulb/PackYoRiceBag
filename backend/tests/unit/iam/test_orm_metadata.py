# Unit tests for P1.2-R7 ORM metadata reconciliation. No database.

from __future__ import annotations

from pyrb.modules.iam.infrastructure import models


def _constraint_names(table) -> set[str]:
    return {c.name for c in table.constraints if c.name}


def _index_names(table) -> set[str]:
    return {i.name for i in table.indexes if i.name}


def test_user_metadata() -> None:
    names = _constraint_names(models.User.__table__)
    assert "uq_user_login_identity" in names


def test_login_throttle_metadata() -> None:
    constraints = _constraint_names(models.LoginThrottle.__table__)
    assert "pk_login_throttle" in constraints
    assert "fk_login_throttle_user" in constraints
    assert "ck_login_throttle_failed_login_count" in constraints
    assert "ck_login_throttle_source_hash_format" in constraints


def test_session_metadata() -> None:
    assert "fk_session_user" in _constraint_names(models.Session.__table__)
    assert "ix_session_user_id" in _index_names(models.Session.__table__)


def test_permission_metadata() -> None:
    names = _constraint_names(models.Permission.__table__)
    assert "uq_permission_code" in names
    assert "ck_permission_code_format" in names


def test_role_metadata() -> None:
    constraints = _constraint_names(models.Role.__table__)
    indexes = _index_names(models.Role.__table__)

    assert "ck_role_name_not_empty" in constraints
    assert "ck_role_system_scope" in constraints
    assert "ck_role_platform_scope" in constraints
    assert "ck_role_platform_system" in constraints

    assert "uq_role_system_name" in indexes
    assert "uq_role_org_name" in indexes
    assert "ix_role_org_id" in indexes


def test_role_permission_metadata_is_on_role_permission_not_grant() -> None:
    rp_constraints = _constraint_names(models.RolePermission.__table__)
    rp_indexes = _index_names(models.RolePermission.__table__)

    assert "uq_role_permission_role_perm" in rp_constraints
    assert "ix_role_permission_role_id" in rp_indexes
    assert "ix_role_permission_permission_id" in rp_indexes

    grant_constraints = _constraint_names(models.Grant.__table__)
    grant_indexes = _index_names(models.Grant.__table__)

    assert "uq_role_permission_role_perm" not in grant_constraints
    assert "ix_role_permission_role_id" not in grant_indexes
    assert "ix_role_permission_permission_id" not in grant_indexes


def test_membership_metadata() -> None:
    constraints = _constraint_names(models.Membership.__table__)
    indexes = _index_names(models.Membership.__table__)

    assert "uq_membership_user_org" in constraints
    assert "uq_membership_org_id" in constraints
    assert "fk_membership_user" in constraints
    assert "ix_membership_user_id" in indexes
    assert "ix_membership_org_id" in indexes


def test_grant_metadata() -> None:
    constraints = _constraint_names(models.Grant.__table__)
    indexes = _index_names(models.Grant.__table__)

    assert "fk_grant_membership_org" in constraints
    assert "fk_grant_role" in constraints
    assert "fk_grant_granted_by" in constraints
    assert "uq_grant_active" in indexes
    assert "ix_grant_membership_id" in indexes
    assert "ix_grant_role_id" in indexes
