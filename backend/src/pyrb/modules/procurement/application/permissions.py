"""Procurement permission codes. Seeded by migration 0036 (frozen literals there).

Organization-scoped in P3.1; every document requires a branch_id validated
against the organization. Descriptions MUST match migration 0036 (contract test
pins both).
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
)
