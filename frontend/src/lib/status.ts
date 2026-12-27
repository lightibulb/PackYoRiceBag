export type Tone = "neutral" | "primary" | "pine" | "amber" | "plum" | "info" | "danger";

interface Meta {
  label: string;
  tone: Tone;
}

const META: Record<string, Meta> = {
  // generic lifecycle
  active: { label: "Active", tone: "pine" },
  inactive: { label: "Inactive", tone: "neutral" },
  draft: { label: "Draft", tone: "neutral" },
  pending: { label: "Pending", tone: "neutral" },
  pending_approval: { label: "Pending approval", tone: "amber" },
  approved: { label: "Approved", tone: "pine" },
  issued: { label: "Issued", tone: "info" },
  closed: { label: "Closed", tone: "info" },
  cancelled: { label: "Cancelled", tone: "danger" },
  retired: { label: "Retired", tone: "neutral" },
  calculated: { label: "Calculated", tone: "info" },
  superseded: { label: "Superseded", tone: "plum" },
  prepared: { label: "Prepared", tone: "pine" },
  // gate + weighbridge
  registered: { label: "Registered", tone: "info" },
  weighing: { label: "Weighing", tone: "amber" },
  weighment_completed: { label: "Weighed", tone: "pine" },
  departed: { label: "Departed", tone: "neutral" },
  open: { label: "Open", tone: "amber" },
  first_weighment_recorded: { label: "First weighment", tone: "info" },
  ready_for_finalization: { label: "Ready to finalize", tone: "amber" },
  finalized: { label: "Finalized", tone: "pine" },
  voided: { label: "Voided", tone: "danger" },
  loaded: { label: "Loaded", tone: "amber" },
  empty: { label: "Empty", tone: "info" },
  // quality
  sampling: { label: "Sampling", tone: "info" },
  ready_for_evaluation: { label: "Ready for evaluation", tone: "info" },
  evaluated: { label: "Evaluated", tone: "plum" },
  pending_review: { label: "Pending review", tone: "amber" },
  accepted: { label: "Accepted", tone: "pine" },
  conditionally_accepted: { label: "Conditionally accepted", tone: "amber" },
  rejected: { label: "Rejected", tone: "danger" },
  requires_review: { label: "Requires review", tone: "plum" },
  // receipts
  posted: { label: "Posted", tone: "pine" },
  reversed: { label: "Reversed", tone: "plum" },
  // discrepancies
  resolved: { label: "Resolved", tone: "pine" },
  info: { label: "Info", tone: "info" },
  warning: { label: "Warning", tone: "amber" },
  blocking: { label: "Blocking", tone: "danger" },
  // imports
  uploaded: { label: "Uploaded", tone: "info" },
  preview_ready: { label: "Preview ready", tone: "amber" },
  validation_failed: { label: "Validation failed", tone: "danger" },
  processing: { label: "Processing", tone: "amber" },
  completed: { label: "Completed", tone: "pine" },
  completed_with_errors: { label: "Completed with errors", tone: "amber" },
  failed: { label: "Failed", tone: "danger" },
  expired: { label: "Expired", tone: "neutral" },
  blocked: { label: "Blocked", tone: "amber" },
  created: { label: "Created", tone: "pine" },
  already_exists: { label: "Already exists", tone: "info" },
  // audits
  success: { label: "Success", tone: "pine" },
  failure: { label: "Failure", tone: "danger" },
  denied: { label: "Denied", tone: "danger" },
  // reconciliation/fiscal
  reopened: { label: "Reopened", tone: "amber" },
  // maturity
  individual: { label: "Individual", tone: "neutral" },
  organization: { label: "Organization", tone: "info" },
  goods: { label: "Goods", tone: "pine" },
  service: { label: "Service", tone: "plum" },
};

export function statusMeta(status: string | null | undefined): Meta {
  if (!status) return { label: "—", tone: "neutral" };
  const found = META[status.toLowerCase()];
  if (found) return found;
  return {
    label: status
      .replace(/[_-]+/g, " ")
      .replace(/^\w/, (c) => c.toUpperCase()),
    tone: "neutral",
  };
}

export function roleLabel(code: string): string {
  const map: Record<string, string> = {
    customer: "Customer",
    supplier: "Supplier",
    farmer: "Farmer",
    broker: "Broker (Arthi)",
    transporter: "Transporter",
    service_provider: "Service provider",
  };
  return map[code] ?? code.replace(/_/g, " ");
}

export const STATUS_OPTIONS = {
  contract: ["draft", "pending_approval", "approved", "closed", "cancelled"],
  purchaseOrder: ["draft", "pending_approval", "approved", "issued", "cancelled"],
  gateEntry: ["registered", "weighing", "weighment_completed", "departed", "cancelled"],
  ticket: ["open", "first_weighment_recorded", "ready_for_finalization", "finalized", "voided"],
  inspection: [
    "draft",
    "sampling",
    "ready_for_evaluation",
    "evaluated",
    "pending_review",
    "finalized",
    "superseded",
    "voided",
  ],
  qualityDocument: ["draft", "approved", "active", "retired"],
  receipt: ["draft", "posted", "cancelled", "reversed"],
  reconciliation: ["draft", "calculated", "approved", "cancelled", "superseded"],
  settlement: ["prepared", "cancelled"],
  discrepancy: ["open", "resolved", "superseded"],
  severity: ["info", "warning", "blocking"],
  importJob: [
    "uploaded",
    "preview_ready",
    "validation_failed",
    "approved",
    "processing",
    "completed",
    "completed_with_errors",
    "failed",
    "expired",
  ],
  importRow: ["pending", "created", "already_exists", "blocked", "failed"],
  outcome: ["accepted", "conditionally_accepted", "rejected", "requires_review"],
  yesNo: ["true", "false"],
} as const;
