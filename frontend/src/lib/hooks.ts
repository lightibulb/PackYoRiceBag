import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";

import { useAuth, useBranch } from "@/app/providers";
import { api, type QueryValue } from "@/lib/api";

export function useOrgId(): string {
  const { orgId } = useAuth();
  return orgId ?? "";
}

export function useDebounced<T>(value: T, delay = 300): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(value), delay);
    return () => window.clearTimeout(timer);
  }, [value, delay]);
  return debounced;
}

export function useInvalidate() {
  const queryClient = useQueryClient();
  return (...keys: string[][]) => {
    if (keys.length === 0) return queryClient.invalidateQueries();
    return Promise.all(keys.map((queryKey) => queryClient.invalidateQueries({ queryKey })));
  };
}

export function useBranchQuery(): string | undefined {
  const { branchId } = useBranch();
  return branchId ?? undefined;
}

/* ----------------------------- Lookup types ------------------------------ */

export interface PartyLite {
  id: string;
  display_name: string;
  party_type: string;
  status: string;
  legal_name?: string | null;
  trading_name?: string | null;
}

export interface ProductLite {
  id: string;
  code: string;
  name: string;
  product_type: string;
  status: string;
  category_id?: string | null;
}

export interface UnitLite {
  id: string;
  code: string;
  name: string;
  symbol: string | null;
  dimension_code: string;
  factor_to_canonical: string;
  is_active: boolean;
  is_canonical: boolean;
}

export interface BranchLite {
  id: string;
  code: string;
  name: string;
  status: string;
}

export interface WarehouseLite {
  id: string;
  branch_id: string;
  code: string;
  name: string;
  status: string;
}

export interface ContractLite {
  id: string;
  contract_number: string;
  supplier_party_id: string;
  branch_id: string;
  status: string;
  currency: string;
  total_amount: string;
}

export interface PurchaseOrderLite {
  id: string;
  order_number: string;
  supplier_party_id: string;
  branch_id: string;
  status: string;
  currency: string;
  total_amount: string;
  contract_id: string | null;
}

export interface QualityParameterLite {
  id: string;
  code: string;
  name: string;
  min_value: string;
  max_value: string;
  decimal_places: number;
  is_active: boolean;
}

export interface QualitySpecLite {
  id: string;
  code: string;
  spec_version: number;
  status: string;
  effective_from: string;
  effective_to: string | null;
  product_id: string | null;
  contract_id: string | null;
  branch_id: string | null;
  packaging_policy_id: string | null;
  requirement_count: number;
}

export interface DeductionPolicyLite {
  id: string;
  code: string;
  policy_version: number;
  status: string;
  policy_type: string;
  parameter_id: string | null;
  calculation_basis: string;
  affects: string;
  branch_id: string | null;
  effective_from: string;
  effective_to: string | null;
}

function useList<T>(key: unknown[], path: string, query?: Record<string, QueryValue>, enabled = true) {
  const { orgId } = useAuth();
  return useQuery<T[]>({
    queryKey: ["lookup", ...key, orgId, query ?? {}],
    queryFn: () => api.get<T[]>(path, { query }),
    enabled: enabled && !!orgId,
    staleTime: 30_000,
    retry: false,
  });
}

export interface Lookups {
  parties: PartyLite[];
  products: ProductLite[];
  units: UnitLite[];
  branches: BranchLite[];
  warehouses: WarehouseLite[];
  contracts: ContractLite[];
  purchaseOrders: PurchaseOrderLite[];
  parameters: QualityParameterLite[];
  specifications: QualitySpecLite[];
  policies: DeductionPolicyLite[];
  maps: {
    party: Map<string, PartyLite>;
    product: Map<string, ProductLite>;
    unit: Map<string, UnitLite>;
    branch: Map<string, BranchLite>;
    warehouse: Map<string, WarehouseLite>;
    contract: Map<string, ContractLite>;
    purchaseOrder: Map<string, PurchaseOrderLite>;
    parameter: Map<string, QualityParameterLite>;
    specification: Map<string, QualitySpecLite>;
    policy: Map<string, DeductionPolicyLite>;
  };
  loading: boolean;
  refetchAll: () => Promise<unknown>;
}

export function useLookups(): Lookups {
  const { branchId } = useBranch();
  const parties = useList<PartyLite>(["parties"], "/mdm/parties", { limit: 200, status: "active" });
  const products = useList<ProductLite>(["products"], "/mdm/products", { limit: 200, status: "active" });
  const units = useList<UnitLite>(["units"], "/mdm/units", { limit: 200, is_active: true });
  const branches = useList<BranchLite>(["branches"], "/org/branches");
  const warehouses = useList<WarehouseLite>(
    ["warehouses", branchId],
    "/org/warehouses",
    { branch_id: branchId ?? undefined, limit: 200 },
  );
  const contracts = useList<ContractLite>(
    ["contracts", branchId],
    "/procurement/contracts",
    { branch_id: branchId ?? undefined, limit: 200 },
  );
  const purchaseOrders = useList<PurchaseOrderLite>(
    ["purchase-orders", branchId],
    "/procurement/purchase-orders",
    { branch_id: branchId ?? undefined, limit: 200 },
  );
  const parameters = useList<QualityParameterLite>(["parameters"], "/procurement/quality-parameters", {
    limit: 200,
    is_active: true,
  });
  const specifications = useList<QualitySpecLite>(
    ["specifications", branchId],
    "/procurement/quality-specifications",
    { branch_id: branchId ?? undefined, limit: 200 },
  );
  const policies = useList<DeductionPolicyLite>(
    ["policies", branchId],
    "/procurement/quality-deduction-policies",
    { branch_id: branchId ?? undefined, limit: 200 },
  );

  const maps = useMemo(
    () => ({
      party: new Map(parties.data?.map((item) => [item.id, item]) ?? []),
      product: new Map(products.data?.map((item) => [item.id, item]) ?? []),
      unit: new Map(units.data?.map((item) => [item.id, item]) ?? []),
      branch: new Map(branches.data?.map((item) => [item.id, item]) ?? []),
      warehouse: new Map(warehouses.data?.map((item) => [item.id, item]) ?? []),
      contract: new Map(contracts.data?.map((item) => [item.id, item]) ?? []),
      purchaseOrder: new Map(purchaseOrders.data?.map((item) => [item.id, item]) ?? []),
      parameter: new Map(parameters.data?.map((item) => [item.id, item]) ?? []),
      specification: new Map(specifications.data?.map((item) => [item.id, item]) ?? []),
      policy: new Map(policies.data?.map((item) => [item.id, item]) ?? []),
    }),
    [
      parties.data,
      products.data,
      units.data,
      branches.data,
      warehouses.data,
      contracts.data,
      purchaseOrders.data,
      parameters.data,
      specifications.data,
      policies.data,
    ],
  );

  return {
    parties: parties.data ?? [],
    products: products.data ?? [],
    units: units.data ?? [],
    branches: branches.data ?? [],
    warehouses: warehouses.data ?? [],
    contracts: contracts.data ?? [],
    purchaseOrders: purchaseOrders.data ?? [],
    parameters: parameters.data ?? [],
    specifications: specifications.data ?? [],
    policies: policies.data ?? [],
    maps,
    loading:
      parties.isLoading ||
      products.isLoading ||
      units.isLoading ||
      branches.isLoading ||
      warehouses.isLoading,
    refetchAll: async () => {
      await Promise.all([
        parties.refetch(),
        products.refetch(),
        units.refetch(),
        branches.refetch(),
        warehouses.refetch(),
        contracts.refetch(),
        purchaseOrders.refetch(),
        parameters.refetch(),
        specifications.refetch(),
        policies.refetch(),
      ]);
    },
  };
}

export function useUnitLabel(units: UnitLite[] | UnitLite | undefined | null, unitId: string | null | undefined) {
  const list = Array.isArray(units) ? units : units ? [units] : [];
  return list.find((item) => item.id === unitId)?.code ?? "—";
}
