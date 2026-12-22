"""Procurement public interface (ADR-026). Foreign modules import this root only.

LAZY by design (PEP 562), matching iam/org/mdm/config/fiscal: an eager facade
would execute application imports whenever a submodule is imported.
"""

from __future__ import annotations

from importlib import import_module
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from pyrb.modules.procurement.application import permissions
    from pyrb.modules.procurement.application.dto import (
        ContractDetailView,
        ContractLineView,
        ContractView,
        GateEntryDetailView,
        GateEntryView,
        PurchaseOrderDetailView,
        PurchaseOrderLineView,
        PurchaseOrderView,
        WeighbridgeStationView,
        WeighbridgeTicketDetailView,
        WeighbridgeTicketView,
        WeighmentEventView,
    )
    from pyrb.modules.procurement.application.queries import (
        contract_detail_view,
        contract_view,
        get_contract,
        get_contract_detail,
        get_gate_entry,
        get_gate_entry_detail,
        get_purchase_order,
        get_purchase_order_detail,
        get_replacement_ticket,
        get_station,
        get_ticket,
        get_ticket_detail,
        list_contracts,
        list_gate_entries,
        list_incomplete_gate_entries,
        list_measurements,
        list_purchase_orders,
        list_stations,
        list_tickets,
        purchase_order_detail_view,
        purchase_order_view,
        station_view,
    )
    from pyrb.modules.procurement.domain.errors import (
        ActiveTicketConflictError,
        CommitmentNotEligibleError,
        ContractExpiredError,
        ContractInUseError,
        ContractNotFoundError,
        DuplicateReferenceError,
        DuplicateStationCodeError,
        GateEntryNotFoundError,
        IdempotencyConflictError,
        InsufficientAllocationError,
        InvalidMeasurementPairError,
        InvalidTransitionError,
        MeasurementMissingError,
        MeasurementNotFoundError,
        MeasurementRoleConflictError,
        MeasurementSequenceInvalidError,
        MeasurementUnitIncompatibleError,
        ProcurementInvalidError,
        ProcurementReferenceInvalidError,
        ProductNotEligibleError,
        PurchaseOrderNotFoundError,
        QuantityInvalidError,
        StationBranchMismatchError,
        StationUnavailableError,
        SupplierNotEligibleError,
        TicketFinalizedError,
        TicketReplacementNotAllowedError,
        TicketVoidedError,
        UnitIncompatibleError,
        VehicleVisitConflictError,
        VersionConflictError,
        WeighbridgeStationNotFoundError,
        WeighbridgeTicketNotFoundError,
        WeightInvalidError,  # noqa: F401  # exported lazily via __getattr__
    )
    from pyrb.modules.procurement.domain.rules import (
        CONSUMING_PO_STATUSES,
        CONTRACT_STATUS_APPROVED,
        CONTRACT_STATUSES,
        PO_STATUSES,
    )
    from pyrb.modules.procurement.domain.weighbridge_rules import (
        GATE_ENTRY_STATUS_CANCELLED,
        GATE_ENTRY_STATUS_DEPARTED,
        GATE_ENTRY_STATUS_REGISTERED,
        GATE_ENTRY_STATUS_WEIGHING,
        GATE_ENTRY_STATUS_WEIGHMENT_COMPLETED,
        MASS_CANONICAL_UNIT_CODE,
        MEASUREMENT_ROLE_EMPTY,
        MEASUREMENT_ROLE_LOADED,
        TICKET_STATUS_FINALIZED,
        TICKET_STATUS_FIRST_WEIGHMENT,
        TICKET_STATUS_OPEN,
        TICKET_STATUS_READY,
        TICKET_STATUS_VOIDED,
    )

_LAZY: dict[str, tuple[str, str]] = {
    "CONSUMING_PO_STATUSES": (
        "pyrb.modules.procurement.domain.rules",
        "CONSUMING_PO_STATUSES",
    ),
    "CONTRACT_STATUSES": ("pyrb.modules.procurement.domain.rules", "CONTRACT_STATUSES"),
    "CONTRACT_STATUS_APPROVED": (
        "pyrb.modules.procurement.domain.rules",
        "CONTRACT_STATUS_APPROVED",
    ),
    "GATE_ENTRY_STATUS_CANCELLED": (
        "pyrb.modules.procurement.domain.weighbridge_rules",
        "GATE_ENTRY_STATUS_CANCELLED",
    ),
    "GATE_ENTRY_STATUS_DEPARTED": (
        "pyrb.modules.procurement.domain.weighbridge_rules",
        "GATE_ENTRY_STATUS_DEPARTED",
    ),
    "GATE_ENTRY_STATUS_REGISTERED": (
        "pyrb.modules.procurement.domain.weighbridge_rules",
        "GATE_ENTRY_STATUS_REGISTERED",
    ),
    "GATE_ENTRY_STATUS_WEIGHING": (
        "pyrb.modules.procurement.domain.weighbridge_rules",
        "GATE_ENTRY_STATUS_WEIGHING",
    ),
    "GATE_ENTRY_STATUS_WEIGHMENT_COMPLETED": (
        "pyrb.modules.procurement.domain.weighbridge_rules",
        "GATE_ENTRY_STATUS_WEIGHMENT_COMPLETED",
    ),
    "MASS_CANONICAL_UNIT_CODE": (
        "pyrb.modules.procurement.domain.weighbridge_rules",
        "MASS_CANONICAL_UNIT_CODE",
    ),
    "MEASUREMENT_ROLE_EMPTY": (
        "pyrb.modules.procurement.domain.weighbridge_rules",
        "MEASUREMENT_ROLE_EMPTY",
    ),
    "MEASUREMENT_ROLE_LOADED": (
        "pyrb.modules.procurement.domain.weighbridge_rules",
        "MEASUREMENT_ROLE_LOADED",
    ),
    "PO_STATUSES": ("pyrb.modules.procurement.domain.rules", "PO_STATUSES"),
    "TICKET_STATUS_FINALIZED": (
        "pyrb.modules.procurement.domain.weighbridge_rules",
        "TICKET_STATUS_FINALIZED",
    ),
    "TICKET_STATUS_FIRST_WEIGHMENT": (
        "pyrb.modules.procurement.domain.weighbridge_rules",
        "TICKET_STATUS_FIRST_WEIGHMENT",
    ),
    "TICKET_STATUS_OPEN": (
        "pyrb.modules.procurement.domain.weighbridge_rules",
        "TICKET_STATUS_OPEN",
    ),
    "TICKET_STATUS_READY": (
        "pyrb.modules.procurement.domain.weighbridge_rules",
        "TICKET_STATUS_READY",
    ),
    "TICKET_STATUS_VOIDED": (
        "pyrb.modules.procurement.domain.weighbridge_rules",
        "TICKET_STATUS_VOIDED",
    ),
    "ActiveTicketConflictError": (
        "pyrb.modules.procurement.domain.errors",
        "ActiveTicketConflictError",
    ),
    "CommitmentNotEligibleError": (
        "pyrb.modules.procurement.domain.errors",
        "CommitmentNotEligibleError",
    ),
    "ContractDetailView": (
        "pyrb.modules.procurement.application.dto",
        "ContractDetailView",
    ),
    "ContractExpiredError": (
        "pyrb.modules.procurement.domain.errors",
        "ContractExpiredError",
    ),
    "ContractInUseError": (
        "pyrb.modules.procurement.domain.errors",
        "ContractInUseError",
    ),
    "ContractLineView": ("pyrb.modules.procurement.application.dto", "ContractLineView"),
    "ContractNotFoundError": (
        "pyrb.modules.procurement.domain.errors",
        "ContractNotFoundError",
    ),
    "ContractView": ("pyrb.modules.procurement.application.dto", "ContractView"),
    "DuplicateReferenceError": (
        "pyrb.modules.procurement.domain.errors",
        "DuplicateReferenceError",
    ),
    "DuplicateStationCodeError": (
        "pyrb.modules.procurement.domain.errors",
        "DuplicateStationCodeError",
    ),
    "GateEntryDetailView": (
        "pyrb.modules.procurement.application.dto",
        "GateEntryDetailView",
    ),
    "GateEntryNotFoundError": (
        "pyrb.modules.procurement.domain.errors",
        "GateEntryNotFoundError",
    ),
    "GateEntryView": ("pyrb.modules.procurement.application.dto", "GateEntryView"),
    "IdempotencyConflictError": (
        "pyrb.modules.procurement.domain.errors",
        "IdempotencyConflictError",
    ),
    "InsufficientAllocationError": (
        "pyrb.modules.procurement.domain.errors",
        "InsufficientAllocationError",
    ),
    "InvalidMeasurementPairError": (
        "pyrb.modules.procurement.domain.errors",
        "InvalidMeasurementPairError",
    ),
    "InvalidTransitionError": (
        "pyrb.modules.procurement.domain.errors",
        "InvalidTransitionError",
    ),
    "MeasurementMissingError": (
        "pyrb.modules.procurement.domain.errors",
        "MeasurementMissingError",
    ),
    "MeasurementNotFoundError": (
        "pyrb.modules.procurement.domain.errors",
        "MeasurementNotFoundError",
    ),
    "MeasurementRoleConflictError": (
        "pyrb.modules.procurement.domain.errors",
        "MeasurementRoleConflictError",
    ),
    "MeasurementSequenceInvalidError": (
        "pyrb.modules.procurement.domain.errors",
        "MeasurementSequenceInvalidError",
    ),
    "MeasurementUnitIncompatibleError": (
        "pyrb.modules.procurement.domain.errors",
        "MeasurementUnitIncompatibleError",
    ),
    "ProcurementInvalidError": (
        "pyrb.modules.procurement.domain.errors",
        "ProcurementInvalidError",
    ),
    "ProcurementReferenceInvalidError": (
        "pyrb.modules.procurement.domain.errors",
        "ProcurementReferenceInvalidError",
    ),
    "ProductNotEligibleError": (
        "pyrb.modules.procurement.domain.errors",
        "ProductNotEligibleError",
    ),
    "PurchaseOrderDetailView": (
        "pyrb.modules.procurement.application.dto",
        "PurchaseOrderDetailView",
    ),
    "PurchaseOrderLineView": (
        "pyrb.modules.procurement.application.dto",
        "PurchaseOrderLineView",
    ),
    "PurchaseOrderNotFoundError": (
        "pyrb.modules.procurement.domain.errors",
        "PurchaseOrderNotFoundError",
    ),
    "PurchaseOrderView": (
        "pyrb.modules.procurement.application.dto",
        "PurchaseOrderView",
    ),
    "QuantityInvalidError": (
        "pyrb.modules.procurement.domain.errors",
        "QuantityInvalidError",
    ),
    "StationBranchMismatchError": (
        "pyrb.modules.procurement.domain.errors",
        "StationBranchMismatchError",
    ),
    "StationUnavailableError": (
        "pyrb.modules.procurement.domain.errors",
        "StationUnavailableError",
    ),
    "SupplierNotEligibleError": (
        "pyrb.modules.procurement.domain.errors",
        "SupplierNotEligibleError",
    ),
    "TicketFinalizedError": (
        "pyrb.modules.procurement.domain.errors",
        "TicketFinalizedError",
    ),
    "TicketReplacementNotAllowedError": (
        "pyrb.modules.procurement.domain.errors",
        "TicketReplacementNotAllowedError",
    ),
    "TicketVoidedError": (
        "pyrb.modules.procurement.domain.errors",
        "TicketVoidedError",
    ),
    "UnitIncompatibleError": (
        "pyrb.modules.procurement.domain.errors",
        "UnitIncompatibleError",
    ),
    "VehicleVisitConflictError": (
        "pyrb.modules.procurement.domain.errors",
        "VehicleVisitConflictError",
    ),
    "VersionConflictError": (
        "pyrb.modules.procurement.domain.errors",
        "VersionConflictError",
    ),
    "WeighbridgeStationNotFoundError": (
        "pyrb.modules.procurement.domain.errors",
        "WeighbridgeStationNotFoundError",
    ),
    "WeighbridgeStationView": (
        "pyrb.modules.procurement.application.dto",
        "WeighbridgeStationView",
    ),
    "WeighbridgeTicketDetailView": (
        "pyrb.modules.procurement.application.dto",
        "WeighbridgeTicketDetailView",
    ),
    "WeighbridgeTicketNotFoundError": (
        "pyrb.modules.procurement.domain.errors",
        "WeighbridgeTicketNotFoundError",
    ),
    "WeighbridgeTicketView": (
        "pyrb.modules.procurement.application.dto",
        "WeighbridgeTicketView",
    ),
    "WeighmentEventView": (
        "pyrb.modules.procurement.application.dto",
        "WeighmentEventView",
    ),
    "contract_detail_view": (
        "pyrb.modules.procurement.application.queries",
        "contract_detail_view",
    ),
    "contract_view": ("pyrb.modules.procurement.application.queries", "contract_view"),
    "get_contract": ("pyrb.modules.procurement.application.queries", "get_contract"),
    "get_contract_detail": (
        "pyrb.modules.procurement.application.queries",
        "get_contract_detail",
    ),
    "get_gate_entry": (
        "pyrb.modules.procurement.application.queries",
        "get_gate_entry",
    ),
    "get_gate_entry_detail": (
        "pyrb.modules.procurement.application.queries",
        "get_gate_entry_detail",
    ),
    "get_purchase_order": (
        "pyrb.modules.procurement.application.queries",
        "get_purchase_order",
    ),
    "get_purchase_order_detail": (
        "pyrb.modules.procurement.application.queries",
        "get_purchase_order_detail",
    ),
    "get_replacement_ticket": (
        "pyrb.modules.procurement.application.queries",
        "get_replacement_ticket",
    ),
    "get_station": ("pyrb.modules.procurement.application.queries", "get_station"),
    "get_ticket": ("pyrb.modules.procurement.application.queries", "get_ticket"),
    "get_ticket_detail": (
        "pyrb.modules.procurement.application.queries",
        "get_ticket_detail",
    ),
    "list_contracts": ("pyrb.modules.procurement.application.queries", "list_contracts"),
    "list_gate_entries": (
        "pyrb.modules.procurement.application.queries",
        "list_gate_entries",
    ),
    "list_incomplete_gate_entries": (
        "pyrb.modules.procurement.application.queries",
        "list_incomplete_gate_entries",
    ),
    "list_measurements": (
        "pyrb.modules.procurement.application.queries",
        "list_measurements",
    ),
    "list_purchase_orders": (
        "pyrb.modules.procurement.application.queries",
        "list_purchase_orders",
    ),
    "list_stations": ("pyrb.modules.procurement.application.queries", "list_stations"),
    "list_tickets": (
        "pyrb.modules.procurement.application.queries",
        "list_tickets",
    ),
    "permissions": ("pyrb.modules.procurement.application", "permissions"),
    "purchase_order_detail_view": (
        "pyrb.modules.procurement.application.queries",
        "purchase_order_detail_view",
    ),
    "purchase_order_view": (
        "pyrb.modules.procurement.application.queries",
        "purchase_order_view",
    ),
    "station_view": ("pyrb.modules.procurement.application.queries", "station_view"),
}

__all__ = [
    "CONSUMING_PO_STATUSES",
    "CONTRACT_STATUSES",
    "CONTRACT_STATUS_APPROVED",
    "GATE_ENTRY_STATUS_CANCELLED",
    "GATE_ENTRY_STATUS_DEPARTED",
    "GATE_ENTRY_STATUS_REGISTERED",
    "GATE_ENTRY_STATUS_WEIGHING",
    "GATE_ENTRY_STATUS_WEIGHMENT_COMPLETED",
    "MASS_CANONICAL_UNIT_CODE",
    "MEASUREMENT_ROLE_EMPTY",
    "MEASUREMENT_ROLE_LOADED",
    "PO_STATUSES",
    "TICKET_STATUS_FINALIZED",
    "TICKET_STATUS_FIRST_WEIGHMENT",
    "TICKET_STATUS_OPEN",
    "TICKET_STATUS_READY",
    "TICKET_STATUS_VOIDED",
    "ActiveTicketConflictError",
    "CommitmentNotEligibleError",
    "ContractDetailView",
    "ContractExpiredError",
    "ContractInUseError",
    "ContractLineView",
    "ContractNotFoundError",
    "ContractView",
    "DuplicateReferenceError",
    "DuplicateStationCodeError",
    "GateEntryDetailView",
    "GateEntryNotFoundError",
    "GateEntryView",
    "IdempotencyConflictError",
    "InsufficientAllocationError",
    "InvalidMeasurementPairError",
    "InvalidTransitionError",
    "MeasurementMissingError",
    "MeasurementNotFoundError",
    "MeasurementRoleConflictError",
    "MeasurementSequenceInvalidError",
    "MeasurementUnitIncompatibleError",
    "ProcurementInvalidError",
    "ProcurementReferenceInvalidError",
    "ProductNotEligibleError",
    "PurchaseOrderDetailView",
    "PurchaseOrderLineView",
    "PurchaseOrderNotFoundError",
    "PurchaseOrderView",
    "QuantityInvalidError",
    "StationBranchMismatchError",
    "StationUnavailableError",
    "SupplierNotEligibleError",
    "TicketFinalizedError",
    "TicketReplacementNotAllowedError",
    "TicketVoidedError",
    "UnitIncompatibleError",
    "VehicleVisitConflictError",
    "VersionConflictError",
    "WeighbridgeStationNotFoundError",
    "WeighbridgeStationView",
    "WeighbridgeTicketDetailView",
    "WeighbridgeTicketNotFoundError",
    "WeighbridgeTicketView",
    "WeighmentEventView",
    "contract_detail_view",
    "contract_view",
    "get_contract",
    "get_contract_detail",
    "get_gate_entry",
    "get_gate_entry_detail",
    "get_purchase_order",
    "get_purchase_order_detail",
    "get_replacement_ticket",
    "get_station",
    "get_ticket",
    "get_ticket_detail",
    "list_contracts",
    "list_gate_entries",
    "list_incomplete_gate_entries",
    "list_measurements",
    "list_purchase_orders",
    "list_stations",
    "list_tickets",
    "permissions",
    "purchase_order_detail_view",
    "purchase_order_view",
    "station_view",
]


def __getattr__(name: str) -> Any:
    try:
        dotted, attr = _LAZY[name]
    except KeyError:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}") from None
    module = import_module(dotted)
    try:
        value = getattr(module, attr)
    except AttributeError:
        # `attr` may itself be a submodule (e.g. `permissions`) not yet imported
        # into the parent package namespace.
        value = import_module(f"{dotted}.{attr}")
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted(__all__)
