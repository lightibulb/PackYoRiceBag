import {
  Banknote,
  Building2,
  CalendarRange,
  Calculator,
  ClipboardList,
  DoorOpen,
  FileUp,
  FlaskConical,
  HeartPulse,
  History,
  LayoutDashboard,
  Network,
  Package,
  PackageCheck,
  Ruler,
  Scale,
  ScrollText,
  ShieldCheck,
  SlidersHorizontal,
  Tags,
  UsersRound,
  Warehouse,
  type LucideIcon,
} from "lucide-react";

export interface NavItem {
  to: string;
  label: string;
  icon: LucideIcon;
  perm?: string | string[];
  description: string;
  end?: boolean;
}

export interface NavGroup {
  label: string;
  items: NavItem[];
}

export const NAV_GROUPS: NavGroup[] = [
  {
    label: "Command",
    items: [
      {
        to: "/",
        label: "Overview",
        icon: LayoutDashboard,
        end: true,
        description: "Live operating picture of the mill",
      },
    ],
  },
  {
    label: "Procure to Pay",
    items: [
      {
        to: "/procurement/contracts",
        label: "Contracts",
        icon: ScrollText,
        perm: "procurement:contracts.read",
        description: "Supplier agreements, amendments and allocations",
      },
      {
        to: "/procurement/purchase-orders",
        label: "Purchase orders",
        icon: ClipboardList,
        perm: "procurement:purchase_orders.read",
        description: "Commitments issued to suppliers",
      },
      {
        to: "/procurement/gate",
        label: "Gate entry",
        icon: DoorOpen,
        perm: "procurement:gate_entries.read",
        description: "Vehicle arrivals, departures and incomplete visits",
      },
      {
        to: "/procurement/weighbridge",
        label: "Weighbridge",
        icon: Scale,
        perm: ["procurement:weighbridge_tickets.read", "procurement:weighbridge_stations.read"],
        description: "Stations, tickets, measurements and reweighs",
      },
      {
        to: "/procurement/quality",
        label: "Quality lab",
        icon: FlaskConical,
        perm: [
          "procurement:quality_inspections.read",
          "procurement:quality_specifications.read",
        ],
        description: "Specifications, deductions, samples and decisions",
      },
      {
        to: "/procurement/receipts",
        label: "Receiving",
        icon: PackageCheck,
        perm: "procurement:purchase_receipts.read",
        description: "Paddy receipts, lots and inventory movements",
      },
      {
        to: "/procurement/reconciliations",
        label: "Reconciliation",
        icon: Calculator,
        perm: "procurement:reconciliations.read",
        description: "Weighment, quality and commercial settlement",
      },
      {
        to: "/procurement/settlements",
        label: "Settlements",
        icon: Banknote,
        perm: "procurement:settlement_preparations.read",
        description: "Prepared supplier settlement packages",
      },
    ],
  },
  {
    label: "Master Data",
    items: [
      {
        to: "/mdm/parties",
        label: "Parties",
        icon: UsersRound,
        perm: "mdm:parties.read",
        description: "Suppliers, farmers, brokers, transporters",
      },
      {
        to: "/mdm/products",
        label: "Products",
        icon: Package,
        perm: "mdm:products.read",
        description: "Goods, variants, units and conversions",
      },
      {
        to: "/mdm/catalogue",
        label: "Catalogue",
        icon: Tags,
        perm: "mdm:products.read",
        description: "Categories and variant-defining attributes",
      },
      {
        to: "/mdm/units",
        label: "Units & measures",
        icon: Ruler,
        perm: "mdm:units.read",
        description: "Dimensions, UoM and exact conversions",
      },
      {
        to: "/mdm/imports",
        label: "Data imports",
        icon: FileUp,
        perm: "mdm:imports.read",
        description: "CSV onboarding, previews, governance and exports",
      },
    ],
  },
  {
    label: "Enterprise",
    items: [
      {
        to: "/org/network",
        label: "Network",
        icon: Network,
        perm: ["org:branches.read", "org:warehouses.read"],
        description: "Branches and warehouses",
      },
      {
        to: "/org/locations",
        label: "Storage map",
        icon: Warehouse,
        perm: "org:locations.read",
        description: "Zones, bins and location hierarchy",
      },
      {
        to: "/org/fiscal",
        label: "Fiscal calendar",
        icon: CalendarRange,
        perm: "fiscal:years.read",
        description: "Years, periods and open-window lookups",
      },
      {
        to: "/org/config",
        label: "Policy studio",
        icon: SlidersHorizontal,
        perm: "config:organization.read",
        description: "Organization, branch and system settings",
      },
    ],
  },
  {
    label: "Governance",
    items: [
      {
        to: "/access",
        label: "Access control",
        icon: ShieldCheck,
        perm: ["iam:users.read", "iam:roles.read"],
        description: "Users, roles, memberships and capability grants",
      },
      {
        to: "/audit",
        label: "Audit trail",
        icon: History,
        perm: ["audit:events.read", "iam:platform.audit.read"],
        description: "Immutable evidence of every action",
      },
      {
        to: "/operations",
        label: "Operations",
        icon: HeartPulse,
        perm: "audit:events.read",
        description: "Retention, backups, restore drills and ingress assurance",
      },
      {
        to: "/platform",
        label: "Platform",
        icon: Building2,
        perm: "iam:platform.organizations.create",
        description: "Provision organizations and platform operations",
      },
    ],
  },
];

export const ALL_NAV_ITEMS: Array<NavItem & { group: string }> = NAV_GROUPS.flatMap((group) =>
  group.items.map((item) => ({ ...item, group: group.label })),
);

export function findActiveNav(pathname: string): (NavItem & { group: string }) | null {
  const matches = ALL_NAV_ITEMS.filter((item) =>
    item.end ? pathname === item.to : pathname === item.to || pathname.startsWith(`${item.to}/`),
  ).sort((a, b) => b.to.length - a.to.length);
  return matches[0] ?? null;
}
