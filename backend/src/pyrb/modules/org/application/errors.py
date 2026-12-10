"""Organization lifecycle errors (Batch C).

Stable machine codes for lifecycle integrity and missing resources. Batch K
removed the legacy LookupError paths: a foreign resource is indistinguishable
from a missing one, so denial leaks no cross-tenant existence.
"""

from __future__ import annotations

from pyrb.platform.errors import AppError


class OrganizationInactiveError(AppError):
    status_code = 409
    code = "org.organization_inactive"
    title = "Organization Inactive"
    safe_detail = "The organization is inactive and rejects new or activated subordinate entities."


class BranchInactiveError(AppError):
    status_code = 409
    code = "org.branch_inactive"
    title = "Branch Inactive"
    safe_detail = "The branch is inactive and rejects new or activated warehouses."


class BranchHasActiveWarehousesError(AppError):
    status_code = 409
    code = "org.branch_has_active_warehouses"
    title = "Branch Has Active Warehouses"
    safe_detail = "Deactivate all warehouses before deactivating the branch."


class OrganizationAlreadyExistsError(AppError):
    status_code = 409
    code = "org.organization_already_exists"
    title = "Organization Already Exists"
    safe_detail = "An organization with that code already exists."


class OrgCodeConflictError(AppError):
    status_code = 409
    code = "org.code_conflict"
    title = "Code Already Exists"
    safe_detail = "That code already exists in this organization."


class OrganizationNotFoundError(AppError):
    status_code = 404
    code = "org.organization_not_found"
    title = "Organization Not Found"
    safe_detail = "The organization does not exist."


class BranchNotFoundError(AppError):
    status_code = 404
    code = "org.branch_not_found"
    title = "Branch Not Found"
    safe_detail = "The branch does not exist in this organization."


class WarehouseNotFoundError(AppError):
    status_code = 404
    code = "org.warehouse_not_found"
    title = "Warehouse Not Found"
    safe_detail = "The warehouse does not exist in this organization."
