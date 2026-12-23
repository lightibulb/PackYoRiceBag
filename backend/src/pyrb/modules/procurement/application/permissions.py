"""Procurement permission codes. Seeded by migration 0036 (frozen literals there).

Organization-scoped in P3.1 and P3.2; every document requires a branch_id
validated against the organization. Descriptions MUST match migrations 0036/0037
(contract tests pin both).
"""

from __future__ import annotations

from typing import Final

CONTRACTS_READ: Final = "procurement:contracts.read"
CONTRACTS_CREATE: Final = "procurement:contracts.create"
CONTRACTS_UPDATE: Final = "procurement:contracts.update"
CONTRACTS_SUBMIT: Final = "procurement:contracts.submit"
CONTRACTS_APPROVE: Final = "procurement:contracts.approve"
CONTRACTS_AMEND: Final = "procurement:contracts.amend"
CONTRACTS_CANCEL: Final = "procurement:contracts.cancel"
CONTRACTS_CLOSE: Final = "procurement:contracts.close"
PURCHASE_ORDERS_READ: Final = "procurement:purchase_orders.read"
PURCHASE_ORDERS_CREATE: Final = "procurement:purchase_orders.create"
PURCHASE_ORDERS_UPDATE: Final = "procurement:purchase_orders.update"
PURCHASE_ORDERS_SUBMIT: Final = "procurement:purchase_orders.submit"
PURCHASE_ORDERS_APPROVE: Final = "procurement:purchase_orders.approve"
PURCHASE_ORDERS_ISSUE: Final = "procurement:purchase_orders.issue"
PURCHASE_ORDERS_CANCEL: Final = "procurement:purchase_orders.cancel"
GATE_ENTRIES_READ: Final = "procurement:gate_entries.read"
GATE_ENTRIES_REGISTER: Final = "procurement:gate_entries.register"
GATE_ENTRIES_DEPART: Final = "procurement:gate_entries.depart"
WEIGHBRIDGE_STATIONS_READ: Final = "procurement:weighbridge_stations.read"
WEIGHBRIDGE_STATIONS_MANAGE: Final = "procurement:weighbridge_stations.manage"
WEIGHBRIDGE_TICKETS_READ: Final = "procurement:weighbridge_tickets.read"
WEIGHBRIDGE_TICKETS_CREATE: Final = "procurement:weighbridge_tickets.create"
WEIGHBRIDGE_TICKETS_WEIGH: Final = "procurement:weighbridge_tickets.weigh"
WEIGHBRIDGE_TICKETS_REWEIGH: Final = "procurement:weighbridge_tickets.reweigh"
WEIGHBRIDGE_TICKETS_FINALIZE: Final = "procurement:weighbridge_tickets.finalize"
WEIGHBRIDGE_TICKETS_VOID: Final = "procurement:weighbridge_tickets.void"
OPERATIONS_READ: Final = "procurement:operations.read"
QUALITY_SPECIFICATIONS_READ: Final = "procurement:quality_specifications.read"
QUALITY_SPECIFICATIONS_MANAGE: Final = "procurement:quality_specifications.manage"
QUALITY_SPECIFICATIONS_APPROVE: Final = "procurement:quality_specifications.approve"
QUALITY_INSPECTIONS_READ: Final = "procurement:quality_inspections.read"
QUALITY_INSPECTIONS_CREATE: Final = "procurement:quality_inspections.create"
QUALITY_INSPECTIONS_RECORD: Final = "procurement:quality_inspections.record"
QUALITY_INSPECTIONS_EVALUATE: Final = "procurement:quality_inspections.evaluate"
QUALITY_INSPECTIONS_FINALIZE: Final = "procurement:quality_inspections.finalize"
QUALITY_INSPECTIONS_OVERRIDE: Final = "procurement:quality_inspections.override"
QUALITY_INSPECTIONS_REINSPECT: Final = "procurement:quality_inspections.reinspect"
QUALITY_INSPECTIONS_VOID: Final = "procurement:quality_inspections.void"
QUALITY_OPERATIONS_READ: Final = "procurement:quality_operations.read"
PURCHASE_RECEIPTS_READ: Final = "procurement:purchase_receipts.read"
PURCHASE_RECEIPTS_CREATE: Final = "procurement:purchase_receipts.create"
PURCHASE_RECEIPTS_UPDATE: Final = "procurement:purchase_receipts.update"
PURCHASE_RECEIPTS_POST: Final = "procurement:purchase_receipts.post"
PURCHASE_RECEIPTS_CANCEL: Final = "procurement:purchase_receipts.cancel"
PURCHASE_RECEIPTS_REVERSE: Final = "procurement:purchase_receipts.reverse"
RECONCILIATIONS_READ: Final = "procurement:reconciliations.read"
RECONCILIATIONS_CREATE: Final = "procurement:reconciliations.create"
RECONCILIATIONS_CALCULATE: Final = "procurement:reconciliations.calculate"
RECONCILIATIONS_RESOLVE_DISCREPANCY: Final = "procurement:reconciliations.resolve_discrepancy"
RECONCILIATIONS_APPROVE: Final = "procurement:reconciliations.approve"
RECONCILIATIONS_CANCEL: Final = "procurement:reconciliations.cancel"
RECONCILIATIONS_SUPERSEDE: Final = "procurement:reconciliations.supersede"
SETTLEMENT_PREPARATIONS_READ: Final = "procurement:settlement_preparations.read"
SETTLEMENT_PREPARATIONS_PREPARE: Final = "procurement:settlement_preparations.prepare"
SETTLEMENT_PREPARATIONS_CANCEL: Final = "procurement:settlement_preparations.cancel"

PERMISSIONS: Final[tuple[tuple[str, str], ...]] = (
    (CONTRACTS_READ, "List and view procurement contracts and their lines."),
    (CONTRACTS_CREATE, "Create procurement contracts and draft lines."),
    (CONTRACTS_UPDATE, "Update draft procurement contract headers and lines."),
    (CONTRACTS_SUBMIT, "Submit a draft procurement contract for approval."),
    (CONTRACTS_APPROVE, "Approve a pending procurement contract."),
    (CONTRACTS_AMEND, "Amend an approved procurement contract with a recorded revision."),
    (CONTRACTS_CANCEL, "Cancel a procurement contract."),
    (CONTRACTS_CLOSE, "Close an approved procurement contract."),
    (PURCHASE_ORDERS_READ, "List and view purchase orders and their lines."),
    (PURCHASE_ORDERS_CREATE, "Create purchase orders and draft lines."),
    (PURCHASE_ORDERS_UPDATE, "Update draft purchase order headers and lines."),
    (PURCHASE_ORDERS_SUBMIT, "Submit a draft purchase order for approval."),
    (PURCHASE_ORDERS_APPROVE, "Approve a pending purchase order and consume contract allocation."),
    (PURCHASE_ORDERS_ISSUE, "Issue an approved purchase order to the supplier."),
    (PURCHASE_ORDERS_CANCEL, "Cancel a purchase order and release contract allocation."),
    (GATE_ENTRIES_READ, "List and view gate entries."),
    (
        GATE_ENTRIES_REGISTER,
        "Register, update, and cancel gate entries and procurement references.",
    ),
    (GATE_ENTRIES_DEPART, "Record vehicle departure from the mill."),
    (WEIGHBRIDGE_STATIONS_READ, "List and view weighbridge stations."),
    (WEIGHBRIDGE_STATIONS_MANAGE, "Create, update, activate, and deactivate weighbridge stations."),
    (WEIGHBRIDGE_TICKETS_READ, "List and view weighbridge tickets and measurement history."),
    (WEIGHBRIDGE_TICKETS_CREATE, "Create weighbridge tickets and replacement tickets."),
    (WEIGHBRIDGE_TICKETS_WEIGH, "Record loaded and empty weighment events."),
    (WEIGHBRIDGE_TICKETS_REWEIGH, "Record a controlled reweigh superseding an active measurement."),
    (
        WEIGHBRIDGE_TICKETS_FINALIZE,
        "Finalize a weighbridge ticket and calculate physical net load.",
    ),
    (WEIGHBRIDGE_TICKETS_VOID, "Void a weighbridge ticket with a reason."),
    (OPERATIONS_READ, "View bounded gate and weighbridge operational queries."),
    (
        QUALITY_SPECIFICATIONS_READ,
        "List and view quality specifications, deduction policies, and parameter definitions.",
    ),
    (
        QUALITY_SPECIFICATIONS_MANAGE,
        "Create/update draft specifications, policies, and parameter definitions.",
    ),
    (
        QUALITY_SPECIFICATIONS_APPROVE,
        "Approve, activate, and retire quality specifications and deduction policies.",
    ),
    (
        QUALITY_INSPECTIONS_READ,
        "List/view inspections, samples, observations, evaluations, and decisions.",
    ),
    (
        QUALITY_INSPECTIONS_CREATE,
        "Create quality inspections for eligible finalized weighbridge tickets.",
    ),
    (
        QUALITY_INSPECTIONS_RECORD,
        "Record and correct quality samples and observations.",
    ),
    (
        QUALITY_INSPECTIONS_EVALUATE,
        "Evaluate quality inspections and submit them for review.",
    ),
    (QUALITY_INSPECTIONS_FINALIZE, "Finalize quality decisions."),
    (
        QUALITY_INSPECTIONS_OVERRIDE,
        "Authorize manual overrides and conditional acceptance.",
    ),
    (
        QUALITY_INSPECTIONS_REINSPECT,
        "Request reinspection of an existing quality inspection.",
    ),
    (QUALITY_INSPECTIONS_VOID, "Void quality inspections with a reason."),
    (QUALITY_OPERATIONS_READ, "View bounded quality operational queries."),
    (PURCHASE_RECEIPTS_READ, "List and view purchase receipts and their receiving evidence."),
    (
        PURCHASE_RECEIPTS_CREATE,
        "Create draft purchase receipts from eligible quality decisions.",
    ),
    (PURCHASE_RECEIPTS_UPDATE, "Update permitted draft purchase receipt fields."),
    (
        PURCHASE_RECEIPTS_POST,
        "Post purchase receipts and create authoritative inventory movements.",
    ),
    (PURCHASE_RECEIPTS_CANCEL, "Cancel draft purchase receipts with a reason."),
    (
        PURCHASE_RECEIPTS_REVERSE,
        "Reverse posted purchase receipts with a compensating movement.",
    ),
    (
        RECONCILIATIONS_READ,
        "List and view procurement reconciliations, breakdowns, and discrepancies.",
    ),
    (
        RECONCILIATIONS_CREATE,
        "Create draft procurement reconciliations from commitments.",
    ),
    (
        RECONCILIATIONS_CALCULATE,
        "Calculate and recalculate procurement reconciliation snapshots.",
    ),
    (
        RECONCILIATIONS_RESOLVE_DISCREPANCY,
        "Resolve open reconciliation discrepancies with a reason.",
    ),
    (
        RECONCILIATIONS_APPROVE,
        "Approve calculated procurement reconciliations.",
    ),
    (
        RECONCILIATIONS_CANCEL,
        "Cancel draft or calculated procurement reconciliations with a reason.",
    ),
    (
        RECONCILIATIONS_SUPERSEDE,
        "Supersede an approved procurement reconciliation with a new draft.",
    ),
    (
        SETTLEMENT_PREPARATIONS_READ,
        "List and view settlement preparation records and supplier summaries.",
    ),
    (
        SETTLEMENT_PREPARATIONS_PREPARE,
        "Prepare idempotent supplier settlement preparation records.",
    ),
    (
        SETTLEMENT_PREPARATIONS_CANCEL,
        "Cancel prepared settlement preparation records with a reason.",
    ),
)
