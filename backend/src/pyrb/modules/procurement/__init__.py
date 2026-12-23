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
        DeductionPolicyView,
        GateEntryDetailView,
        GateEntryView,
        PurchaseOrderDetailView,
        PurchaseOrderLineView,
        PurchaseOrderView,
        QualityDecisionView,
        QualityEvaluationDeductionView,
        QualityEvaluationDetailView,
        QualityEvaluationView,
        QualityInspectionDetailView,
        QualityInspectionView,
        QualityObservationView,
        QualityParameterView,
        QualitySampleView,
        QualitySpecificationDetailView,
        QualitySpecificationRequirementView,
        QualitySpecificationView,
        WeighbridgeStationView,
        WeighbridgeTicketDetailView,
        WeighbridgeTicketView,
        WeighmentEventView,
    )
    from pyrb.modules.procurement.application.quality_queries import (
        get_current_evaluation,
        get_decision,
        get_evaluation,
        get_inspection,
        get_inspection_detail,
        get_observation,
        get_parameter,
        get_policy,
        get_specification,
        get_specification_detail,
        list_evaluations,
        list_inspections,
        list_observations,
        list_operational_decisions,
        list_operational_inspections,
        list_parameters,
        list_policies,
        list_samples,
        list_specifications,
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
    from pyrb.modules.procurement.application.receipt_queries import (
        get_receipt,
        list_receipts,
        receipt_view,
    )
    from pyrb.modules.procurement.domain.errors import (
        ActiveInspectionConflictError,
        ActiveObservationConflictError,
        ActiveTicketConflictError,
        AmbiguousQualityPolicyError,
        CommitmentNotEligibleError,
        ConflictingObservationError,
        ConflictingQualityDecisionError,
        ContractExpiredError,
        ContractInUseByReceiptsError,
        ContractInUseError,
        ContractNotFoundError,
        DeductionExceedsBasisError,
        DeductionPolicyInUseError,
        DeductionPolicyInvalidError,
        DeductionPolicyNotEligibleError,
        DeductionPolicyNotFoundError,
        DuplicateDeductionError,
        DuplicateDeductionPolicyError,
        DuplicateQualityParameterError,
        DuplicateQualitySpecificationError,
        DuplicateReferenceError,
        DuplicateStationCodeError,
        GateEntryNotFoundError,
        IdempotencyConflictError,
        IneligibleTicketError,
        InsufficientAllocationError,
        InvalidDeductionBasisError,
        InvalidMeasurementPairError,
        InvalidPercentageError,
        InvalidTransitionError,
        MeasurementMissingError,
        MeasurementNotFoundError,
        MeasurementRoleConflictError,
        MeasurementSequenceInvalidError,
        MeasurementUnitIncompatibleError,
        MissingQualitySpecificationError,
        MissingRequiredObservationError,
        NegativeAdjustedQuantityError,
        OverrideNotAuthorizedError,
        ProcurementInvalidError,
        ProcurementReferenceInvalidError,
        ProductNotEligibleError,
        PurchaseOrderInUseError,
        PurchaseOrderNotFoundError,
        PurchaseReceiptInvalidError,
        PurchaseReceiptNotFoundError,
        QualityDecisionNotFoundError,
        QualityDocumentNotDraftError,
        QualityEvaluationMissingError,
        QualityEvaluationNotFoundError,
        QualityEvaluationStaleError,
        QualityInspectionFinalizedError,
        QualityInspectionNotFoundError,
        QualityInspectionSupersededError,
        QualityInspectionVoidedError,
        QualityObservationNotFoundError,
        QualityParameterInUseError,
        QualityParameterInvalidError,
        QualityParameterNotFoundError,
        QualitySampleNotFoundError,
        QualitySpecificationInvalidError,
        QualitySpecificationNotEligibleError,
        QualitySpecificationNotFoundError,
        QuantityInvalidError,
        ReceiptCommitmentNotEligibleError,
        ReceiptCommitmentRequiredError,
        ReceiptDuplicateError,
        ReceiptLineAmbiguousError,
        ReceiptLocationInvalidError,
        ReceiptNotDraftError,
        ReceiptNotPostedError,
        ReceiptOverQuantityError,
        ReceiptQualityNotEligibleError,
        ReceiptReversalNotAllowedError,
        ReceiptSourceNotEligibleError,
        ReceiptUnitIncompatibleError,
        ReceiptWarehouseInvalidError,
        StationBranchMismatchError,
        StationUnavailableError,
        SupplierNotEligibleError,
        TicketFinalizedError,
        TicketReplacementNotAllowedError,
        TicketVoidedError,
        UnitIncompatibleError,
        UnsupportedCalculationStrategyError,
        UnsupportedProductAllocationError,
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
    "PurchaseReceiptInvalidError": (
        "pyrb.modules.procurement.domain.errors",
        "PurchaseReceiptInvalidError",
    ),
    "PurchaseReceiptNotFoundError": (
        "pyrb.modules.procurement.domain.errors",
        "PurchaseReceiptNotFoundError",
    ),
    "PurchaseReceiptView": (
        "pyrb.modules.procurement.application.dto",
        "PurchaseReceiptView",
    ),
    "ReceiptCommitmentNotEligibleError": (
        "pyrb.modules.procurement.domain.errors",
        "ReceiptCommitmentNotEligibleError",
    ),
    "ReceiptCommitmentRequiredError": (
        "pyrb.modules.procurement.domain.errors",
        "ReceiptCommitmentRequiredError",
    ),
    "ReceiptDuplicateError": (
        "pyrb.modules.procurement.domain.errors",
        "ReceiptDuplicateError",
    ),
    "ReceiptLineAmbiguousError": (
        "pyrb.modules.procurement.domain.errors",
        "ReceiptLineAmbiguousError",
    ),
    "ReceiptLocationInvalidError": (
        "pyrb.modules.procurement.domain.errors",
        "ReceiptLocationInvalidError",
    ),
    "ReceiptNotDraftError": (
        "pyrb.modules.procurement.domain.errors",
        "ReceiptNotDraftError",
    ),
    "ReceiptNotPostedError": (
        "pyrb.modules.procurement.domain.errors",
        "ReceiptNotPostedError",
    ),
    "ReceiptOverQuantityError": (
        "pyrb.modules.procurement.domain.errors",
        "ReceiptOverQuantityError",
    ),
    "ReceiptQualityNotEligibleError": (
        "pyrb.modules.procurement.domain.errors",
        "ReceiptQualityNotEligibleError",
    ),
    "ReceiptReversalNotAllowedError": (
        "pyrb.modules.procurement.domain.errors",
        "ReceiptReversalNotAllowedError",
    ),
    "ReceiptSourceNotEligibleError": (
        "pyrb.modules.procurement.domain.errors",
        "ReceiptSourceNotEligibleError",
    ),
    "ReceiptUnitIncompatibleError": (
        "pyrb.modules.procurement.domain.errors",
        "ReceiptUnitIncompatibleError",
    ),
    "ReceiptWarehouseInvalidError": (
        "pyrb.modules.procurement.domain.errors",
        "ReceiptWarehouseInvalidError",
    ),
    "get_receipt": (
        "pyrb.modules.procurement.application.receipt_queries",
        "get_receipt",
    ),
    "list_receipts": (
        "pyrb.modules.procurement.application.receipt_queries",
        "list_receipts",
    ),
    "receipt_view": (
        "pyrb.modules.procurement.application.receipt_queries",
        "receipt_view",
    ),
    "CONSUMING_PO_STATUSES": (
        "pyrb.modules.procurement.domain.rules",
        "CONSUMING_PO_STATUSES",
    ),
    "CONTRACT_STATUSES": (
        "pyrb.modules.procurement.domain.rules",
        "CONTRACT_STATUSES",
    ),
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
    "PO_STATUSES": (
        "pyrb.modules.procurement.domain.rules",
        "PO_STATUSES",
    ),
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
    "ContractInUseByReceiptsError": (
        "pyrb.modules.procurement.domain.errors",
        "ContractInUseByReceiptsError",
    ),
    "ContractInUseError": (
        "pyrb.modules.procurement.domain.errors",
        "ContractInUseError",
    ),
    "ContractLineView": (
        "pyrb.modules.procurement.application.dto",
        "ContractLineView",
    ),
    "ContractNotFoundError": (
        "pyrb.modules.procurement.domain.errors",
        "ContractNotFoundError",
    ),
    "ContractView": (
        "pyrb.modules.procurement.application.dto",
        "ContractView",
    ),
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
    "GateEntryView": (
        "pyrb.modules.procurement.application.dto",
        "GateEntryView",
    ),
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
    "PurchaseOrderInUseError": (
        "pyrb.modules.procurement.domain.errors",
        "PurchaseOrderInUseError",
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
    "contract_view": (
        "pyrb.modules.procurement.application.queries",
        "contract_view",
    ),
    "get_contract": (
        "pyrb.modules.procurement.application.queries",
        "get_contract",
    ),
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
    "get_station": (
        "pyrb.modules.procurement.application.queries",
        "get_station",
    ),
    "get_ticket": (
        "pyrb.modules.procurement.application.queries",
        "get_ticket",
    ),
    "get_ticket_detail": (
        "pyrb.modules.procurement.application.queries",
        "get_ticket_detail",
    ),
    "list_contracts": (
        "pyrb.modules.procurement.application.queries",
        "list_contracts",
    ),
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
    "list_stations": (
        "pyrb.modules.procurement.application.queries",
        "list_stations",
    ),
    "list_tickets": (
        "pyrb.modules.procurement.application.queries",
        "list_tickets",
    ),
    "permissions": (
        "pyrb.modules.procurement.application",
        "permissions",
    ),
    "purchase_order_detail_view": (
        "pyrb.modules.procurement.application.queries",
        "purchase_order_detail_view",
    ),
    "purchase_order_view": (
        "pyrb.modules.procurement.application.queries",
        "purchase_order_view",
    ),
    "station_view": (
        "pyrb.modules.procurement.application.queries",
        "station_view",
    ),
    "ActiveInspectionConflictError": (
        "pyrb.modules.procurement.domain.errors",
        "ActiveInspectionConflictError",
    ),
    "ActiveObservationConflictError": (
        "pyrb.modules.procurement.domain.errors",
        "ActiveObservationConflictError",
    ),
    "AmbiguousQualityPolicyError": (
        "pyrb.modules.procurement.domain.errors",
        "AmbiguousQualityPolicyError",
    ),
    "ConflictingObservationError": (
        "pyrb.modules.procurement.domain.errors",
        "ConflictingObservationError",
    ),
    "ConflictingQualityDecisionError": (
        "pyrb.modules.procurement.domain.errors",
        "ConflictingQualityDecisionError",
    ),
    "DeductionExceedsBasisError": (
        "pyrb.modules.procurement.domain.errors",
        "DeductionExceedsBasisError",
    ),
    "DeductionPolicyInUseError": (
        "pyrb.modules.procurement.domain.errors",
        "DeductionPolicyInUseError",
    ),
    "DeductionPolicyInvalidError": (
        "pyrb.modules.procurement.domain.errors",
        "DeductionPolicyInvalidError",
    ),
    "DeductionPolicyNotEligibleError": (
        "pyrb.modules.procurement.domain.errors",
        "DeductionPolicyNotEligibleError",
    ),
    "DeductionPolicyNotFoundError": (
        "pyrb.modules.procurement.domain.errors",
        "DeductionPolicyNotFoundError",
    ),
    "DuplicateDeductionError": (
        "pyrb.modules.procurement.domain.errors",
        "DuplicateDeductionError",
    ),
    "DuplicateDeductionPolicyError": (
        "pyrb.modules.procurement.domain.errors",
        "DuplicateDeductionPolicyError",
    ),
    "DuplicateQualityParameterError": (
        "pyrb.modules.procurement.domain.errors",
        "DuplicateQualityParameterError",
    ),
    "DuplicateQualitySpecificationError": (
        "pyrb.modules.procurement.domain.errors",
        "DuplicateQualitySpecificationError",
    ),
    "IneligibleTicketError": (
        "pyrb.modules.procurement.domain.errors",
        "IneligibleTicketError",
    ),
    "InvalidDeductionBasisError": (
        "pyrb.modules.procurement.domain.errors",
        "InvalidDeductionBasisError",
    ),
    "InvalidPercentageError": (
        "pyrb.modules.procurement.domain.errors",
        "InvalidPercentageError",
    ),
    "MissingQualitySpecificationError": (
        "pyrb.modules.procurement.domain.errors",
        "MissingQualitySpecificationError",
    ),
    "MissingRequiredObservationError": (
        "pyrb.modules.procurement.domain.errors",
        "MissingRequiredObservationError",
    ),
    "NegativeAdjustedQuantityError": (
        "pyrb.modules.procurement.domain.errors",
        "NegativeAdjustedQuantityError",
    ),
    "OverrideNotAuthorizedError": (
        "pyrb.modules.procurement.domain.errors",
        "OverrideNotAuthorizedError",
    ),
    "QualityDecisionNotFoundError": (
        "pyrb.modules.procurement.domain.errors",
        "QualityDecisionNotFoundError",
    ),
    "QualityDocumentNotDraftError": (
        "pyrb.modules.procurement.domain.errors",
        "QualityDocumentNotDraftError",
    ),
    "QualityEvaluationMissingError": (
        "pyrb.modules.procurement.domain.errors",
        "QualityEvaluationMissingError",
    ),
    "QualityEvaluationNotFoundError": (
        "pyrb.modules.procurement.domain.errors",
        "QualityEvaluationNotFoundError",
    ),
    "QualityEvaluationStaleError": (
        "pyrb.modules.procurement.domain.errors",
        "QualityEvaluationStaleError",
    ),
    "QualityInspectionFinalizedError": (
        "pyrb.modules.procurement.domain.errors",
        "QualityInspectionFinalizedError",
    ),
    "QualityInspectionNotFoundError": (
        "pyrb.modules.procurement.domain.errors",
        "QualityInspectionNotFoundError",
    ),
    "QualityInspectionSupersededError": (
        "pyrb.modules.procurement.domain.errors",
        "QualityInspectionSupersededError",
    ),
    "QualityInspectionVoidedError": (
        "pyrb.modules.procurement.domain.errors",
        "QualityInspectionVoidedError",
    ),
    "QualityObservationNotFoundError": (
        "pyrb.modules.procurement.domain.errors",
        "QualityObservationNotFoundError",
    ),
    "QualityParameterInUseError": (
        "pyrb.modules.procurement.domain.errors",
        "QualityParameterInUseError",
    ),
    "QualityParameterInvalidError": (
        "pyrb.modules.procurement.domain.errors",
        "QualityParameterInvalidError",
    ),
    "QualityParameterNotFoundError": (
        "pyrb.modules.procurement.domain.errors",
        "QualityParameterNotFoundError",
    ),
    "QualitySampleNotFoundError": (
        "pyrb.modules.procurement.domain.errors",
        "QualitySampleNotFoundError",
    ),
    "QualitySpecificationInvalidError": (
        "pyrb.modules.procurement.domain.errors",
        "QualitySpecificationInvalidError",
    ),
    "QualitySpecificationNotEligibleError": (
        "pyrb.modules.procurement.domain.errors",
        "QualitySpecificationNotEligibleError",
    ),
    "QualitySpecificationNotFoundError": (
        "pyrb.modules.procurement.domain.errors",
        "QualitySpecificationNotFoundError",
    ),
    "UnsupportedCalculationStrategyError": (
        "pyrb.modules.procurement.domain.errors",
        "UnsupportedCalculationStrategyError",
    ),
    "UnsupportedProductAllocationError": (
        "pyrb.modules.procurement.domain.errors",
        "UnsupportedProductAllocationError",
    ),
    "DeductionPolicyView": (
        "pyrb.modules.procurement.application.dto",
        "DeductionPolicyView",
    ),
    "QualityDecisionView": (
        "pyrb.modules.procurement.application.dto",
        "QualityDecisionView",
    ),
    "QualityEvaluationDeductionView": (
        "pyrb.modules.procurement.application.dto",
        "QualityEvaluationDeductionView",
    ),
    "QualityEvaluationDetailView": (
        "pyrb.modules.procurement.application.dto",
        "QualityEvaluationDetailView",
    ),
    "QualityEvaluationView": (
        "pyrb.modules.procurement.application.dto",
        "QualityEvaluationView",
    ),
    "QualityInspectionDetailView": (
        "pyrb.modules.procurement.application.dto",
        "QualityInspectionDetailView",
    ),
    "QualityInspectionView": (
        "pyrb.modules.procurement.application.dto",
        "QualityInspectionView",
    ),
    "QualityObservationView": (
        "pyrb.modules.procurement.application.dto",
        "QualityObservationView",
    ),
    "QualityParameterView": (
        "pyrb.modules.procurement.application.dto",
        "QualityParameterView",
    ),
    "QualitySampleView": (
        "pyrb.modules.procurement.application.dto",
        "QualitySampleView",
    ),
    "QualitySpecificationDetailView": (
        "pyrb.modules.procurement.application.dto",
        "QualitySpecificationDetailView",
    ),
    "QualitySpecificationRequirementView": (
        "pyrb.modules.procurement.application.dto",
        "QualitySpecificationRequirementView",
    ),
    "QualitySpecificationView": (
        "pyrb.modules.procurement.application.dto",
        "QualitySpecificationView",
    ),
    "get_current_evaluation": (
        "pyrb.modules.procurement.application.quality_queries",
        "get_current_evaluation",
    ),
    "get_decision": (
        "pyrb.modules.procurement.application.quality_queries",
        "get_decision",
    ),
    "get_evaluation": (
        "pyrb.modules.procurement.application.quality_queries",
        "get_evaluation",
    ),
    "get_inspection": (
        "pyrb.modules.procurement.application.quality_queries",
        "get_inspection",
    ),
    "get_inspection_detail": (
        "pyrb.modules.procurement.application.quality_queries",
        "get_inspection_detail",
    ),
    "get_observation": (
        "pyrb.modules.procurement.application.quality_queries",
        "get_observation",
    ),
    "get_parameter": (
        "pyrb.modules.procurement.application.quality_queries",
        "get_parameter",
    ),
    "get_policy": (
        "pyrb.modules.procurement.application.quality_queries",
        "get_policy",
    ),
    "get_specification": (
        "pyrb.modules.procurement.application.quality_queries",
        "get_specification",
    ),
    "get_specification_detail": (
        "pyrb.modules.procurement.application.quality_queries",
        "get_specification_detail",
    ),
    "list_evaluations": (
        "pyrb.modules.procurement.application.quality_queries",
        "list_evaluations",
    ),
    "list_inspections": (
        "pyrb.modules.procurement.application.quality_queries",
        "list_inspections",
    ),
    "list_observations": (
        "pyrb.modules.procurement.application.quality_queries",
        "list_observations",
    ),
    "list_operational_decisions": (
        "pyrb.modules.procurement.application.quality_queries",
        "list_operational_decisions",
    ),
    "list_operational_inspections": (
        "pyrb.modules.procurement.application.quality_queries",
        "list_operational_inspections",
    ),
    "list_parameters": (
        "pyrb.modules.procurement.application.quality_queries",
        "list_parameters",
    ),
    "list_policies": (
        "pyrb.modules.procurement.application.quality_queries",
        "list_policies",
    ),
    "list_samples": (
        "pyrb.modules.procurement.application.quality_queries",
        "list_samples",
    ),
    "list_specifications": (
        "pyrb.modules.procurement.application.quality_queries",
        "list_specifications",
    ),
    "ReconciliationNotFoundError": (
        "pyrb.modules.procurement.domain.errors",
        "ReconciliationNotFoundError",
    ),
    "ReconciliationDiscrepancyNotFoundError": (
        "pyrb.modules.procurement.domain.errors",
        "ReconciliationDiscrepancyNotFoundError",
    ),
    "SettlementPreparationNotFoundError": (
        "pyrb.modules.procurement.domain.errors",
        "SettlementPreparationNotFoundError",
    ),
    "ReconciliationInvalidError": (
        "pyrb.modules.procurement.domain.errors",
        "ReconciliationInvalidError",
    ),
    "ReconciliationCommitmentNotEligibleError": (
        "pyrb.modules.procurement.domain.errors",
        "ReconciliationCommitmentNotEligibleError",
    ),
    "ReconciliationNoPostedReceiptsError": (
        "pyrb.modules.procurement.domain.errors",
        "ReconciliationNoPostedReceiptsError",
    ),
    "ReconciliationNotEditableError": (
        "pyrb.modules.procurement.domain.errors",
        "ReconciliationNotEditableError",
    ),
    "ReconciliationNotCalculatedError": (
        "pyrb.modules.procurement.domain.errors",
        "ReconciliationNotCalculatedError",
    ),
    "ReconciliationStaleError": (
        "pyrb.modules.procurement.domain.errors",
        "ReconciliationStaleError",
    ),
    "ReconciliationPricingInvalidError": (
        "pyrb.modules.procurement.domain.errors",
        "ReconciliationPricingInvalidError",
    ),
    "ReconciliationCalculationInvalidError": (
        "pyrb.modules.procurement.domain.errors",
        "ReconciliationCalculationInvalidError",
    ),
    "UnresolvedBlockingDiscrepancyError": (
        "pyrb.modules.procurement.domain.errors",
        "UnresolvedBlockingDiscrepancyError",
    ),
    "DiscrepancyAlreadyResolvedError": (
        "pyrb.modules.procurement.domain.errors",
        "DiscrepancyAlreadyResolvedError",
    ),
    "DiscrepancyNotResolvableError": (
        "pyrb.modules.procurement.domain.errors",
        "DiscrepancyNotResolvableError",
    ),
    "SettlementReconciliationNotApprovedError": (
        "pyrb.modules.procurement.domain.errors",
        "SettlementReconciliationNotApprovedError",
    ),
    "DuplicateSettlementPreparationError": (
        "pyrb.modules.procurement.domain.errors",
        "DuplicateSettlementPreparationError",
    ),
    "SettlementPreparationNotCancellableError": (
        "pyrb.modules.procurement.domain.errors",
        "SettlementPreparationNotCancellableError",
    ),
    "ReconciliationSupersedeNotAllowedError": (
        "pyrb.modules.procurement.domain.errors",
        "ReconciliationSupersedeNotAllowedError",
    ),
    "ReconciliationDuplicateError": (
        "pyrb.modules.procurement.domain.errors",
        "ReconciliationDuplicateError",
    ),
    "ReconciliationSupplierNotFoundError": (
        "pyrb.modules.procurement.domain.errors",
        "ReconciliationSupplierNotFoundError",
    ),
    "ReconciliationView": (
        "pyrb.modules.procurement.application.dto",
        "ReconciliationView",
    ),
    "ReconciliationCalculationView": (
        "pyrb.modules.procurement.application.dto",
        "ReconciliationCalculationView",
    ),
    "ReconciliationLineView": (
        "pyrb.modules.procurement.application.dto",
        "ReconciliationLineView",
    ),
    "ReconciliationReceiptView": (
        "pyrb.modules.procurement.application.dto",
        "ReconciliationReceiptView",
    ),
    "ReconciliationAdjustmentView": (
        "pyrb.modules.procurement.application.dto",
        "ReconciliationAdjustmentView",
    ),
    "ReconciliationDiscrepancyView": (
        "pyrb.modules.procurement.application.dto",
        "ReconciliationDiscrepancyView",
    ),
    "SettlementPreparationView": (
        "pyrb.modules.procurement.application.dto",
        "SettlementPreparationView",
    ),
    "ReconciliationBreakdownView": (
        "pyrb.modules.procurement.application.dto",
        "ReconciliationBreakdownView",
    ),
    "SupplierReconciliationCurrencySummaryView": (
        "pyrb.modules.procurement.application.dto",
        "SupplierReconciliationCurrencySummaryView",
    ),
    "SupplierContractSummaryView": (
        "pyrb.modules.procurement.application.dto",
        "SupplierContractSummaryView",
    ),
    "SupplierPurchaseOrderSummaryView": (
        "pyrb.modules.procurement.application.dto",
        "SupplierPurchaseOrderSummaryView",
    ),
    "SupplierReconciliationItemView": (
        "pyrb.modules.procurement.application.dto",
        "SupplierReconciliationItemView",
    ),
    "SupplierSettlementPreparationItemView": (
        "pyrb.modules.procurement.application.dto",
        "SupplierSettlementPreparationItemView",
    ),
    "SupplierReconciliationSummaryView": (
        "pyrb.modules.procurement.application.dto",
        "SupplierReconciliationSummaryView",
    ),
    "get_reconciliation": (
        "pyrb.modules.procurement.application.reconciliation_queries",
        "get_reconciliation",
    ),
    "list_reconciliations": (
        "pyrb.modules.procurement.application.reconciliation_queries",
        "list_reconciliations",
    ),
    "get_reconciliation_breakdown": (
        "pyrb.modules.procurement.application.reconciliation_queries",
        "get_reconciliation_breakdown",
    ),
    "list_reconciliation_calculations": (
        "pyrb.modules.procurement.application.reconciliation_queries",
        "list_reconciliation_calculations",
    ),
    "list_reconciliation_discrepancies": (
        "pyrb.modules.procurement.application.reconciliation_queries",
        "list_reconciliation_discrepancies",
    ),
    "get_settlement_preparation": (
        "pyrb.modules.procurement.application.reconciliation_queries",
        "get_settlement_preparation",
    ),
    "list_settlement_preparations": (
        "pyrb.modules.procurement.application.reconciliation_queries",
        "list_settlement_preparations",
    ),
    "get_supplier_reconciliation_summary": (
        "pyrb.modules.procurement.application.reconciliation_queries",
        "get_supplier_reconciliation_summary",
    ),
    "DiscrepancyRequiresUpstreamCorrectionError": (
        "pyrb.modules.procurement.domain.errors",
        "DiscrepancyRequiresUpstreamCorrectionError",
    ),
    "ReconciliationLineDiscrepancySummaryView": (
        "pyrb.modules.procurement.application.dto",
        "ReconciliationLineDiscrepancySummaryView",
    ),
    "ContractReconciliationLineSummaryView": (
        "pyrb.modules.procurement.application.dto",
        "ContractReconciliationLineSummaryView",
    ),
    "ContractReconciliationItemView": (
        "pyrb.modules.procurement.application.dto",
        "ContractReconciliationItemView",
    ),
    "ContractReconciliationDiscrepancySummaryView": (
        "pyrb.modules.procurement.application.dto",
        "ContractReconciliationDiscrepancySummaryView",
    ),
    "ContractReconciliationSummaryView": (
        "pyrb.modules.procurement.application.dto",
        "ContractReconciliationSummaryView",
    ),
    "get_contract_reconciliation_summary": (
        "pyrb.modules.procurement.application.reconciliation_queries",
        "get_contract_reconciliation_summary",
    ),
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
    "ActiveInspectionConflictError",
    "ActiveObservationConflictError",
    "ActiveTicketConflictError",
    "AmbiguousQualityPolicyError",
    "CommitmentNotEligibleError",
    "ConflictingObservationError",
    "ConflictingQualityDecisionError",
    "ContractDetailView",
    "ContractExpiredError",
    "ContractInUseByReceiptsError",
    "ContractInUseError",
    "ContractLineView",
    "ContractNotFoundError",
    "ContractReconciliationDiscrepancySummaryView",
    "ContractReconciliationItemView",
    "ContractReconciliationLineSummaryView",
    "ContractReconciliationSummaryView",
    "ContractView",
    "DeductionExceedsBasisError",
    "DeductionPolicyInUseError",
    "DeductionPolicyInvalidError",
    "DeductionPolicyNotEligibleError",
    "DeductionPolicyNotFoundError",
    "DeductionPolicyView",
    "DiscrepancyAlreadyResolvedError",
    "DiscrepancyNotResolvableError",
    "DiscrepancyRequiresUpstreamCorrectionError",
    "DuplicateDeductionError",
    "DuplicateDeductionPolicyError",
    "DuplicateQualityParameterError",
    "DuplicateQualitySpecificationError",
    "DuplicateReferenceError",
    "DuplicateSettlementPreparationError",
    "DuplicateStationCodeError",
    "GateEntryDetailView",
    "GateEntryNotFoundError",
    "GateEntryView",
    "IdempotencyConflictError",
    "IneligibleTicketError",
    "InsufficientAllocationError",
    "InvalidDeductionBasisError",
    "InvalidMeasurementPairError",
    "InvalidPercentageError",
    "InvalidTransitionError",
    "MeasurementMissingError",
    "MeasurementNotFoundError",
    "MeasurementRoleConflictError",
    "MeasurementSequenceInvalidError",
    "MeasurementUnitIncompatibleError",
    "MissingQualitySpecificationError",
    "MissingRequiredObservationError",
    "NegativeAdjustedQuantityError",
    "OverrideNotAuthorizedError",
    "ProcurementInvalidError",
    "ProcurementReferenceInvalidError",
    "ProductNotEligibleError",
    "PurchaseOrderDetailView",
    "PurchaseOrderInUseError",
    "PurchaseOrderLineView",
    "PurchaseOrderNotFoundError",
    "PurchaseOrderView",
    "PurchaseReceiptInvalidError",
    "PurchaseReceiptNotFoundError",
    "PurchaseReceiptView",
    "QualityDecisionNotFoundError",
    "QualityDecisionView",
    "QualityDocumentNotDraftError",
    "QualityEvaluationDeductionView",
    "QualityEvaluationDetailView",
    "QualityEvaluationMissingError",
    "QualityEvaluationNotFoundError",
    "QualityEvaluationStaleError",
    "QualityEvaluationView",
    "QualityInspectionDetailView",
    "QualityInspectionFinalizedError",
    "QualityInspectionNotFoundError",
    "QualityInspectionSupersededError",
    "QualityInspectionView",
    "QualityInspectionVoidedError",
    "QualityObservationNotFoundError",
    "QualityObservationView",
    "QualityParameterInUseError",
    "QualityParameterInvalidError",
    "QualityParameterNotFoundError",
    "QualityParameterView",
    "QualitySampleNotFoundError",
    "QualitySampleView",
    "QualitySpecificationDetailView",
    "QualitySpecificationInvalidError",
    "QualitySpecificationNotEligibleError",
    "QualitySpecificationNotFoundError",
    "QualitySpecificationRequirementView",
    "QualitySpecificationView",
    "QuantityInvalidError",
    "ReceiptCommitmentNotEligibleError",
    "ReceiptCommitmentRequiredError",
    "ReceiptDuplicateError",
    "ReceiptLineAmbiguousError",
    "ReceiptLocationInvalidError",
    "ReceiptNotDraftError",
    "ReceiptNotPostedError",
    "ReceiptOverQuantityError",
    "ReceiptQualityNotEligibleError",
    "ReceiptReversalNotAllowedError",
    "ReceiptSourceNotEligibleError",
    "ReceiptUnitIncompatibleError",
    "ReceiptWarehouseInvalidError",
    "ReconciliationAdjustmentView",
    "ReconciliationBreakdownView",
    "ReconciliationCalculationInvalidError",
    "ReconciliationCalculationView",
    "ReconciliationCommitmentNotEligibleError",
    "ReconciliationDiscrepancyNotFoundError",
    "ReconciliationDiscrepancyView",
    "ReconciliationDuplicateError",
    "ReconciliationInvalidError",
    "ReconciliationLineDiscrepancySummaryView",
    "ReconciliationLineView",
    "ReconciliationNoPostedReceiptsError",
    "ReconciliationNotCalculatedError",
    "ReconciliationNotEditableError",
    "ReconciliationNotFoundError",
    "ReconciliationPricingInvalidError",
    "ReconciliationReceiptView",
    "ReconciliationStaleError",
    "ReconciliationSupersedeNotAllowedError",
    "ReconciliationSupplierNotFoundError",
    "ReconciliationView",
    "SettlementPreparationNotCancellableError",
    "SettlementPreparationNotFoundError",
    "SettlementPreparationView",
    "SettlementReconciliationNotApprovedError",
    "StationBranchMismatchError",
    "StationUnavailableError",
    "SupplierContractSummaryView",
    "SupplierNotEligibleError",
    "SupplierPurchaseOrderSummaryView",
    "SupplierReconciliationCurrencySummaryView",
    "SupplierReconciliationItemView",
    "SupplierReconciliationSummaryView",
    "SupplierSettlementPreparationItemView",
    "TicketFinalizedError",
    "TicketReplacementNotAllowedError",
    "TicketVoidedError",
    "UnitIncompatibleError",
    "UnresolvedBlockingDiscrepancyError",
    "UnsupportedCalculationStrategyError",
    "UnsupportedProductAllocationError",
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
    "get_contract_reconciliation_summary",
    "get_current_evaluation",
    "get_decision",
    "get_evaluation",
    "get_gate_entry",
    "get_gate_entry_detail",
    "get_inspection",
    "get_inspection_detail",
    "get_observation",
    "get_parameter",
    "get_policy",
    "get_purchase_order",
    "get_purchase_order_detail",
    "get_receipt",
    "get_reconciliation",
    "get_reconciliation_breakdown",
    "get_replacement_ticket",
    "get_settlement_preparation",
    "get_specification",
    "get_specification_detail",
    "get_station",
    "get_supplier_reconciliation_summary",
    "get_ticket",
    "get_ticket_detail",
    "list_contracts",
    "list_evaluations",
    "list_gate_entries",
    "list_incomplete_gate_entries",
    "list_inspections",
    "list_measurements",
    "list_observations",
    "list_operational_decisions",
    "list_operational_inspections",
    "list_parameters",
    "list_policies",
    "list_purchase_orders",
    "list_receipts",
    "list_reconciliation_calculations",
    "list_reconciliation_discrepancies",
    "list_reconciliations",
    "list_samples",
    "list_settlement_preparations",
    "list_specifications",
    "list_stations",
    "list_tickets",
    "permissions",
    "purchase_order_detail_view",
    "purchase_order_view",
    "receipt_view",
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
