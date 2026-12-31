"""org public interface (ADR-026). Foreign modules import this root only.

LAZY by design (PEP 562). An eager facade would execute heavy application
imports whenever ANY submodule is imported, because importing a submodule
runs the parent package __init__. That dragged argon2 into pure domain
imports and created circular facade chains. Names resolve on first access.
"""

from __future__ import annotations

from importlib import import_module
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from pyrb.modules.org.application.commands.branches import (
        handle_activate_branch,
        handle_create_branch,
        handle_deactivate_branch,
    )
    from pyrb.modules.org.application.commands.organizations import (
        handle_provision_organization,
    )
    from pyrb.modules.org.application.commands.warehouses import (
        handle_activate_warehouse,
        handle_create_warehouse,
        handle_deactivate_warehouse,
    )
    from pyrb.modules.org.application.dto import (
        BranchView,
        OrganizationView,
        WarehouseView,
    )
    from pyrb.modules.org.application.errors import (
        BranchHasActiveWarehousesError,
        BranchInactiveError,
        BranchNotFoundError,
        OrganizationAlreadyExistsError,
        OrganizationInactiveError,
        OrganizationNotFoundError,
        OrgCodeConflictError,
        WarehouseNotFoundError,
    )
    from pyrb.modules.org.application.location_dto import (
        LocationNodeView,
        LocationView,
    )
    from pyrb.modules.org.application.location_queries import (
        get_location,
        get_subtree,
        list_locations,
    )
    from pyrb.modules.org.application.location_rules import (
        LOCATION_PURPOSES,
        LOCATION_TYPES,
    )
    from pyrb.modules.org.application.provisioning import (
        create_organization,
        find_organization_id_by_code,
    )
    from pyrb.modules.org.application.queries import (
        branch_view,
        get_branch,
        get_warehouse,
        list_branches,
        list_warehouses,
        lock_organization_for_share,
        warehouse_view,
    )

_LAZY: dict[str, tuple[str, str]] = {
    "LocationView": ("pyrb.modules.org.application.location_dto", "LocationView"),
    "LocationNodeView": ("pyrb.modules.org.application.location_dto", "LocationNodeView"),
    "LOCATION_TYPES": ("pyrb.modules.org.application.location_rules", "LOCATION_TYPES"),
    "LOCATION_PURPOSES": ("pyrb.modules.org.application.location_rules", "LOCATION_PURPOSES"),
    "LocationNotFoundError": ("pyrb.modules.org.application.errors", "LocationNotFoundError"),
    "get_location": ("pyrb.modules.org.application.location_queries", "get_location"),
    "list_locations": ("pyrb.modules.org.application.location_queries", "list_locations"),
    "get_subtree": ("pyrb.modules.org.application.location_queries", "get_subtree"),
    "BranchHasActiveWarehousesError": (
        "pyrb.modules.org.application.errors",
        "BranchHasActiveWarehousesError",
    ),
    "SingleBranchPostureError": (
        "pyrb.modules.org.application.errors",
        "SingleBranchPostureError",
    ),
    "BranchInactiveError": ("pyrb.modules.org.application.errors", "BranchInactiveError"),
    "BranchNotFoundError": ("pyrb.modules.org.application.errors", "BranchNotFoundError"),
    "BranchView": ("pyrb.modules.org.application.dto", "BranchView"),
    "OrgCodeConflictError": ("pyrb.modules.org.application.errors", "OrgCodeConflictError"),
    "OrganizationAlreadyExistsError": (
        "pyrb.modules.org.application.errors",
        "OrganizationAlreadyExistsError",
    ),
    "OrganizationInactiveError": (
        "pyrb.modules.org.application.errors",
        "OrganizationInactiveError",
    ),
    "OrganizationNotFoundError": (
        "pyrb.modules.org.application.errors",
        "OrganizationNotFoundError",
    ),
    "OrganizationView": ("pyrb.modules.org.application.dto", "OrganizationView"),
    "WarehouseNotFoundError": ("pyrb.modules.org.application.errors", "WarehouseNotFoundError"),
    "WarehouseView": ("pyrb.modules.org.application.dto", "WarehouseView"),
    "branch_view": ("pyrb.modules.org.application.queries", "branch_view"),
    "create_organization": ("pyrb.modules.org.application.provisioning", "create_organization"),
    "find_organization_id_by_code": (
        "pyrb.modules.org.application.provisioning",
        "find_organization_id_by_code",
    ),
    "get_branch": ("pyrb.modules.org.application.queries", "get_branch"),
    "get_warehouse": ("pyrb.modules.org.application.queries", "get_warehouse"),
    "handle_activate_branch": (
        "pyrb.modules.org.application.commands.branches",
        "handle_activate_branch",
    ),
    "handle_activate_warehouse": (
        "pyrb.modules.org.application.commands.warehouses",
        "handle_activate_warehouse",
    ),
    "handle_create_branch": (
        "pyrb.modules.org.application.commands.branches",
        "handle_create_branch",
    ),
    "handle_create_warehouse": (
        "pyrb.modules.org.application.commands.warehouses",
        "handle_create_warehouse",
    ),
    "handle_deactivate_branch": (
        "pyrb.modules.org.application.commands.branches",
        "handle_deactivate_branch",
    ),
    "handle_deactivate_warehouse": (
        "pyrb.modules.org.application.commands.warehouses",
        "handle_deactivate_warehouse",
    ),
    "handle_provision_organization": (
        "pyrb.modules.org.application.commands.organizations",
        "handle_provision_organization",
    ),
    "list_branches": ("pyrb.modules.org.application.queries", "list_branches"),
    "list_warehouses": ("pyrb.modules.org.application.queries", "list_warehouses"),
    "lock_organization_for_share": (
        "pyrb.modules.org.application.queries",
        "lock_organization_for_share",
    ),
    "warehouse_view": ("pyrb.modules.org.application.queries", "warehouse_view"),
}

__all__ = [
    "LOCATION_PURPOSES",
    "LOCATION_TYPES",
    "BranchHasActiveWarehousesError",
    "BranchInactiveError",
    "BranchNotFoundError",
    "BranchView",
    "LocationNodeView",
    "LocationNotFoundError",
    "LocationView",
    "OrgCodeConflictError",
    "OrganizationAlreadyExistsError",
    "OrganizationInactiveError",
    "OrganizationNotFoundError",
    "OrganizationView",
    "WarehouseNotFoundError",
    "WarehouseView",
    "branch_view",
    "create_organization",
    "find_organization_id_by_code",
    "get_branch",
    "get_location",
    "get_subtree",
    "get_warehouse",
    "handle_activate_branch",
    "handle_activate_warehouse",
    "handle_create_branch",
    "handle_create_warehouse",
    "handle_deactivate_branch",
    "handle_deactivate_warehouse",
    "handle_provision_organization",
    "list_branches",
    "list_locations",
    "list_warehouses",
    "lock_organization_for_share",
    "warehouse_view",
]


def __getattr__(name: str) -> Any:
    try:
        dotted, attr = _LAZY[name]
    except KeyError:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}") from None
    value = getattr(import_module(dotted), attr)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted(__all__)
