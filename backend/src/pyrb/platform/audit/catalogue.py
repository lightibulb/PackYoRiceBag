"""Stable audit event identifiers.

Action identifiers are stable machine strings, never human sentences. Categories,
outcomes, actor types and severities are controlled vocabularies enforced by
database CHECK constraints in migration 0009.
"""

from __future__ import annotations

from typing import Final

# Categories
CATEGORY_AUTH: Final = "auth"
CATEGORY_ACCESS_CONTROL: Final = "access_control"
CATEGORY_ORGANIZATIONAL: Final = "organizational"
CATEGORY_SYSTEM_CONFIG: Final = "system_config"
CATEGORY_BUSINESS: Final = "business"
# Added by P1.5; migration 0012 extends ck_audit_event_category.
CATEGORY_FISCAL: Final = "fiscal"

# Outcomes
OUTCOME_SUCCESS: Final = "success"
OUTCOME_DENIED: Final = "denied"
OUTCOME_FAILED: Final = "failed"

# Actor types
ACTOR_USER: Final = "user"
ACTOR_SYSTEM: Final = "system"
ACTOR_SERVICE: Final = "service"
ACTOR_ANONYMOUS: Final = "anonymous"

# Severities
SEVERITY_INFO: Final = "info"
SEVERITY_WARNING: Final = "warning"
SEVERITY_CRITICAL: Final = "critical"

# --- Authentication and session activity ---
AUTH_LOGIN_SUCCEEDED: Final = "auth.login.succeeded"
AUTH_LOGIN_FAILED: Final = "auth.login.failed"
AUTH_LOGOUT: Final = "auth.logout"
AUTH_SESSION_REVOKED: Final = "auth.session.revoked"
AUTH_ACCOUNT_LOCKED: Final = "auth.account.locked"

# --- User and access-control activity ---
IAM_USER_CREATED: Final = "iam.user.created"
IAM_USER_DEACTIVATED: Final = "iam.user.deactivated"
IAM_USER_ACTIVATED: Final = "iam.user.activated"
IAM_ROLE_CREATED: Final = "iam.role.created"
IAM_ROLE_PERMISSIONS_UPDATED: Final = "iam.role.permissions.updated"
IAM_MEMBERSHIP_GRANTED: Final = "iam.membership.granted"
IAM_MEMBERSHIP_REVOKED: Final = "iam.membership.revoked"
IAM_ROLE_GRANTED: Final = "iam.role.granted"
IAM_ROLE_REVOKED: Final = "iam.role.revoked"

# --- Organizational activity ---
ORG_BRANCH_CREATED: Final = "org.branch.created"
ORG_BRANCH_DEACTIVATED: Final = "org.branch.deactivated"
ORG_WAREHOUSE_CREATED: Final = "org.warehouse.created"
ORG_WAREHOUSE_DEACTIVATED: Final = "org.warehouse.deactivated"


# --- Fiscal calendar and period activity (P1.5) ---
FISCAL_YEAR_CREATED: Final = "fiscal.year.created"
FISCAL_YEAR_CLOSED: Final = "fiscal.year.closed"
FISCAL_PERIOD_CREATED: Final = "fiscal.period.created"
FISCAL_PERIODS_GENERATED: Final = "fiscal.periods.generated"
FISCAL_PERIOD_CLOSED: Final = "fiscal.period.closed"
FISCAL_PERIOD_REOPENED: Final = "fiscal.period.reopened"

IAM_PLATFORM_ROLE_REVOKED: Final = "iam.platform.role.revoked"

# --- Batch D: previously uncovered administrative mutations ---
IAM_ROLE_UPDATED: Final = "iam.role.updated"
IAM_ROLE_DEACTIVATED: Final = "iam.role.deactivated"
ORG_BRANCH_ACTIVATED: Final = "org.branch.activated"
ORG_WAREHOUSE_ACTIVATED: Final = "org.warehouse.activated"
IAM_BOOTSTRAP_ORGANIZATION_ADMIN: Final = "iam.bootstrap.organization_admin"
IAM_BOOTSTRAP_PLATFORM_ADMIN: Final = "iam.bootstrap.platform_admin"
ORG_ORGANIZATION_PROVISIONED: Final = "org.organization.provisioned"

# --- Configuration activity (Batch M: previously declared only in the module) ---
CONFIG_VALUE_UPDATED: Final = "config.value.updated"
CONFIG_VALUE_RESET: Final = "config.value.reset"

# --- P1R-2: one-time installation + platform-continuity denials ---
IAM_BOOTSTRAP_INSTALLATION: Final = "iam.bootstrap.installation"
IAM_PLATFORM_ROLE_REVOKE_DENIED: Final = "iam.platform.role.revoke_denied"

# --- P2.1: party master data (mdm) ---
MDM_PARTY_CREATED: Final = "mdm.party.created"
MDM_PARTY_UPDATED: Final = "mdm.party.updated"
MDM_PARTY_DEACTIVATED: Final = "mdm.party.deactivated"
MDM_PARTY_REACTIVATED: Final = "mdm.party.reactivated"
MDM_PARTY_ROLE_ASSIGNED: Final = "mdm.party_role.assigned"
MDM_PARTY_ROLE_DEACTIVATED: Final = "mdm.party_role.deactivated"
MDM_PARTY_CONTACT_CREATED: Final = "mdm.party_contact.created"
MDM_PARTY_CONTACT_UPDATED: Final = "mdm.party_contact.updated"
MDM_PARTY_CONTACT_DEACTIVATED: Final = "mdm.party_contact.deactivated"
MDM_PARTY_CONTACT_REACTIVATED: Final = "mdm.party_contact.reactivated"
MDM_PARTY_ADDRESS_CREATED: Final = "mdm.party_address.created"
MDM_PARTY_ADDRESS_UPDATED: Final = "mdm.party_address.updated"
MDM_PARTY_ADDRESS_DEACTIVATED: Final = "mdm.party_address.deactivated"
MDM_PARTY_ADDRESS_REACTIVATED: Final = "mdm.party_address.reactivated"

# --- P2.2: product catalogue (mdm) ---
MDM_PRODUCT_CREATED: Final = "mdm.product.created"
MDM_PRODUCT_UPDATED: Final = "mdm.product.updated"
MDM_PRODUCT_DEACTIVATED: Final = "mdm.product.deactivated"
MDM_PRODUCT_REACTIVATED: Final = "mdm.product.reactivated"
MDM_PRODUCT_CATEGORY_CREATED: Final = "mdm.product_category.created"
MDM_PRODUCT_CATEGORY_UPDATED: Final = "mdm.product_category.updated"
MDM_PRODUCT_CATEGORY_REPARENTED: Final = "mdm.product_category.reparented"
MDM_PRODUCT_CATEGORY_DEACTIVATED: Final = "mdm.product_category.deactivated"
MDM_PRODUCT_CATEGORY_REACTIVATED: Final = "mdm.product_category.reactivated"
MDM_PRODUCT_ATTRIBUTE_CREATED: Final = "mdm.product_attribute.created"
MDM_PRODUCT_ATTRIBUTE_UPDATED: Final = "mdm.product_attribute.updated"
MDM_PRODUCT_ATTRIBUTE_DEACTIVATED: Final = "mdm.product_attribute.deactivated"
MDM_PRODUCT_ATTRIBUTE_REACTIVATED: Final = "mdm.product_attribute.reactivated"
MDM_PRODUCT_VARIANT_CREATED: Final = "mdm.product_variant.created"
MDM_PRODUCT_VARIANT_UPDATED: Final = "mdm.product_variant.updated"
MDM_PRODUCT_VARIANT_DEACTIVATED: Final = "mdm.product_variant.deactivated"
MDM_PRODUCT_VARIANT_REACTIVATED: Final = "mdm.product_variant.reactivated"

# --- P2.3: units of measurement (mdm) ---
MDM_UNITS_PROVISIONED: Final = "mdm.units.provisioned"
MDM_UNIT_CREATED: Final = "mdm.unit.created"
MDM_UNIT_UPDATED: Final = "mdm.unit.updated"
MDM_UNIT_DEACTIVATED: Final = "mdm.unit.deactivated"
MDM_UNIT_REACTIVATED: Final = "mdm.unit.reactivated"
MDM_PRODUCT_UNIT_ASSIGNED: Final = "mdm.product_unit.assigned"
MDM_PRODUCT_UNIT_BASE_CHANGED: Final = "mdm.product_unit.base_changed"
MDM_PRODUCT_UNIT_DEACTIVATED: Final = "mdm.product_unit.deactivated"
MDM_PRODUCT_UNIT_REACTIVATED: Final = "mdm.product_unit.reactivated"
MDM_PRODUCT_CONVERSION_CREATED: Final = "mdm.product_conversion.created"
MDM_PRODUCT_CONVERSION_DEACTIVATED: Final = "mdm.product_conversion.deactivated"
MDM_PRODUCT_CONVERSION_REACTIVATED: Final = "mdm.product_conversion.reactivated"

# --- P2.4: storage locations (org) ---
ORG_STORAGE_LOCATION_CREATED: Final = "org.storage_location.created"
ORG_STORAGE_LOCATION_UPDATED: Final = "org.storage_location.updated"
ORG_STORAGE_LOCATION_REPARENTED: Final = "org.storage_location.reparented"
ORG_STORAGE_LOCATION_DEACTIVATED: Final = "org.storage_location.deactivated"
ORG_STORAGE_LOCATION_REACTIVATED: Final = "org.storage_location.reactivated"

# --- P2.5: master-data governance and import (mdm) ---
MDM_IMPORT_CREATED: Final = "mdm.import.created"
MDM_IMPORT_PREVIEWED: Final = "mdm.import.previewed"
MDM_IMPORT_EXECUTED: Final = "mdm.import.executed"
MDM_IMPORT_FINISHED: Final = "mdm.import.finished"
MDM_IMPORT_FAILED: Final = "mdm.import.failed"
MDM_MASTER_DATA_EXPORTED: Final = "mdm.master_data.exported"

# --- Phase 2 remediation F4: approval is a distinct governance decision ---
MDM_IMPORT_APPROVED: Final = "mdm.import.approved"

# --- P2R-F5: raw import payload retention enforcement ---
MDM_IMPORT_PAYLOADS_PURGED: Final = "mdm.import.payloads_purged"

# --- D10: abandoned import expiration lifecycle transition ---
MDM_IMPORT_EXPIRED: Final = "mdm.import.expired"

# --- P3.1: procurement contracts and purchase orders ---
PROCUREMENT_CONTRACT_CREATED: Final = "procurement.contract.created"
PROCUREMENT_CONTRACT_UPDATED: Final = "procurement.contract.updated"
PROCUREMENT_CONTRACT_SUBMITTED: Final = "procurement.contract.submitted"
PROCUREMENT_CONTRACT_APPROVED: Final = "procurement.contract.approved"
PROCUREMENT_CONTRACT_AMENDED: Final = "procurement.contract.amended"
PROCUREMENT_CONTRACT_CANCELLED: Final = "procurement.contract.cancelled"
PROCUREMENT_CONTRACT_CLOSED: Final = "procurement.contract.closed"
PROCUREMENT_PURCHASE_ORDER_CREATED: Final = "procurement.purchase_order.created"
PROCUREMENT_PURCHASE_ORDER_UPDATED: Final = "procurement.purchase_order.updated"
PROCUREMENT_PURCHASE_ORDER_SUBMITTED: Final = "procurement.purchase_order.submitted"
PROCUREMENT_PURCHASE_ORDER_APPROVED: Final = "procurement.purchase_order.approved"
PROCUREMENT_PURCHASE_ORDER_ISSUED: Final = "procurement.purchase_order.issued"
PROCUREMENT_PURCHASE_ORDER_CANCELLED: Final = "procurement.purchase_order.cancelled"
PROCUREMENT_ALLOCATION_CHANGED: Final = "procurement.allocation.changed"

# --- P3.2: gate entries, weighbridge stations, tickets, and measurements ---
PROCUREMENT_GATE_ENTRY_REGISTERED: Final = "procurement.gate_entry.registered"
PROCUREMENT_GATE_ENTRY_ARRIVED: Final = "procurement.gate_entry.arrived"
PROCUREMENT_GATE_ENTRY_UPDATED: Final = "procurement.gate_entry.updated"
PROCUREMENT_GATE_ENTRY_DEPARTED: Final = "procurement.gate_entry.departed"
PROCUREMENT_GATE_ENTRY_CANCELLED: Final = "procurement.gate_entry.cancelled"
PROCUREMENT_WEIGHBRIDGE_STATION_CREATED: Final = "procurement.weighbridge_station.created"
PROCUREMENT_WEIGHBRIDGE_STATION_UPDATED: Final = "procurement.weighbridge_station.updated"
PROCUREMENT_WEIGHBRIDGE_STATION_ACTIVATED: Final = "procurement.weighbridge_station.activated"
PROCUREMENT_WEIGHBRIDGE_STATION_DEACTIVATED: Final = "procurement.weighbridge_station.deactivated"
PROCUREMENT_WEIGHBRIDGE_TICKET_CREATED: Final = "procurement.weighbridge_ticket.created"
PROCUREMENT_WEIGHBRIDGE_TICKET_FINALIZED: Final = "procurement.weighbridge_ticket.finalized"
PROCUREMENT_WEIGHBRIDGE_TICKET_VOIDED: Final = "procurement.weighbridge_ticket.voided"
PROCUREMENT_WEIGHBRIDGE_TICKET_REPLACEMENT_CREATED: Final = (
    "procurement.weighbridge_ticket.replacement_created"
)
PROCUREMENT_WEIGHMENT_RECORDED: Final = "procurement.weighment.recorded"
PROCUREMENT_WEIGHMENT_REWEIGHED: Final = "procurement.weighment.reweighed"
PROCUREMENT_WEIGHMENT_SUPERSEDED: Final = "procurement.weighment.superseded"

# --- P3.3: quality specifications, inspections, evaluations, and decisions ---
PROCUREMENT_QUALITY_PARAMETER_CREATED: Final = "procurement.quality_parameter.created"
PROCUREMENT_QUALITY_PARAMETER_UPDATED: Final = "procurement.quality_parameter.updated"
PROCUREMENT_QUALITY_SPECIFICATION_CREATED: Final = "procurement.quality_specification.created"
PROCUREMENT_QUALITY_SPECIFICATION_REVISED: Final = "procurement.quality_specification.revised"
PROCUREMENT_QUALITY_SPECIFICATION_APPROVED: Final = "procurement.quality_specification.approved"
PROCUREMENT_QUALITY_SPECIFICATION_ACTIVATED: Final = "procurement.quality_specification.activated"
PROCUREMENT_QUALITY_SPECIFICATION_RETIRED: Final = "procurement.quality_specification.retired"
PROCUREMENT_QUALITY_DEDUCTION_POLICY_CREATED: Final = "procurement.quality_deduction_policy.created"
PROCUREMENT_QUALITY_DEDUCTION_POLICY_REVISED: Final = "procurement.quality_deduction_policy.revised"
PROCUREMENT_QUALITY_DEDUCTION_POLICY_APPROVED: Final = (
    "procurement.quality_deduction_policy.approved"
)
PROCUREMENT_QUALITY_DEDUCTION_POLICY_ACTIVATED: Final = (
    "procurement.quality_deduction_policy.activated"
)
PROCUREMENT_QUALITY_DEDUCTION_POLICY_RETIRED: Final = "procurement.quality_deduction_policy.retired"
PROCUREMENT_QUALITY_INSPECTION_CREATED: Final = "procurement.quality_inspection.created"
PROCUREMENT_QUALITY_INSPECTION_SUBMITTED_REVIEW: Final = (
    "procurement.quality_inspection.submitted_for_review"
)
PROCUREMENT_QUALITY_INSPECTION_SUPERSEDED: Final = "procurement.quality_inspection.superseded"
PROCUREMENT_QUALITY_INSPECTION_VOIDED: Final = "procurement.quality_inspection.voided"
PROCUREMENT_QUALITY_SAMPLE_RECORDED: Final = "procurement.quality_sample.recorded"
PROCUREMENT_QUALITY_SAMPLE_DESIGNATED: Final = "procurement.quality_sample.designated"
PROCUREMENT_QUALITY_OBSERVATION_RECORDED: Final = "procurement.quality_observation.recorded"
PROCUREMENT_QUALITY_OBSERVATION_CORRECTED: Final = "procurement.quality_observation.corrected"
PROCUREMENT_QUALITY_REINSPECTION_REQUESTED: Final = "procurement.quality_reinspection.requested"
PROCUREMENT_QUALITY_EVALUATION_GENERATED: Final = "procurement.quality_evaluation.generated"
PROCUREMENT_QUALITY_DECISION_FINALIZED: Final = "procurement.quality_decision.finalized"
PROCUREMENT_QUALITY_DECISION_REJECTED: Final = "procurement.quality_decision.rejected"
PROCUREMENT_QUALITY_OVERRIDE_AUTHORIZED: Final = "procurement.quality_override.authorized"

# --- P3.4: paddy receiving and purchase receipts ---
PROCUREMENT_PURCHASE_RECEIPT_CREATED: Final = "procurement.purchase_receipt.created"
PROCUREMENT_PURCHASE_RECEIPT_UPDATED: Final = "procurement.purchase_receipt.updated"
PROCUREMENT_PURCHASE_RECEIPT_POSTED: Final = "procurement.purchase_receipt.posted"
PROCUREMENT_PURCHASE_RECEIPT_CANCELLED: Final = "procurement.purchase_receipt.cancelled"
PROCUREMENT_PURCHASE_RECEIPT_REVERSED: Final = "procurement.purchase_receipt.reversed"

# --- P3.5: procurement reconciliation and settlement preparation ---
PROCUREMENT_RECONCILIATION_CREATED: Final = "procurement.reconciliation.created"
PROCUREMENT_RECONCILIATION_CALCULATED: Final = "procurement.reconciliation.calculated"
PROCUREMENT_RECONCILIATION_APPROVED: Final = "procurement.reconciliation.approved"
PROCUREMENT_RECONCILIATION_CANCELLED: Final = "procurement.reconciliation.cancelled"
PROCUREMENT_RECONCILIATION_SUPERSEDED: Final = "procurement.reconciliation.superseded"
PROCUREMENT_RECONCILIATION_DISCREPANCY_RESOLVED: Final = (
    "procurement.reconciliation_discrepancy.resolved"
)
PROCUREMENT_RECONCILIATION_DISCREPANCY_SUPERSEDED: Final = (
    "procurement.reconciliation_discrepancy.superseded"
)
PROCUREMENT_SETTLEMENT_PREPARATION_PREPARED: Final = "procurement.settlement_preparation.prepared"
PROCUREMENT_SETTLEMENT_PREPARATION_CANCELLED: Final = "procurement.settlement_preparation.cancelled"

# --- Operations assurance heartbeats (external/system jobs) ---
OPS_RETENTION_COMPLETED: Final = "ops.retention.completed"
OPS_RETENTION_FAILED: Final = "ops.retention.failed"
OPS_BACKUP_COMPLETED: Final = "ops.backup.completed"
OPS_BACKUP_FAILED: Final = "ops.backup.failed"
OPS_RESTORE_DRILL_COMPLETED: Final = "ops.restore_drill.completed"
OPS_RESTORE_DRILL_FAILED: Final = "ops.restore_drill.failed"
OPS_INGRESS_VERIFIED: Final = "ops.ingress.verified"
OPS_INGRESS_FAILED: Final = "ops.ingress.failed"
