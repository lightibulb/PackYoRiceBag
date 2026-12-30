import { Loader2, Wheat } from "lucide-react";
import { Navigate, Route, Routes } from "react-router-dom";

import { LoginPage, OrgGatePage } from "@/app/Auth";
import { AppShell } from "@/app/Shell";
import { useAuth } from "@/app/providers";
import { DashboardPage } from "@/pages/Dashboard";
import { ContractsPage, ContractDetailPage } from "@/pages/procurement/Contracts";
import { PurchaseOrdersPage, PurchaseOrderDetailPage } from "@/pages/procurement/PurchaseOrders";
import { GatePage, GateDetailPage } from "@/pages/procurement/Gate";
import { WeighbridgePage } from "@/pages/procurement/Weighbridge";
import { QualityPage } from "@/pages/procurement/Quality";
import { ReceiptsPage } from "@/pages/procurement/Receipts";
import { ReconciliationsPage, ReconciliationDetailPage } from "@/pages/procurement/Reconciliations";
import { SettlementsPage } from "@/pages/procurement/Settlements";
import { PartiesPage } from "@/pages/mdm/Parties";
import { ProductsPage } from "@/pages/mdm/Products";
import { CataloguePage } from "@/pages/mdm/Catalogue";
import { UnitsPage } from "@/pages/mdm/Units";
import { ImportsPage } from "@/pages/mdm/Imports";
import { NetworkPage } from "@/pages/org/Network";
import { LocationsPage } from "@/pages/org/Locations";
import { FiscalPage } from "@/pages/org/Fiscal";
import { ConfigPage } from "@/pages/org/Config";
import { AccessPage } from "@/pages/Access";
import { AuditPage } from "@/pages/Audit";
import { PlatformPage } from "@/pages/Platform";
import { OperationsPage } from "@/pages/Operations";

function Splash() {
  return (
    <div className="flex min-h-dvh flex-col items-center justify-center gap-4 bg-[var(--paper)]">
      <span className="flex size-12 items-center justify-center rounded-2xl bg-[var(--primary)] text-[var(--primary-ink)] shadow-lg">
        <Wheat className="size-5" />
      </span>
      <div className="flex items-center gap-2 text-[0.82rem] font-semibold text-[var(--muted)]">
        <Loader2 className="size-4 animate-spin" /> Opening workspace…
      </div>
    </div>
  );
}

export function App() {
  const { status } = useAuth();
  return (
    <Routes>
      <Route
        path="/login"
        element={status === "loading" ? <Splash /> : <LoginPage />}
      />
      <Route
        path="/gate/org"
        element={status === "loading" ? <Splash /> : status === "anonymous" ? <Navigate to="/login" replace /> : <OrgGatePage />}
      />
      <Route element={<AppShell />}>
        <Route index element={<DashboardPage />} />
        <Route path="procurement/contracts" element={<ContractsPage />} />
        <Route path="procurement/contracts/:contractId" element={<ContractDetailPage />} />
        <Route path="procurement/purchase-orders" element={<PurchaseOrdersPage />} />
        <Route path="procurement/purchase-orders/:poId" element={<PurchaseOrderDetailPage />} />
        <Route path="procurement/gate" element={<GatePage />} />
        <Route path="procurement/gate/:gateEntryId" element={<GateDetailPage />} />
        <Route path="procurement/weighbridge" element={<WeighbridgePage />} />
        <Route path="procurement/quality" element={<QualityPage />} />
        <Route path="procurement/receipts" element={<ReceiptsPage />} />
        <Route path="procurement/reconciliations" element={<ReconciliationsPage />} />
        <Route path="procurement/reconciliations/:reconciliationId" element={<ReconciliationDetailPage />} />
        <Route path="procurement/settlements" element={<SettlementsPage />} />
        <Route path="mdm/parties" element={<PartiesPage />} />
        <Route path="mdm/products" element={<ProductsPage />} />
        <Route path="mdm/catalogue" element={<CataloguePage />} />
        <Route path="mdm/units" element={<UnitsPage />} />
        <Route path="mdm/imports" element={<ImportsPage />} />
        <Route path="org/network" element={<NetworkPage />} />
        <Route path="org/locations" element={<LocationsPage />} />
        <Route path="org/fiscal" element={<FiscalPage />} />
        <Route path="org/config" element={<ConfigPage />} />
        <Route path="access" element={<AccessPage />} />
        <Route path="audit" element={<AuditPage />} />
        <Route path="platform" element={<PlatformPage />} />
        <Route path="operations" element={<OperationsPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}

function NotFoundPage() {
  return (
    <div className="panel mx-auto mt-16 max-w-lg p-10 text-center">
      <p className="font-display text-6xl font-semibold text-[var(--primary)]">404</p>
      <h1 className="mt-3 font-display text-2xl font-semibold text-[var(--ink)]">This ledger page does not exist</h1>
      <p className="mt-2 text-sm text-[var(--muted)]">
        The address may be outdated. Use the command palette (⌘K / Ctrl+K) to jump to any workspace.
      </p>
    </div>
  );
}
