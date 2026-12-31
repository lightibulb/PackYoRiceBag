export const PARTY_ROLES = [
  "customer",
  "supplier",
  "farmer",
  "broker",
  "transporter",
  "service_provider",
] as const;

export const CONTACT_PURPOSES = ["general", "billing", "sales", "procurement", "logistics"] as const;
export const ADDRESS_PURPOSES = ["registered", "residential", "mailing", "delivery"] as const;

export const DIMENSIONS = ["mass", "length", "area", "volume", "count", "time"] as const;

export const LOCATION_TYPES = [
  "zone",
  "area",
  "section",
  "room",
  "rack",
  "shelf",
  "bin",
  "floor_location",
] as const;

export const LOCATION_PURPOSES = [
  "storage",
  "receiving",
  "dispatch",
  "staging",
  "quality_hold",
  "production_feed",
  "production_output",
  "damaged_goods",
  "other",
] as const;

export const ATTRIBUTE_VALUE_TYPES = ["text", "decimal", "integer", "boolean", "enum"] as const;

export const PERIOD_TYPES = ["monthly", "quarterly", "annual", "custom"] as const;

export const QUALITY_POLICY_TYPES = [
  "no_deduction",
  "moisture_direct_percentage_point",
  "dry_matter_equivalent",
  "impurity_percentage",
  "fixed_mass_deduction",
  "packaging_tare",
] as const;

export const QUALITY_CALCULATION_BASES = ["original_net_load", "remaining_after_previous"] as const;
export const QUALITY_AFFECTS = ["commercial_quantity", "both"] as const;

export const QUALITY_OPERATIONAL_VIEWS = [
  "awaiting_sampling",
  "awaiting_evaluation",
  "requires_review",
  "finalized_accepted",
  "rejected",
  "requires_reinspection",
  "eligible_for_receiving",
] as const;

export const RECONCILIATION_SCOPES = ["contract", "purchase_order"] as const;

export const IMPORT_ENTITY_TYPES = [
  "party",
  "product_category",
  "product",
  "product_attribute",
  "unit",
  "product_unit",
  "product_conversion",
] as const;

export const EXPORT_ENTITY_TYPES = IMPORT_ENTITY_TYPES;

export const CONFIG_SCOPES = ["system", "organization", "branch"] as const;

export const POLICY_LABELS: Record<string, string> = {
  no_deduction: "No deduction",
  moisture_direct_percentage_point: "Moisture — direct percentage point",
  dry_matter_equivalent: "Dry matter equivalent",
  impurity_percentage: "Impurity percentage",
  fixed_mass_deduction: "Fixed mass deduction",
  packaging_tare: "Packaging tare",
};

export const QUALITY_BASIS_LABELS: Record<string, string> = {
  original_net_load: "Original net load",
  remaining_after_previous: "Remaining after previous",
};

export const AFFECTS_LABELS: Record<string, string> = {
  commercial_quantity: "Commercial quantity",
  both: "Commercial + physical quantity",
};

export const OPERATIONAL_VIEW_LABELS: Record<string, string> = {
  awaiting_sampling: "Awaiting sampling",
  awaiting_evaluation: "Awaiting evaluation",
  requires_review: "Requires review",
  finalized_accepted: "Finalized accepted",
  rejected: "Rejected",
  requires_reinspection: "Requires reinspection",
  eligible_for_receiving: "Eligible for receiving",
};
