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


class SingleBranchPostureError(AppError):
    status_code = 409
    code = "org.single_branch_posture"
    title = "Single-Branch Posture"
    safe_detail = (
        "Only one active branch is permitted under the accepted single-branch "
        "posture; deactivate the active branch before creating or activating another."
    )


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


# --- P2.4 storage locations -------------------------------------------------
class LocationNotFoundError(AppError):
    status_code = 404
    code = "org.location_not_found"
    title = "Storage Location Not Found"
    safe_detail = "The storage location does not exist in this organization."


class LocationInvalidError(AppError):
    status_code = 422
    code = "org.location_invalid"
    title = "Invalid Storage Location"
    safe_detail = "The storage location fields do not satisfy the validation rules."


class LocationConflictError(AppError):
    status_code = 409
    code = "org.location_conflict"
    title = "Storage Location Conflict"
    safe_detail = "A location with that code already exists in this warehouse."


class LocationCycleError(AppError):
    status_code = 409
    code = "org.location_cycle"
    title = "Location Hierarchy Cycle"
    safe_detail = "A location cannot be its own ancestor or descendant."


class LocationDepthError(AppError):
    status_code = 422
    code = "org.location_depth_exceeded"
    title = "Location Hierarchy Too Deep"
    safe_detail = "The location hierarchy exceeds the maximum supported depth."


class LocationParentInactiveError(AppError):
    status_code = 409
    code = "org.location_parent_inactive"
    title = "Parent Location Inactive"
    safe_detail = "The parent location is inactive and cannot receive children."


class LocationLeafParentError(AppError):
    status_code = 422
    code = "org.location_leaf_parent"
    title = "Leaf Location Cannot Be A Parent"
    safe_detail = "Bins and floor locations hold material, not other locations."


class LocationHasActiveChildrenError(AppError):
    status_code = 409
    code = "org.location_has_active_children"
    title = "Location Has Active Children"
    safe_detail = "Deactivate all child locations before deactivating this one."


class LocationHasChildrenError(AppError):
    status_code = 409
    code = "org.location_has_children"
    title = "Location Has Children"
    safe_detail = "Only a childless location can be moved to a different parent."


class LocationInactiveError(AppError):
    status_code = 409
    code = "org.location_inactive"
    title = "Storage Location Inactive"
    safe_detail = "The location is inactive; reactivate it before moving it."


class LocationWarehouseInactiveError(AppError):
    status_code = 409
    code = "org.location_warehouse_inactive"
    title = "Warehouse Inactive"
    safe_detail = "The warehouse is inactive; locations cannot be added or enabled."


class LocationSubtreeTooLargeError(AppError):
    status_code = 422
    code = "org.location_subtree_too_large"
    title = "Location Subtree Too Large"
    safe_detail = "The subtree exceeds the retrieval limit; query a narrower root."
